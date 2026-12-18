"""Package exact iPhone app exports and measured clock/relaunch evidence."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import zipfile

from aerospatial_tools.Devices.device_workspace import create_private, json_bytes, open_exact
from aerospatial_tools.PhysicalEvidence.passive_device_evidence import (
    IPHONE_APP_TRACE_SET, MAX_IPHONE_TRACE, MAX_IPHONE_CLOCK_REVIEW,
    _unique_trace_fields, project_iphone_trace_set,
)


def build_trace_set(traces,clock_raw):
    if not 0<len(clock_raw)<=MAX_IPHONE_CLOCK_REVIEW:
        raise ValueError('independent clock review exceeds size limit')
    clock=json.loads(clock_raw,object_pairs_hook=_unique_trace_fields)
    observations,_,_=project_iphone_trace_set(traces,clock)
    files=[('clock-review.json',clock_raw)]+[(f'trace-{i:03}.jsonl',content) for i,content in enumerate(traces)]
    manifest=dict(schema=IPHONE_APP_TRACE_SET,files=[dict(name=name,sha256=sha256(raw).hexdigest(),bytes=len(raw))
                                                     for name,raw in files])
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_STORED) as archive:
        archive.writestr('manifest.json',json_bytes(manifest))
        for name,raw in files:
            archive.writestr(name,raw)
    return output.getvalue(),observations


def load(path,limit):
    with open_exact(path,limit) as stream:
        value=stream.read(limit+1)
    if len(value)>limit:
        raise ValueError('iPhone evidence input exceeds bound')
    return value


def write(path,content):
    with create_private(path) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clock-review',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--observations-output',required=True,type=Path)
    parser.add_argument('originals',nargs='+',type=Path)
    args=parser.parse_args()
    try:
        if not 2<=len(args.originals)<=12:
            raise ValueError('provide two to twelve original app resource traces in measured order')
        if (os.path.lexists(args.output) or os.path.lexists(args.observations_output)
                or args.output.resolve()==args.observations_output.resolve()):
            raise ValueError('output files must be distinct and must not exist')
        original=[load(path,MAX_IPHONE_TRACE) for path in args.originals]
        archive,observations=build_trace_set(original,load(args.clock_review,MAX_IPHONE_CLOCK_REVIEW))
        write(args.output,archive)
        write(args.observations_output,json_bytes(observations))
        print(json.dumps(dict(raw_log_format=IPHONE_APP_TRACE_SET,archive_sha256=sha256(archive).hexdigest(),
                              originals=len(original),projected_observations=len(observations),attestation=False)))
        return 0
    except (OSError,ValueError,TypeError,RecursionError,zipfile.BadZipFile) as error:
        parser.exit(1,f'iPhone trace-set construction declined: {error}\n')


if __name__=='__main__':
    raise SystemExit(main())
