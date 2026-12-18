"""Collect actual device-wide NVIDIA driver observations without changing GPU state."""
import argparse
import csv
from hashlib import sha256
from math import isfinite
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns,sleep

_UUID=re.compile(r'GPU-[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}')
_QUERY='uuid,power.draw,temperature.gpu,utilization.gpu,clocks_event_reasons.active'
_THERMAL_OR_HW_SLOWDOWN=0x08|0x20|0x40


def decode_nvidia(csv_text,device):
    if len(csv_text)>4096:
        raise ValueError('driver telemetry response is too large')
    try:
        records=list(csv.reader(csv_text.splitlines(),skipinitialspace=True,strict=True))
    except csv.Error as error:
        raise ValueError('malformed NVIDIA telemetry CSV') from error
    if len(records)!=1 or len(records[0])!=5:
        raise ValueError('driver did not report exactly one full device record')
    actual,power,temperature,utilization,clock=map(str.strip,records[0])
    if actual!=device or _UUID.fullmatch(actual) is None:
        raise ValueError('driver response changed physical GPU identifier')
    if not re.fullmatch(r'0x[0-9a-fA-F]{1,16}',clock):
        raise ValueError('driver did not report clock event reasons')
    try:
        power,temperature,utilization,reasons=float(power),int(temperature),int(utilization),int(clock,16)
    except ValueError as error:
        raise ValueError('driver did not report numeric telemetry') from error
    if not (isfinite(power) and 0<power<=1500 and -20<=temperature<=120 and
            0<=utilization<=100 and not reasons&~0x1ff):
        raise ValueError('driver reading is out of range or contains unknown clock event flags')
    return dict(power_w=power,temperature_c=temperature,utilization_percent=utilization,
                active_clock_reasons=reasons,thermal_throttled=bool(reasons&_THERMAL_OR_HW_SLOWDOWN))


def collect(device,seconds,interval,destination):
    if (_UUID.fullmatch(device) is None or not isfinite(seconds) or not isfinite(interval)
            or not 1<=seconds<=86400 or not .2<=interval<=30
            or interval>seconds or seconds/interval>100000):
        raise ValueError('invalid GPU identifier, measurement interval or duration')
    exe=shutil.which('nvidia-smi')
    if not exe:
        raise OSError('NVIDIA driver tool unavailable')
    if os.path.lexists(destination):
        raise ValueError('output already exists')
    limit_ns=int(seconds*1e9)
    interval_ns=int(interval*1e9)
    first=prev=None
    count=0
    total=0.0
    peak=-21
    throttled=False
    digest=sha256()
    with TemporaryDirectory(dir=destination.parent,prefix='.gpu-observations-') as temp:
        stage=Path(temp)/'trace'
        fd=os.open(stage,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
        with os.fdopen(fd,'wb') as handle:
            while True:
                if prev is not None:
                    sleep(max(0.,(prev+interval_ns-monotonic_ns())/1e9))
                result=subprocess.run([exe,'--id='+device,'--query-gpu='+_QUERY,
                    '--format=csv,noheader,nounits'],capture_output=True,text=True,encoding='ascii',
                    timeout=min(10,interval*2+2),check=False)
                if result.returncode:
                    raise OSError('NVIDIA driver query failed; no complete trace published')
                now=monotonic_ns()
                if prev is not None and not 0<now-prev<=interval_ns*2+2_000_000_000:
                    raise TimeoutError('driver telemetry sample exceeded allowed gap')
                if first is None:
                    first=now
                prev=now
                if count>=100002:
                    raise ValueError('telemetry sample count exceeds policy')
                row=decode_nvidia(result.stdout,device)
                count+=1
                total+=row['power_w']
                peak=max(peak,row['temperature_c'])
                throttled|=row['thermal_throttled']
                row.update(device=device,monotonic_ns=str(now))
                raw=(json.dumps(row,allow_nan=False,sort_keys=True)+'\n').encode('ascii')
                handle.write(raw)
                digest.update(raw)
                if now-first>=limit_ns:
                    break
            handle.flush()
            os.fsync(handle.fileno())
        os.link(stage,destination)
    return dict(schema='aerospatial.nvidia-device-observation/1',device=device,
                seconds=(now-first)/1e9,power_samples=count,average_power_w=total/count,
                peak_temperature_c=peak,thermal_throttled=throttled,
                trace_sha256=digest.hexdigest(),workload_placement_attested=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device',required=True,help='exact physical GPU UUID')
    parser.add_argument('--seconds',type=float,default=600)
    parser.add_argument('--interval',type=float,default=2)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(collect(args.device,args.seconds,args.interval,args.output),allow_nan=False,sort_keys=True))
        return 0
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        print(f'Telemetry unavailable: {exc}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
