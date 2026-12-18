#!/usr/bin/env python3
"""Numerical Independent trajectory truth gate for pre-registered, independently measured field tracks."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from aerospatial_tools.trajectory_review import _read_bytes, _trajectory, review


def _identifier(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',value) is not None


def _bounded_float(value,limit):
    return type(value) in (int,float) and 0<=value<=limit and math.isfinite(value)


def evaluate(candidate,reference,registration):
    """Compute gates without transforming, rescaling, smoothing or fitting either input."""
    ef,et,ep,_=_trajectory(candidate)
    rf,rt,rp,_=_trajectory(reference)
    for doc,role in ((candidate,'estimator'),(reference,'independent-reference')):
        if (doc.get('role')!=role or doc.get('recording_kind')!='field'
                or doc.get('simulated') is not False or doc.get('source_clock_verified') is not True
                or not all(_identifier(doc.get(key)) for key in ('clock_id','capture_id','producer_id'))
                or type(doc.get('clock_uncertainty_ns')) is not int
                or not 0<=doc['clock_uncertainty_ns']<=2_000_000):
            raise ValueError('unverified field provenance or calibrated clock bound')
    if (ef!=rf or candidate['capture_id']!=reference['capture_id']
            or candidate['clock_id']!=reference['clock_id']
            or candidate['producer_id']==reference['producer_id'] or (et==rt and ep==rp)):
        raise ValueError('expected distinct producers in one already registered capture and clock')
    if (not isinstance(registration,dict) or registration.get('schema')!='aerospatial.field-registration/1'
            or registration.get('capture_id')!=candidate['capture_id'] or registration.get('frame_id')!=ef
            or registration.get('fit_source')!='surveyed-control-points'
            or type(registration.get('held_out_controls')) is not int
            or not 3<=registration['held_out_controls']<=1000
            or not _bounded_float(registration.get('held_out_p95_m'),.03)
            or not isinstance(registration.get('operator_review'),str)
            or not 1<=len(registration['operator_review'].strip())<=512):
        raise ValueError('separate surveyed alignment with at least three held-out controls is required')
    radius=5_000_000-candidate['clock_uncertainty_ns']-reference['clock_uncertainty_ns']
    report=review(candidate,reference,max_skew_ns=radius,divergence_m=.15)
    max_err=max((r['error_m'] for r in report['pairs']),default=None)
    span=[max(axis)-min(axis) for axis in zip(*rp)]
    baseline=max(span)
    gap=max((b-a for times in (et,rt) for a,b in zip(times,times[1:])),default=0)
    elapsed=min(et[-1],rt[-1])-max(et[0],rt[0])
    matched=report['matched']
    coverage=min(matched/len(et),matched/len(rt))
    gates=dict(duration=elapsed>=20_000_000_000,samples=matched>=100,coverage=coverage>=.95,
               continuity=gap<=500_000_000,moving_reference=baseline>=1.,
               rmse=report['rmse_m'] is not None and report['rmse_m']<=.10,
               p95=report['p95_m'] is not None and report['p95_m']<=.15,
               peak=max_err is not None and max_err<=.30)
    return dict(decision='numerical-gates-met' if all(gates.values()) else 'numerical-gates-failed',
                attestation=False,gates=gates,matched=matched,coverage=coverage,rmse_m=report['rmse_m'],
                p95_m=report['p95_m'],max_error_m=max_err,common_duration_ns=elapsed,max_gap_ns=gap,
                reference_axis_span_m=baseline,matching_radius_ns=radius)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('reference',type=Path)
    parser.add_argument('registration',type=Path)
    args=parser.parse_args()
    try:
        blobs=[_read_bytes(path) for path in (args.candidate,args.reference,args.registration)]
        result=evaluate(*(json.loads(blob) for blob in blobs))
        result['input_sha256']={role:sha256(raw).hexdigest() for role,raw in
                                zip(('candidate','reference','registration'),blobs)}
    except (ValueError,OSError,RecursionError) as exc:
        print(json.dumps(dict(decision='evidence-rejected',attestation=False,reason=str(exc))))
        return 2
    print(json.dumps(result,allow_nan=False,sort_keys=True))
    return 0 if result['decision']=='numerical-gates-met' else 2


if __name__=='__main__':
    raise SystemExit(main())
