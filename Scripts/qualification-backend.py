"""Measure actual geometry backend parity and latency; never promote a simulator."""
import argparse
import json
import math
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.geometry_dispatch import AcceleratorUnavailable, dispatch_project, dispatch_transform


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=('cpu','cuda'),default='cuda')
    parser.add_argument('--points',type=int,default=65536)
    parser.add_argument('--repeats',type=int,default=20)
    parser.add_argument('--max-p95-ms',type=float)
    args=parser.parse_args()
    if (not 1<=args.points<=1048576 or not 3<=args.repeats<=2000 or
            (args.max_p95_ms is not None and (not math.isfinite(args.max_p95_ms) or args.max_p95_ms<=0))):
        parser.error('invalid points, repeat count or p95 target')
    rng=np.random.default_rng(2304)
    points=rng.uniform(-4,4,(args.points,3))
    depth=rng.uniform(.2,14,(64,64))
    depth[12,13]=np.nan
    k=(120.,122.,31.5,31.5)
    r=np.array([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]])
    t=np.array([1.,2.,3.])
    x,y,z=points.T
    expected=np.column_stack((1-y,2+x,3+z))
    v,u=np.indices(depth.shape)
    expected_depth=np.column_stack(((1-(v-k[3])*depth/k[1]).ravel(),
                                    (2+(u-k[2])*depth/k[0]).ravel(),(3+depth).ravel()))
    times=[]
    errors=[]
    mismatch_reason=None
    free=[]
    try:
        for i in range(args.repeats+1):
            started=perf_counter_ns()
            a=dispatch_transform(points,r,t,preference=args.backend)
            b=dispatch_project(depth,k,r,t,preference=args.backend)
            host_elapsed=perf_counter_ns()-started
            if a.backend!=args.backend or b.backend!=args.backend:
                raise RuntimeError('unexpected backend substitution')
            if not np.array_equal(np.isnan(b.points),np.isnan(expected_depth)):
                mismatch_reason='invalid-depth-mask'
                break
            errors.append(max(float(np.max(np.abs(a.points-expected))),
                              float(np.nanmax(np.abs(b.points-expected_depth)))))
            if i:
                times.append(host_elapsed/1e6)
                if a.device_free_bytes is not None and b.device_free_bytes is not None:
                    free.append(min(a.device_free_bytes,b.device_free_bytes))
    except AcceleratorUnavailable as exc:
        print(json.dumps(dict(status='not-tested',requested=args.backend,reason=str(exc))))
        return 3
    except RuntimeError as exc:
        print(json.dumps(dict(status='fail',requested=args.backend,reason=str(exc))))
        return 1
    if mismatch_reason:
        print(json.dumps(dict(status='fail',requested=args.backend,reason=mismatch_reason)))
        return 1
    p95=sorted(times)[math.ceil(.95*len(times))-1]
    maximum=max(errors)
    passed=(maximum<=1e-8 and (args.max_p95_ms is None or p95<=args.max_p95_ms))
    print(json.dumps(dict(status='pass' if passed else 'fail',backend=args.backend,
                          physical_accelerator_qualified=passed and args.backend=='cuda',
                          scope='passive-geometry-parity-and-latency',points=args.points,samples=len(times),
                          p95_ms=p95,latency_scope='combined host wall time excluding warmup',
                          p95_target_ms=args.max_p95_ms,maximum_error_m=maximum,
                          minimum_device_free_bytes=min(free) if free else None,
                          thermal_and_power='not-measured'),allow_nan=False))
    return 0 if passed else 1


if __name__=='__main__':
    raise SystemExit(main())
