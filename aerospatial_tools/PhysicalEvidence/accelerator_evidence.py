#!/usr/bin/env python3
"""Check Accelerator efficiency accelerator benchmark evidence; does not attest hardware or run it."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from aerospatial_tools.PhysicalEvidence import stream_sha256
from aerospatial_tools.trajectory_review import _read_bytes


def number(value,lo,hi):
    return type(value) in (int,float) and lo<=value<=hi and math.isfinite(value)


def digest(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}',value) is not None


def audit(profile,cpu,accelerated):
    def report(problems):
        return dict(decision='evidence-rejected' if problems else 'numerical-gates-met',
                    attestation=False,problems=problems)
    if not all(isinstance(v,dict) for v in (profile,cpu,accelerated)):
        return report(['expected three JSON objects'])
    target=profile.get('target')
    placements={'nvidia-cuda':'cuda-timeline','apple-ane':'coreml-instruments-neural-engine',
                'apple-gpu':'coreml-instruments-gpu'}
    if (type(target) is not str or target not in placements or
            profile.get('schema')!='aerospatial.accelerator-evidence/1' or
            profile.get('physical_device') is not True or profile.get('simulated') is not False or
            profile.get('placement')!=placements[target] or
            not all(digest(profile.get(k)) for k in ('workload_sha256','trace_sha256')) or
            not all(type(profile.get(k)) is str and profile[k].strip() for k in ('device_model','independent_review'))):
        return report(['missing independently reviewed physical execution placement'])
    problems=[]
    if (not number(profile.get('seconds'),600,86400) or type(profile.get('power_samples')) is not int
            or not 60<=profile['power_samples']<=1_000_000 or
            not number(profile.get('average_power_w'),.01,1500) or
            not number(profile.get('project_power_budget_w'),.01,1500) or
            profile['average_power_w']>profile['project_power_budget_w'] or
            profile.get('thermal_throttled') is not False):
        problems.append('insufficient duration/power readings, exceeded declared budget, or throttling')
    if target=='nvidia-cuda':
        if (not number(profile.get('peak_temperature_c'),-20,120) or
                not number(profile.get('temperature_limit_c'),1,120) or
                profile['peak_temperature_c']>profile['temperature_limit_c']):
            problems.append('missing temperature evidence or exceeded device-specific predeclared limit')
        for result,backend in ((cpu,'cpu'),(accelerated,'cuda')):
            if (result.get('scope')!='passive-geometry-parity-and-latency' or result.get('backend')!=backend or
                    type(result.get('points')) is not int or result['points']!=262144 or
                    not number(result.get('maximum_error_m'),0,1e-8)):
                problems.append('missing same-workload CUDA/CPU parity')
        if accelerated.get('physical_accelerator_qualified') is not True:
            problems.append('CUDA parity was not run on a physical accelerator')
    else:
        if profile.get('peak_thermal_state') not in ('nominal','fair'):
            problems.append('missing Apple thermal trace or serious/critical state observed')
        backend='neural-engine' if target=='apple-ane' else 'gpu'
        for result,wanted in ((cpu,'cpu-only'),(accelerated,backend)):
            if (result.get('scope')!='same-artifact-coreml' or result.get('backend')!=wanted or
                    not all(digest(result.get(key)) for key in ('model_sha256','inputs_sha256')) or
                    result.get('agrees_with_cpu') is not True or
                    not number(result.get('numeric_tolerance'),1e-12,.01) or
                    not number(result.get('maximum_abs_error'),0,result['numeric_tolerance'])):
                problems.append('missing same-model Core ML output parity')
        if any(cpu.get(k)!=accelerated.get(k) for k in ('model_sha256','inputs_sha256','numeric_tolerance')):
            problems.append('Core ML model, inputs or predeclared tolerance differ')
    for result in (cpu,accelerated):
        if (result.get('status')!='pass' or type(result.get('samples')) is not int
                or not 100<=result['samples']<=2000 or not number(result.get('p95_ms'),.000001,60000)):
            problems.append('need at least 100 valid timed samples per backend')
    if not problems and accelerated['p95_ms']>=cpu['p95_ms']:
        problems.append('accelerator p95 did not improve on the measured CPU baseline')
    return report(problems)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('profile','cpu','accelerated','trace'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    try:
        raw=[_read_bytes(p) for p in (args.profile,args.cpu,args.accelerated)]
        docs=[json.loads(blob) for blob in raw]
        result=audit(*docs)
        profile=docs[0]
        with args.trace.open('rb') as file:
            trace_digest=stream_sha256(file)
        if not isinstance(profile,dict) or any(profile.get(k)!=v for k,v in (
                ('trace_sha256',trace_digest),('cpu_report_sha256',hashlib.sha256(raw[1]).hexdigest()),
                ('accelerated_report_sha256',hashlib.sha256(raw[2]).hexdigest()))):
            result['decision']='evidence-rejected'
            result['problems'].append('trace or input report digest mismatch')
    except (OSError,ValueError,RecursionError) as exc:
        result=dict(decision='evidence-rejected',attestation=False,problems=[str(exc)])
    print(json.dumps(result,sort_keys=True))
    return 0 if result['decision']=='numerical-gates-met' else 2


if __name__=='__main__':
    raise SystemExit(main())
