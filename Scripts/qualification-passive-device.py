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


def audit_passive_camera(doc):
    """Check only the metadata of stationary, non-actuated observations."""
    metrics=dict(powered_performance=None,worst_static_error_deg=None,observations_checked=0)
    if not provenance(doc,'aerospatial.passive-camera-orientation/1'):
        return result(['physical passive trace, commit and operator review required'],**metrics)
    if (doc.get('standard_output_disabled') is not True or
            doc.get('independently_observed') is not True or
            type(doc.get('output_events')) is not int or doc['output_events']!=0 or
            type(doc.get('stale_updates')) is not int or doc['stale_updates']!=0):
        return result(['require stationary independent observations and zero output/stale updates'],**metrics)
    rows=doc.get('observations')
    if not isinstance(rows,list) or not 31<=len(rows)<=10000:
        return result(['insufficient passive observations'],**metrics)
    earliest=None
    previous=None
    worst=0.
    for row in rows:
        if (not isinstance(row,dict) or row.get('physical_sample') is not True or
                not number(row.get('reported_deg'),-180,180) or
                not number(row.get('reference_deg'),-180,180) or stamp(row.get('time_ns')) is None):
            return result(['malformed passive observation'],**metrics)
        t=stamp(row['time_ns'])
        if previous is not None and not 0<t-previous<=NS:
            return result(['stale, repeated or missing passive observations'],**metrics)
        if earliest is None:
            earliest=t
        previous=t
        worst=max(worst,abs((row['reported_deg']-row['reference_deg']+180)%360-180))
    metrics.update(worst_static_error_deg=worst,observations_checked=len(rows))
    problems=[]
    if previous-earliest<30*NS:
        problems.append('need 30 seconds of continuously observed static metadata')
    if worst>5:
        problems.append('static observation exceeded five-degree error')
    return result(problems,**metrics)

def audit_iphone_endurance(doc):
    if not provenance(doc,'aerospatial.iphone-endurance/1'):
        return result(['physical iPhone trace, commit and independent review required'])
    if (type(doc.get('os_version')) is not str or not doc['os_version'].strip() or
            doc.get('sustained_local_capture') is not True or
            not number(doc.get('project_battery_budget_points'),1,30) or
            not number(doc.get('project_rss_limit_mib'),1,4096) or
            any(type(doc.get(k)) is not int or doc[k]!=0 for k in ('unexpected_exits','durable_corruptions'))):
        return result(['capture, predeclared resource limits, or zero failure counters not established'])
    rows=doc.get('observations')
    if not isinstance(rows,list) or not 61<=len(rows)<=10000:
        return result(['require at least 61 physical iPhone samples'])
    stamps=[]
    counters=[]
    battery=[]
    peak_rss=0.
    min_free=None
    problems=[]
    for row in rows:
        if (not isinstance(row,dict) or stamp(row.get('time_ns')) is None or
                not number(row.get('battery_percent'),0,100) or
                not number(row.get('rss_mib'),0.01,65536) or
                type(row.get('free_bytes')) is not int or not 1<=row['free_bytes']<=2**52 or
                type(row.get('durable_records')) is not int or not 0<=row['durable_records']<=2**52):
            return result(['missing or malformed iPhone resource observation'])
        t=stamp(row['time_ns'])
        if stamps and not 0<t-stamps[-1]<=90*NS:
            return result(['observation gap or timestamp regression'])
        if counters and row['durable_records']<counters[-1]:
            return result(['durable record counter regressed'])
        if row.get('thermal_state') not in ('nominal','fair') or row.get('charging') is not False:
            return result(['thermal state was not nominal/fair or device was charging'])
        stamps.append(t)
        counters.append(row['durable_records'])
        battery.append(row['battery_percent'])
        peak_rss=max(peak_rss,row['rss_mib'])
        min_free=row['free_bytes'] if min_free is None else min(min_free,row['free_bytes'])
    elapsed=(stamps[-1]-stamps[0])/NS
    records=counters[-1]-counters[0]
    discharge=max(0.,battery[0]-min(battery))
    if elapsed<3600 or records<600:
        problems.append('need a one-hour observation and at least 600 distinct durable records')
    if peak_rss>doc['project_rss_limit_mib'] or discharge>doc['project_battery_budget_points']:
        problems.append('RSS or battery use exceeded the predeclared project budget')
    trials=doc.get('interruptions')
    wanted={'background-return','process-relaunch','storage-denial'}
    observed=set()
    previous=stamps[0]
    if not isinstance(trials,list) or not 3<=len(trials)<=12:
        problems.append('need three or more distinct verified interruption trials')
    else:
        for row in trials:
            if not isinstance(row,dict) or type(row.get('kind')) is not str or row['kind'] not in wanted:
                problems.append('unrecognized interruption')
                continue
            begin,end=stamp(row.get('start_ns')),stamp(row.get('recovered_ns'))
            if (begin is None or end is None or not previous<begin<end<=stamps[-1] or end-begin>30*NS
                    or not valid_hash(row.get('before_sha256'),64)
                    or row.get('before_sha256')!=row.get('recovered_sha256')
                    or row.get('fresh_resume') is not True
                    or any(type(row.get(k)) is not int or row[k]!=0 for k in ('duplicates','uncommitted_published'))):
                problems.append('interruption lost checkpoint identity, published invalid data, or recovered late')
                continue
            previous=end
            observed.add(row['kind'])
        if observed!=wanted:
            problems.append('background, relaunch and measured storage denial must each be verified')
    return result(problems,duration_seconds=elapsed,fresh_durable_records=records,peak_rss_mib=peak_rss,
                  battery_used_points=discharge,min_free_bytes=min_free,verified_interruption_kinds=sorted(observed))




