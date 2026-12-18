#!/usr/bin/env python3
"""Validate collected passive bench evidence; never command or attest a device."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

from aerospatial_tools.trajectory_review import _read_bytes

NS=1_000_000_000


def valid_hash(value,width):
    return type(value) is str and re.fullmatch('[0-9a-f]{'+str(width)+'}',value) is not None


def number(value,lo,hi):
    return type(value) in (int,float) and lo<=value<=hi and math.isfinite(value)


def stamp(value):
    if type(value) is not str or re.fullmatch('[1-9][0-9]{0,18}',value) is None:
        return None
    timestamp=int(value)
    return timestamp if timestamp<2**63 else None


def result(problems,**measurements):
    return dict(decision='evidence-rejected' if problems else 'observation-gates-met',
                attestation=False,problems=problems,**measurements)


def provenance(doc,schema):
    return (isinstance(doc,dict) and doc.get('schema')==schema
            and doc.get('physical_device') is True and doc.get('simulated') is False
            and valid_hash(doc.get('app_commit'),40) and valid_hash(doc.get('raw_log_sha256'),64)
            and all(type(doc.get(key)) is str and 1<=len(doc[key].strip())<=512
                    for key in ('independent_review','device_model')))


def audit_airpods(doc):
    if not provenance(doc,'aerospatial.passive-airpods/1'):
        return result(['physical recording, commit, source log and operator review required'])
    if doc.get('independent_orientation') is not True or doc.get('blinded_listener') is not True:
        return result(['independent reference and blinded listener observations required'])
    problems=[]
    hold=doc.get('stationary_hold')
    timestamps=[]
    worst=None
    if not isinstance(hold,list) or not 61<=len(hold)<=10000:
        problems.append('stationary series outside evidence bounds')
    else:
        for row in hold:
            if (not isinstance(row,dict) or stamp(row.get('time_ns')) is None or
                    row.get('physical_sample') is not True or
                    not all(number(row.get(prefix+axis+'_deg'),-180,180)
                            for prefix in ('','reference_') for axis in ('yaw','pitch','roll'))):
                problems.append('malformed or nonphysical orientation row')
                break
            t=stamp(row['time_ns'])
            if timestamps and not 0<t-timestamps[-1]<=2*NS:
                problems.append('orientation continuity gap or regression')
                break
            timestamps.append(t)
            error=max(abs((row[axis+'_deg']-row['reference_'+axis+'_deg']+180)%360-180)
                      for axis in ('yaw','pitch','roll'))
            worst=error if worst is None else max(worst,error)
        if not timestamps or timestamps[-1]-timestamps[0]<120*NS:
            problems.append('need 120 continuous seconds of stationary orientation')
        if worst is not None and worst>5:
            problems.append('observed orientation exceeded five-degree absolute error')
    previous=timestamps[-1] if timestamps else 0
    reconnect=doc.get('reconnects')
    if not isinstance(reconnect,list) or not 3<=len(reconnect)<=12:
        problems.append('need at least three separate reconnect trials')
    else:
        for row in reconnect:
            keys=('loss_ns','mute_ns','reconnect_ns','fresh_orientation_ns','first_cue_ns')
            values=[stamp(row.get(key)) for key in keys] if isinstance(row,dict) else []
            if len(values)!=5 or any(t is None for t in values):
                problems.append('invalid monotonic reconnect timestamps')
                continue
            loss,mute,connected,fresh,cue=values
            if (not previous<loss<=mute<connected<=fresh<=cue or mute-loss>2*NS or
                    connected-mute<NS or cue-connected>10*NS or type(row.get('stale_cues')) is not int
                    or row['stale_cues']!=0):
                problems.append('failed mute, fresh-sample ordering, reconnect bound or zero stale cues')
            previous=max(previous,cue)
    directions=('left','right','front','back','above','below')
    direction=doc.get('direction_trials')
    totals=Counter()
    correct=Counter()
    if not isinstance(direction,list) or not 18<=len(direction)<=600:
        problems.append('need at least 18 blinded direction observations')
    else:
        for row in direction:
            if not isinstance(row,dict) or row.get('expected') not in directions or row.get('reported') not in directions:
                problems.append('invalid direction observation')
                break
            totals[row['expected']]+=1
            correct[row['expected']]+=row['expected']==row['reported']
        if any(totals[key]<3 or 5*correct[key]<4*totals[key] for key in directions):
            problems.append('need three or more trials and 80% correct per direction, including vertical')
    return result(problems,worst_drift_deg=worst,reconnect_trials=len(reconnect) if isinstance(reconnect,list) else 0,
                  correct_by_direction=dict(correct))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind',choices=('airpods',))
    parser.add_argument('observations',type=Path)
    parser.add_argument('raw_log',type=Path)
    args=parser.parse_args()
    try:
        document=json.loads(_read_bytes(args.observations))
        report=audit_airpods(document)
        with args.raw_log.open('rb') as raw:
            actual=hashlib.file_digest(raw,'sha256').hexdigest()
        if not isinstance(document,dict) or document.get('raw_log_sha256')!=actual:
            report['decision']='evidence-rejected'
            report['problems'].append('raw log digest mismatch')
    except (OSError,ValueError,RecursionError) as exc:
        report=result([str(exc)])
    print(json.dumps(report,sort_keys=True,allow_nan=False))
    return 0 if report['decision']=='observation-gates-met' else 2


if __name__=='__main__':
    raise SystemExit(main())
