#!/usr/bin/env python3
"""Validate collected passive bench evidence; never command or attest a device."""
import argparse
from collections import Counter
import hashlib
import io
import json
import math
from pathlib import Path
import re
import zipfile

from aerospatial_tools.PhysicalEvidence import stream_sha256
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
IPHONE_APP_TRACE_SET='aerospatial.iphone-resource-trace-set/1'
IPHONE_CLOCK_REVIEW='aerospatial.iphone-clock-review/1'
MAX_IPHONE_TRACE=4*1024**2
MAX_IPHONE_TRACE_SET=52*1024**2
MAX_IPHONE_CLOCK_REVIEW=256*1024
_IPHONE_SAMPLE_FIELDS={'thermal_state','battery_percent','charging','rss_mib','free_bytes','durable_records'}


def _unique_trace_fields(fields):
    value={}
    for name,item in fields:
        if name in value:
            raise ValueError('duplicate iPhone resource-trace field')
        value[name]=item
    return value


def _iphone_trace(raw, *, allow_unclosed=False):
    if not raw.endswith(b'\n') or len(raw)>MAX_IPHONE_TRACE:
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
        events.append((event,time))
    kinds=[event for event,_ in events]
    expected_stop=(kinds.count('stop')==1 and kinds[-1]=='stop') or (allow_unclosed and 'stop' not in kinds)
    if len(events)<3 or kinds[0]!='start' or kinds.count('start')!=1 or not expected_stop:
        raise ValueError('expected one complete iPhone resource trace or an explicitly reviewed relaunch segment')
    return samples,events


def bind_iphone_app_trace(raw,document):
    """Match one original app resource trace with no claims of attestation."""
    samples,_=_iphone_trace(raw)
    if (not isinstance(document,dict) or json.dumps(samples,sort_keys=True,allow_nan=False)
            !=json.dumps(document.get('observations'),sort_keys=True,allow_nan=False)):
        raise ValueError('observations differ from the exact iPhone app resource samples')
    return len(samples)



_RELAUNCH_FIELDS={'kind','start_ns','recovered_ns','before_sha256','recovered_sha256',
                  'fresh_resume','duplicates','uncommitted_published'}
_RELAUNCH_LINKS={'before_trace_sha256','after_trace_sha256'}


def _clock_offsets(segment,events):
    anchors=segment.get('anchors') if isinstance(segment,dict) else None
    if not isinstance(anchors,list) or len(anchors)!=3:
        raise ValueError('exactly three independent clock anchors required per iPhone trace')
    observed=set(events)
    used=[]
    lower,upper=-2**63,2**63
    for anchor in anchors:
        if not isinstance(anchor,dict) or set(anchor)!={'event','elapsed_ns','reference_ns','uncertainty_ns'}:
            raise ValueError('invalid iPhone clock anchors')
        event=anchor['event']
        elapsed,reference=stamp(anchor['elapsed_ns']),stamp(anchor['reference_ns'])
        delta=anchor['uncertainty_ns']
        if (not isinstance(event,str) or elapsed is None or reference is None
                or (event,elapsed) not in observed or type(delta) is not int or not 1<=delta<=2_000_000
                or (used and (elapsed<=used[-1][1] or reference<=used[-1][2]))):
            raise ValueError('clock anchors must correspond to distinct ordered observed events')
        used.append((event,elapsed,reference))
        lower=max(lower,reference-delta-elapsed)
        upper=min(upper,reference+delta-elapsed)
    if used[0][:2]!=events[0] or used[-1][:2]!=events[-1] or lower>upper:
        raise ValueError('clock anchors do not bracket and agree on one clock translation')
    return lower,upper


def _relaunch_proof(proof,before,after,previous_end,next_start):
    if not isinstance(proof,dict) or set(proof)!=_RELAUNCH_FIELDS|_RELAUNCH_LINKS:
        raise ValueError('a measured process relaunch is required at each trace boundary')
    start,end=stamp(proof.get('start_ns')),stamp(proof.get('recovered_ns'))
    if (proof.get('before_trace_sha256')!=before or proof.get('after_trace_sha256')!=after
            or proof.get('kind')!='process-relaunch' or start is None or end is None
            or not previous_end<=start<=next_start[0]<=next_start[1]<=end or not 0<end-start<=30*NS
            or not valid_hash(proof.get('before_sha256'),64)
            or proof.get('before_sha256')!=proof.get('recovered_sha256')
            or proof.get('fresh_resume') is not True
            or any(type(proof.get(k)) is not int or proof[k]!=0 for k in ('duplicates','uncommitted_published'))):
        raise ValueError('trace boundary lacks matching, fresh and timely measured relaunch evidence')
    return {key:proof[key] for key in _RELAUNCH_FIELDS}


