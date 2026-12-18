"""Reproducible synthetic map regression and foreground timing. Run from the project root."""
import json
import tempfile
import time
from pathlib import Path
import numpy as np
from aerospatial_tools.metric_slam import MetricMap


def qualify():
    rng = np.random.default_rng(8)
    base = rng.uniform([-1,-1,1],[1,1,3],(90,3))
    counts = dict(tp=0,fp=0,fn=0,tn=0)
    errors = []
    for mode in ('stationary','straight','revisit'):
        for run in range(3):
            with MetricMap(':memory:','rig',tolerance_m=.04) as mapping:
                truth = [0,.1,.2,.3] if mode == 'straight' else (
                         [0,.1,.2,0] if mode == 'revisit' else [0]*4)
                for i,x in enumerate(truth):
                    points = base - [x,0,0] + rng.normal(0,.0003,base.shape)
                    if mode == 'revisit' and i==1:
                        points[40:60,0] -= .02
                    visible = (range(90) if mode!='revisit' else
                               [range(40),range(20,60),range(40,80),[*range(20),*range(60,80)]][i])
                    mapping.observe(i+1,{str(j):points[j] for j in visible})
                def ate():
                    xyz = np.array([p['xyz'] for p in mapping.scene()['trajectory']])
                    xyz[:,0] -= truth
                    return float(np.sqrt(np.mean(np.sum(xyz**2,axis=1))))
                before = ate()
                result = mapping.optimize()
                detected = bool(result and result.loops)
                counts[('t' if detected == (mode=='revisit') else 'f')+('p' if detected else 'n')] += 1
                if mode == 'revisit':
                    errors.append((before,ate()))
    if counts != dict(tp=3,fp=0,fn=0,tn=6) or not all(a>b for a,b in errors):
        raise ValueError((counts,errors))
    durations = []
    with tempfile.TemporaryDirectory() as root:
        with MetricMap(Path(root)/'map.db','rig',max_frames=100,loop_interval=25,tolerance_m=.04) as m:
            for i in range(100):
                points = base - [.01*i,0,0] + rng.normal(0,.001,base.shape)
                start = time.perf_counter()
                m.observe(i+1,{str(k):p for k,p in enumerate(points)})
                durations.append(1000*(time.perf_counter()-start))
            report = m.flush()
            if not report or report.frames != 100 or report.loops:
                raise ValueError('invalid final revision')
            return dict(synthetic=True,seed=8,counts=counts,precision=1.,recall=1.,
                        revisit_ate_m_before_after=errors,frames=report.frames,
                        p95_ms=float(np.percentile(durations,95)),p99_ms=float(np.percentile(durations,99)),
                        frame100_ms=durations[-1],coalesced=m.coalesced,discarded=m.discarded)


if __name__ == '__main__':
    print(json.dumps(qualify(),allow_nan=False))