IPHONE_APP_TRACE='aerospatial.iphone-resource-trace/1'
_IPHONE_SAMPLE_FIELDS={'thermal_state','battery_percent','charging','rss_mib','free_bytes','durable_records'}


def _unique_trace_fields(fields):
    value={}
    for name,item in fields:
        if name in value:
            raise ValueError('duplicate iPhone resource-trace field')
        value[name]=item
    return value


def bind_iphone_app_trace(raw, document):
    """Match the observed app resource samples, with no claims of attestation."""
    if not raw.endswith(b'\n') or len(raw)>4*1024*1024:
        raise ValueError('incomplete or oversized iPhone resource trace')
    samples=[]
    events=[]
    previous=0
    for line in raw.split(b'\n')[:-1]:
        if not line or len(line)>1024 or len(events)>=10000:
            raise ValueError('iPhone trace line or sample capacity exceeded')
        row=json.loads(line,object_pairs_hook=_unique_trace_fields)
        if not isinstance(row,dict) or row.get('schema')!=IPHONE_APP_TRACE or row.get('source')!='ios-process':
            raise ValueError('expected an iOS app resource trace, not simulator output')
        event=row.get('event')
        time=stamp(row.get('time_ns'))
        if time is None or time<=previous:
            raise ValueError('iPhone resource trace clock regressed')
        previous=time
        common={'event','schema','source','time_ns'}
        if event=='sample' and row.keys()==common|_IPHONE_SAMPLE_FIELDS:
            samples.append({key:row[key] for key in _IPHONE_SAMPLE_FIELDS|{'time_ns'}})
        elif event not in ('start','stop','background','foreground') or row.keys()!=common:
            raise ValueError('invalid iPhone resource event or fields')
        events.append(event)
    if len(events)<3 or events[0]!='start' or events[-1]!='stop' or events.count('start')!=1 or events.count('stop')!=1:
        raise ValueError('expected one complete iPhone resource trace')
    if (not isinstance(document,dict) or json.dumps(samples,sort_keys=True,allow_nan=False)
            !=json.dumps(document.get('observations'),sort_keys=True,allow_nan=False)):
        raise ValueError('observations differ from the exact iPhone app resource samples')
    return len(samples)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind',choices=('airpods','passive-camera','iphone-endurance'))
    parser.add_argument('observations',type=Path)
    parser.add_argument('raw_log',type=Path)
    args=parser.parse_args()
    try:
        document=json.loads(_read_bytes(args.observations))
        checks={'airpods':audit_airpods,'passive-camera':audit_passive_camera,
                'iphone-endurance':audit_iphone_endurance}
        report=checks[args.kind](document)
        with args.raw_log.open('rb') as raw:
            prefix=raw.read(1024) if args.kind=='iphone-endurance' else b''
            raw.seek(0)
            declared_app=(isinstance(document,dict)
                          and document.get('raw_log_format')==IPHONE_APP_TRACE)
            if args.kind=='iphone-endurance' and (declared_app or IPHONE_APP_TRACE.encode() in prefix):
                content=raw.read(4*1024*1024+1)
                report['exact_app_resource_rows']=bind_iphone_app_trace(content,document)
                actual=hashlib.sha256(content).hexdigest()
            else:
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