def project_iphone_trace_set(traces,clock):
    """Project original app samples using independently reviewed clock evidence."""
    if (not isinstance(clock,dict) or set(clock)!={'schema','clock_id','measurement','segments','boundaries'}
            or clock['schema']!=IPHONE_CLOCK_REVIEW or clock['measurement']!='independent-reference'
            or not isinstance(clock['clock_id'],str) or not 1<=len(clock['clock_id'].strip())<=128
            or not isinstance(clock['segments'],list) or not isinstance(clock['boundaries'],list)
            or not 2<=len(traces)<=12 or len(clock['segments'])!=len(traces)
            or len(clock['boundaries'])!=len(traces)-1):
        raise ValueError('missing bounded, independently reviewed iPhone trace clock and relaunch records')
    rows=[]
    relaunches=[]
    hashes=set()
    previous_hash=None
    previous_end=None
    previous_sample=None
    first_sample=None
    completed_records=0
    for index,(raw,reference) in enumerate(zip(traces,clock['segments'])):
        key=hashlib.sha256(raw).hexdigest()
        if (not isinstance(reference,dict) or set(reference)!={'trace_sha256','anchors'}
                or reference['trace_sha256']!=key or key in hashes):
            raise ValueError('iPhone trace was repeated or differs from its reviewed clock provenance')
        hashes.add(key)
        samples,events=_iphone_trace(raw,allow_unclosed=index<len(traces)-1)
        if not samples:
            raise ValueError('iPhone trace segment has no resource samples')
        low,high=_clock_offsets(reference,events)
        offset=(low+high)//2
        start=events[0][1]
        if not 0<start+low<=events[-1][1]+high<2**63:
            raise ValueError('projected iPhone trace clock overflow or nonpositive time')
        if previous_hash is not None:
            relaunches.append(_relaunch_proof(clock['boundaries'][index-1],previous_hash,key,
                                              previous_end,(start+low,start+high)))
        start_count=samples[0].get('durable_records')
        counter=-1
        for sample in samples:
            tick=int(sample['time_ns'])
            count=sample.get('durable_records')
            if type(count) is not int or not 0<=count<=2**52 or count<counter:
                raise ValueError('invalid or regressing original iPhone durable record count')
            counter=count
            stamp_interval=(tick+low,tick+high)
            if previous_sample is not None:
                if previous_sample[2]==index:
                    separation=tick-previous_sample[3]
                else:
                    if previous_sample[1]>=stamp_interval[0]:
                        raise ValueError('iPhone resource samples overlap across independently aligned traces')
                    separation=stamp_interval[1]-previous_sample[0]
                if not 0<separation<=90*NS:
                    raise ValueError('iPhone resource samples have a gap above the measured bound')
            else:
                first_sample=stamp_interval
            previous_sample=(*stamp_interval,index,tick)
            # Per-process counters restart. Only observed within-process
            # increments count; a gap and the first sample get no credit.
            rows.append(dict(sample,time_ns=str(tick+offset),durable_records=completed_records+count-start_count))
            if len(rows)>10000:
                raise ValueError('combined iPhone resource sample count exceeds limit')
        completed_records+=counter-start_count
        previous_hash=key
        previous_end=events[-1][1]+high
    return rows,relaunches,previous_sample[0]-first_sample[1]


