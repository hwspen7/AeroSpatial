"""Export recorded map hypotheses as standard local PLY files.

Only separately admitted common-coordinate hypotheses are in the combined PLY.
Unregistered relative geometry remains in separate arbitrary-scale files.
"""
from pathlib import Path
import argparse,json,math,tempfile,os

PALETTE=((230,100,60),(61,177,222),(61,188,133),(205,167,57),(159,99,195),(240,155,180))


def write_ply(path,clouds):
    n=sum(len(p) for _,p in clouds)
    with path.open("x",encoding="ascii") as f:
        f.write("ply\nformat ascii 1.0\ncomment research hypothesis; no independently verified metric frame\n")
        f.write(f"element vertex {n}\nproperty double x\nproperty double y\nproperty double z\n")
        f.write("property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
        for idx,points in clouds:
            color=PALETTE[idx%len(PALETTE)]
            for v in points:
                if len(v)!=3 or not all(math.isfinite(x) for x in v):raise ValueError("invalid point")
                f.write(f"{v[0]:.10g} {v[1]:.10g} {v[2]:.10g} {color[0]} {color[1]} {color[2]}\n")
    return n


def run(graph,placement,out):
    if out.exists() or out.is_symlink():raise FileExistsError("result exists")
    positioned=placement["common_coordinate_hypotheses"];separate=placement["unplaced_components"]
    ids=[p["source_component"] for p in positioned]
    if sorted(ids+separate)!=list(range(len(graph["components"]))) or len(set(ids+separate))!=len(ids+separate):
        raise ValueError("incomplete or overlapping component placement disposition")
    with tempfile.TemporaryDirectory(dir=out.parent,prefix="map-export-") as tmp:
        target=Path(tmp)/"result";target.mkdir()
        placed=write_ply(target/"provisional-common-frame.ply",[(p["source_component"],p["points"]) for p in positioned])
        relative=target/"unregistered-relative-components";relative.mkdir()
        n=0
        for i in separate:n+=write_ply(relative/f"component-{i:03d}.ply",[(i,graph["components"][i]["points"])])
        meta={"scope":"provisional common recorded position frame and separate unscaled visual clouds",
              "placed_components":len(ids),"placed_points":placed,"unplaced_components":len(separate),
              "unplaced_points":n,"metric_map":0,"independent_reference":0}
        (target/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n")
        if out.exists() or out.is_symlink():raise FileExistsError("output exists")
        os.rename(target,out)
    return meta


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();r=run(json.loads((a.recording/"relative-multisampling-map-transforms.json").read_text()),
                        json.loads((a.recording/"relative-map-telemetry-placement.json").read_text()),a.output)
    print(json.dumps(r))
if __name__=="__main__":main()
