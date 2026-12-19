"""Run real offline scene-scale acceptance on synthetic and raw recorded geometry."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.online_map_merge import merge_sessions
from aerospatial_tools.submap_alignment import _snapshot
from aerospatial_tools.submap_catalog import SubmapCatalog, _CELLS, _LANDMARKS, _SESSIONS, _WINDOW_LANDMARKS
from aerospatial_tools.landmark_search import MAX_REFERENCE
from .recorded_map_scale import ARCHIVE_SHA256, recorded_inputs

SOURCE, TARGET, OVERLAP = 4_096, 4_608, 512
MAX_RSS = 512*1024**2
MAX_MERGE_NS = 10_000_000_000
MAX_MAP_ERROR_M = 1e-7


def peak_rss():
    # Kernel process high-water, including Python and native dependency
    # allocations, not tracemalloc or a periodically sampled estimate.
    system = platform.system()
    if system == "Windows":
        import psutil
        reading = psutil.Process().memory_info().peak_wset
        if reading <= 0:
            raise ValueError("kernel process peak working set unavailable")
        return reading
    import resource
    reading = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if reading <= 0 or system not in {"Linux", "Darwin"}:
        raise ValueError("kernel process peak RSS unavailable")
    return reading * (1024 if system == "Linux" else 1)


def digest(path):
    with path.open("rb") as file:
        digest = sha256()
        for block in iter(lambda: file.read(65536), b""):
            digest.update(block)
        return digest.hexdigest()


def store(root, name, cloud, words, calibration="scale"):
    path = root/(name+".sqlite")
    names = [f"point-{i:05}" for i in range(len(cloud))]
    with MetricMap(path, calibration, max_points=len(cloud)) as mapping:
        # Up to twelve consistently observed points bridge disjoint
        # foreground batches. All landmarks must be observed twice.
        time_ns = 0
        anchors=np.linspace(0,len(cloud)-1,min(12,len(cloud)),dtype=int).tolist()
        anchor_set=set(anchors)
        remaining=[i for i in range(len(cloud)) if i not in anchor_set]
        for lo in range(0,max(1,len(remaining)),2036):
            indices = anchors+remaining[lo:lo+2036]
            coordinates = {names[i]: cloud[i] for i in indices}
            descriptions = {names[i]: bytes(words[i]) for i in indices}
            for _ in range(2):
                time_ns += 1
                mapping.observe(time_ns, coordinates, descriptors=descriptions)
    return path, time_ns


def add(view, path, name, calibration="scale", cell=3.):
    return view.add(path, session_id=name, frame_id="frame-"+name, calibration=calibration, cell_m=cell)


def refused(path, operation, message):
    before = digest(path)
    try:
        operation()
    except ValueError as error:
        if message not in str(error):
            raise
    else:
        raise ValueError("configured scale boundary admitted excess work")
    if digest(path) != before:
        raise ValueError("catalog bytes changed after a capacity refusal")


def boundary_cases(root, catalog, rng, report):
    tiny, _ = store(root, "tiny", rng.uniform(.05,.15,(8,3)), rng.integers(0,256,(8,32),dtype=np.uint8))
    with SubmapCatalog(catalog) as view:
        # Fill landmark capacity, leaving more than one free session slot so
        # the extra import fails solely on landmarks.
        left = _LANDMARKS - SOURCE - MAX_REFERENCE
        for i in range(1, _SESSIONS-2):
            length = min(320, left)
            filler, _ = store(root, f"filler-{i}", rng.uniform(.05,.15,(length,3)),
                              rng.integers(0,256,(length,32),dtype=np.uint8))
            add(view, filler, f"filler-{i}")
            left -= length
        if left:
            raise ValueError("did not reach configured catalog landmark limit")
        report["landmarks"] = view.db.execute("SELECT sum(landmarks) FROM map_session").fetchone()[0]
        if report["landmarks"] != _LANDMARKS:
            raise ValueError("unexpected landmark boundary")
        refused(catalog, lambda: add(view,tiny,"excess-landmarks"), "catalog capacity")
    report["refusals"].append("landmarks")
    sessions = root/"sessions.sqlite"
    with SubmapCatalog(sessions) as view:
        for i in range(_SESSIONS):
            add(view,tiny,f"session-{i}")
        refused(sessions, lambda: add(view,tiny,"excess-session"), "catalog capacity")
        report["sessions"] = view.db.execute("SELECT count(*) FROM map_session").fetchone()[0]
    report["refusals"].append("sessions")

    gross = root/"work.sqlite"
    lengths = (2048,1366,1366,1365,1365,1365,1365,2048)
    overlapping=np.concatenate([rng.uniform(.05,.95,(n,3))+[i,0,0] for i,n in enumerate(lengths)])
    heavy,_=store(root,"heavy",overlapping,rng.integers(0,256,(len(overlapping),32),np.uint8))
    with SubmapCatalog(gross) as view:
        add(view,heavy,"heavy",cell=1.)
        report["window_work"] = view.db.execute("SELECT work FROM map_session").fetchone()[0]
        if report["window_work"]!=_WINDOW_LANDMARKS:
            raise ValueError("unexpected aggregate search work")
        refused(gross,lambda: add(view,tiny,"excess-work"),"catalog work")
    report["refusals"].append("aggregate-window-work")


def workload(a,b,rotation,shift,details):
    import cv2
    cv2.setNumThreads(1)
    if (SOURCE+TARGET-OVERLAP != MAX_REFERENCE or _LANDMARKS != 16_384
            or _SESSIONS != 16 or _CELLS != 64 or _WINDOW_LANDMARKS != 32_768):
        raise ValueError("review the scale fixture after catalog bounds change")
    rng=np.random.default_rng(765431)
    fa=rng.integers(0,256,(SOURCE,32),np.uint8)
    fb=np.vstack([fa[:OVERLAP], rng.integers(0,256,(TARGET-OVERLAP,32),np.uint8)])
    report=dict(details, catalog_limits=dict(sessions=_SESSIONS,landmarks=_LANDMARKS,windows=_CELLS,
                window_landmarks=MAX_REFERENCE, combined_window_work=_WINDOW_LANDMARKS),
                thresholds=dict(peak_rss_bytes=MAX_RSS,merge_elapsed_ns=MAX_MERGE_NS,
                                map_max_error_m=MAX_MAP_ERROR_M), refusals=[])
    with TemporaryDirectory(prefix="aerospatial-map-scale-") as directory:
        root=Path(directory)
        start=perf_counter_ns()
        path_a, na=store(root,"source",a,fa)
        path_b, nb=store(root,"target",b,fb)
        report.update(incremental_elapsed_ns=perf_counter_ns()-start, observer_frames=na+nb)
        source_file, target_file=digest(path_a),digest(path_b)
        catalog=root/"catalog.sqlite"
        with SubmapCatalog(catalog) as view:
            add(view,path_a,"source")
            add(view,path_b,"target")
        with SubmapCatalog(catalog,read_only=True) as view:
            _, _, sa, _, _ = _snapshot(view.db,"source")
            _, _, sb, _, _ = _snapshot(view.db,"target")
        controls=rng.uniform(-.5,.5,(24,3))
        proof=dict(schema="aerospatial.independent-map-registration/1",units="meters",
                   source_frame="frame-source",target_frame="frame-target",
                   source_snapshot=sa,target_snapshot=sb,
                   references=[dict(id=f"control-{i}",role="fit" if i<12 else "holdout",
                               source=p.tolist(),target=(p@rotation.T+shift).tolist())
                               for i,p in enumerate(controls)])
        registration=root/"registration.json"
        registration.write_text(json.dumps(proof,allow_nan=False))
        options=dict(expected_source_snapshot=sa,expected_target_snapshot=sb,
                     registration_sha256=digest(registration))
        with SubmapCatalog(catalog) as view:
            refused(catalog, lambda: merge_sessions(view,"source","target",registration,
                    maximum_landmarks=MAX_REFERENCE-1,**options),"merged landmark capacity")
            report["refusals"].append("merged-landmarks")
            start=perf_counter_ns()
            result=merge_sessions(view,"source","target",registration,deadline_ns=start+MAX_MERGE_NS,**options)
            report["merge_elapsed_ns"]=perf_counter_ns()-start
        start=perf_counter_ns()
        with SubmapCatalog(catalog,read_only=True) as view:
            _,_,durable_source,_,_=_snapshot(view.db,"source")
            _,_,durable_target, merged, merged_words=_snapshot(view.db,"target")
            integrity=view.db.execute("PRAGMA integrity_check").fetchone()
        report["reopen_elapsed_ns"]=perf_counter_ns()-start
        if (durable_source!=sa or durable_target!=result["target_snapshot"] or integrity!=("ok",)
                or digest(path_a)!=source_file or digest(path_b)!=target_file
                or len(merged)!=MAX_REFERENCE or result["common_landmarks"]!=OVERLAP):
            raise ValueError("large map did not preserve sources and durable target")
        expected=dict(zip(map(bytes,fb),b))
        expected.update(zip(map(bytes,fa[OVERLAP:]),a[OVERLAP:]@rotation.T+shift))
        words=list(map(bytes,merged_words))
        if set(words)!=expected.keys() or len(words)!=len(set(words)):
            raise ValueError("merged descriptor identity coverage differs from expected")
        errors=np.linalg.norm(merged-np.asarray([expected[word] for word in words]),axis=1)
        report.update(shared_landmarks=result["common_landmarks"],merged_landmarks=len(merged),
                      map_max_error_m=float(errors.max()),
                      map_rmse_m=float(np.sqrt(np.mean(errors**2))),durable_snapshot=durable_target)
        # Preserve actual scale counters and exercise independent limits.
        windows=np.concatenate([rng.uniform(.025,.075,(8,3))+[float(i//8),float(i%8),0] for i in range(_CELLS)])
        window_file,_=store(root,"windows",windows,rng.integers(0,256,(len(windows),32),np.uint8))
        window_extra,_=store(root,"extra",windows[:8],rng.integers(0,256,(8,32),np.uint8))
        window_catalog=root/"windows-catalog.sqlite"
        with SubmapCatalog(window_catalog) as view:
            count, nw=add(view,window_file,"windows",cell=.5)
            if (count,nw)!=(len(windows),_CELLS):
                raise ValueError("unexpected catalog window boundary")
            refused(window_catalog,lambda: add(view,window_extra,"extra",cell=.5),"catalog work")
        report["refusals"].append("window-limit")
        report["window_boundary"]=nw
        boundary_cases(root,catalog,rng,report)
    report["peak_rss_bytes"]=peak_rss()
    report["passed"]=(report["peak_rss_bytes"]<=MAX_RSS and report["merge_elapsed_ns"]<=MAX_MERGE_NS
                      and report["map_max_error_m"]<=MAX_MAP_ERROR_M)
    return report


def synthetic():
    rng=np.random.default_rng(497011)
    a=rng.uniform(.05,.95,(SOURCE,3))
    r=np.array([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]])
    shift=np.array([1.,.02,.04])
    b=np.vstack([a[:OVERLAP]@r.T+shift,rng.uniform(.05,.95,(TARGET-OVERLAP,3))])
    return workload(a,b,r,shift,dict(source_kind="synthetic",seed=497011))


def recorded(path):
    return workload(*recorded_inputs(Path(path),SOURCE,TARGET,OVERLAP))


def _scenario_worker():
    try:
        report=recorded(sys.argv[2]) if sys.argv[1]=="recorded" else synthetic()
    except (ValueError,OSError,ImportError) as exc:
        report=dict(passed=False,error=str(exc))
    print(json.dumps(report,allow_nan=False,sort_keys=True))
    return 0 if report["passed"] else 1


def run_scenario(name, path=None):
    if name not in ("synthetic","recorded") or (name=="recorded")!=(path is not None):
        raise ValueError("invalid scene scale scenario")
    result=subprocess.run(
        [sys.executable,"-c","from aerospatial_tools.MapQualification.large_map_scale "
         "import _scenario_worker; raise SystemExit(_scenario_worker())",name]+([str(path)] if path is not None else []),
        capture_output=True, text=True, timeout=90, check=False,
        env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1"))
    report=json.loads(result.stdout)
    if result.returncode or report.get("passed") is not True:
        raise ValueError(report.get("error") or f"{name} scene limits exceeded: {report}")
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recorded-archive",required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        report=dict(passed=True,recorded=run_scenario("recorded",args.recorded_archive),
                    synthetic=run_scenario("synthetic"))
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        report=dict(passed=False,error=str(exc))
    print(json.dumps(report,allow_nan=False,sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