def read_iphone_trace_set(raw):
    if len(raw)>MAX_IPHONE_TRACE_SET:
        raise ValueError('iPhone trace set exceeds size limit')
    with zipfile.ZipFile(io.BytesIO(raw),'r') as archive:
        members=archive.infolist()
        if not 4<=len(members)<=14:
            raise ValueError('invalid iPhone trace archive entry count')
        expected=['manifest.json','clock-review.json']+[f'trace-{i:03}.jsonl' for i in range(len(members)-2)]
        if [member.filename for member in members]!=expected:
            raise ValueError('unexpected, reordered or repeated iPhone archive names')
        lower_caps=[MAX_IPHONE_CLOCK_REVIEW]*2+[MAX_IPHONE_TRACE]*(len(members)-2)
        for member,limit in zip(members,lower_caps):
            if (member.is_dir() or member.compress_type!=zipfile.ZIP_STORED
                    or not 0<member.file_size<=limit or member.file_size!=member.compress_size
                    or member.flag_bits&1):
                raise ValueError('unexpected iPhone archive entry size or encoding')
        metadata=json.loads(archive.read(members[0]),object_pairs_hook=_unique_trace_fields)
        contents=[archive.read(member) for member in members[1:]]
    checks=[dict(name=name,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
            for name,data in zip(expected[1:],contents)]
    if metadata!=dict(schema=IPHONE_APP_TRACE_SET,files=checks):
        raise ValueError('iPhone archive does not match exact original raw file digests')
    clock=json.loads(contents[0],object_pairs_hook=_unique_trace_fields)
    return contents[1:],clock


def bind_iphone_trace_set(raw,document):
    """Bind an independently clocked relaunch across unmodified app traces."""
    try:
        traces,clock=read_iphone_trace_set(raw)
    except (zipfile.BadZipFile,RuntimeError) as error:
        raise ValueError('invalid iPhone app trace archive') from error
    samples,relaunches,duration=project_iphone_trace_set(traces,clock)
    if not isinstance(document,dict) or not isinstance(document.get('interruptions'),list):
        raise ValueError('reviewed process relaunch records are required')
    reported=[{key:row.get(key) for key in _RELAUNCH_FIELDS} for row in document['interruptions']
              if isinstance(row,dict) and row.get('kind')=='process-relaunch']
    if json.dumps(reported,sort_keys=True,allow_nan=False)!=json.dumps(relaunches,sort_keys=True,allow_nan=False):
        raise ValueError('observations do not match the measured iPhone relaunch boundaries')
    if json.dumps(samples,sort_keys=True,allow_nan=False)!=json.dumps(document.get('observations'),sort_keys=True,allow_nan=False):
        raise ValueError('observations differ from the exact independently aligned iPhone samples')
    return dict(exact_app_resource_rows=len(samples),app_trace_files=len(traces),
                bound_relaunches=len(relaunches),observed_minimum_duration_ns=duration)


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
            declared_format=document.get('raw_log_format') if isinstance(document,dict) else None
            if args.kind=='iphone-endurance' and prefix.startswith(b'PK\x03\x04'):
                if declared_format!=IPHONE_APP_TRACE_SET:
                    raise ValueError('iPhone archive requires the explicit app trace-set format')
            if args.kind=='iphone-endurance' and declared_format==IPHONE_APP_TRACE_SET:
                content=raw.read(MAX_IPHONE_TRACE_SET+1)
                bound=bind_iphone_trace_set(content,document)
                report.update(bound)
                if bound['observed_minimum_duration_ns']<3600*NS:
                    report['decision']='evidence-rejected'
                    report['problems'].append('independently aligned duration lower bound is under one hour')
                actual=hashlib.sha256(content).hexdigest()
            elif args.kind=='iphone-endurance' and (declared_format==IPHONE_APP_TRACE or IPHONE_APP_TRACE.encode() in prefix):
                content=raw.read(MAX_IPHONE_TRACE+1)
                report['exact_app_resource_rows']=bind_iphone_app_trace(content,document)
                actual=hashlib.sha256(content).hexdigest()
            else:
                actual=stream_sha256(raw)
        if not isinstance(document,dict) or document.get('raw_log_sha256')!=actual:
            report['decision']='evidence-rejected'
            report['problems'].append('raw log digest mismatch')
    except (OSError,ValueError,RecursionError) as exc:
        report=result([str(exc)])
    print(json.dumps(report,sort_keys=True,allow_nan=False))
    return 0 if report['decision']=='observation-gates-met' else 2


if __name__=='__main__':
    raise SystemExit(main())
