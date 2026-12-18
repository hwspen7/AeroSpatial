"""Collect Apple Foundation thermal observations and package actual Instruments exports."""
import argparse
from hashlib import sha256
from aerospatial_tools.PhysicalEvidence import stream_sha256
import io
import json
from math import isfinite
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

_THERMAL_STATES=('nominal','fair','serious','critical')
_MAX_SMALL=32*1024**2
_MAX_INSTRUMENT=8*1024**3
_MAX_ENTRIES=10000
_XCRUN='/usr/bin/xcrun'


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate thermal field')
        result[key]=value
    return result


def thermal_summary(data,*,min_duration,max_gap):
    lines=data.splitlines()
    if not data.endswith(b'\n') or not (1 if min_duration==0 else 2)<=len(lines)<=100002:
        raise ValueError('thermal recording is incomplete')
    previous=first=None
    peak=0
    for raw in lines:
        if len(raw)>140:
            raise ValueError('oversized thermal sample')
        row=json.loads(raw,object_pairs_hook=_unique)
        if (not isinstance(row,dict) or set(row)!=set(('monotonic_ns','state'))
                or type(row['monotonic_ns']) is not str
                or re.fullmatch(r'[1-9][0-9]{0,19}',row['monotonic_ns']) is None
                or int(row['monotonic_ns'])>=2**64 or row['state'] not in _THERMAL_STATES):
            raise ValueError('malformed Foundation thermal sample')
        now=int(row['monotonic_ns'])
        if previous is not None and not 0<now-previous<=round(max_gap*1e9):
            raise ValueError('thermal recording clock reversed, repeated or interrupted')
        if first is None:
            first=now
        previous=now
        peak=max(peak,_THERMAL_STATES.index(row['state']))
    seconds=(previous-first)/1e9
    if seconds<min_duration:
        raise ValueError('thermal recording below required duration')
    return dict(seconds=seconds,samples=len(lines),peak_thermal_state=_THERMAL_STATES[peak])


def instrument_schemas(contents):
    if (len(contents)>_MAX_SMALL or b'<!DOCTYPE' in contents.upper() or
            b'<!ENTITY' in contents.upper() or b'\0' in contents):
        raise ValueError('unsupported Instruments export')
    try:
        document=ET.fromstring(contents)
    except ET.ParseError as error:
        raise ValueError('invalid Instruments TOC XML') from error
    if document.tag!='trace-toc':
        raise ValueError('invalid Instruments TOC root')
    tables=document.findall('./run/data/table')
    if not tables or len(tables)>_MAX_ENTRIES:
        raise ValueError('Instruments TOC has no bounded recorded tables')
    values=set()
    for table in tables:
        schema=table.get('schema')
        if type(schema) is not str or re.fullmatch(r'[a-zA-Z0-9._-]{1,128}',schema) is None:
            raise ValueError('invalid Instruments table schema')
        values.add(schema)
    return tuple(sorted(values))


def _require_apple():
    if not (platform.system()=='Darwin' and platform.machine()=='arm64'):
        raise OSError('collection requires physical Apple Silicon macOS; non-Apple hosts cannot provide evidence')
    if not os.access(_XCRUN,os.X_OK):
        raise OSError('Apple Xcode command-line tools unavailable')


def _open_private(path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
    return os.fdopen(fd,'wb')


def _read_file(path,limit):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=limit:
        raise ValueError('expected a bounded regular input file')
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)
    fd=os.open(path,flags)
    with os.fdopen(fd,'rb') as handle:
        opened=os.fstat(handle.fileno())
        if (opened.st_dev,opened.st_ino)!=(st.st_dev,st.st_ino) or not stat.S_ISREG(opened.st_mode):
            raise ValueError('input changed before reading')
        data=handle.read(limit+1)
        if len(data)!=opened.st_size or _identity(os.fstat(handle.fileno()))!=_identity(st):
            raise ValueError('input size or contents changed during read')
    return data


def _identity(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns,info.st_mode)


def _trace_members(trace):
    root=trace.lstat()
    if trace.suffix.lower()!='.trace' or not stat.S_ISDIR(root.st_mode):
        raise ValueError('provide a proper Instruments trace directory')
    size=0
    result=[(trace,_identity(root))]
    stack=[trace]
    while stack:
        current=stack.pop()
        for item in sorted(current.iterdir()):
            info=item.lstat()
            result.append((item,_identity(info)))
            if len(result)>_MAX_ENTRIES:
                raise ValueError('Instruments trace exceeds entry budget')
            if stat.S_ISREG(info.st_mode):
                size+=info.st_size
                if info.st_nlink!=1 or size>_MAX_INSTRUMENT:
                    raise ValueError('Instruments trace file alias or size outside budget')
            elif stat.S_ISDIR(info.st_mode):
                stack.append(item)
            else:
                raise ValueError('Instruments trace contains link or non-regular input')
    if size==0:
        raise ValueError('Instruments trace contains no recorded data')
    return result


def _sha(path):
    with path.open('rb') as stream:
        return stream_sha256(stream)


def _ensure_new(path):
    if os.path.lexists(path):
        raise ValueError('output already exists')


def capture_thermal(seconds,interval,output):
    _require_apple()
    if (not isfinite(seconds) or not isfinite(interval) or not 1<=seconds<=86400
            or not .2<=interval<=30 or interval>seconds or seconds/interval>100000):
        raise ValueError('invalid interval or required duration')
    _ensure_new(output)
    sampler=Path(__file__).resolve().with_name('apple-thermal-sampler.swift')
    with TemporaryDirectory(dir=output.parent,prefix='.apple-thermal-') as work:
        stage=Path(work)/'observations'
        with _open_private(stage) as handle:
            subprocess.run([_XCRUN,'swift',str(sampler),str(seconds),str(interval)],
                           stdin=subprocess.DEVNULL,stdout=handle,check=True,timeout=seconds+120)
            handle.flush()
            os.fsync(handle.fileno())
        raw=_read_file(stage,_MAX_SMALL)
        # Keep an actual early thermal warning for diagnosis,
        # while marking the requested duration as not satisfied.
        summary=thermal_summary(raw,min_duration=0,max_gap=interval*2+1)
        if summary['seconds']<seconds and summary['peak_thermal_state'] not in ('serious','critical'):
            raise ValueError('thermal recording did not cover required duration')
        os.link(stage,output)
    return dict(summary,requested_seconds=seconds,trace_sha256=_sha(output),
                source='Apple Foundation ProcessInfo.thermalState',placement_attested=False,
                complete=summary['seconds']>=seconds)


def bundle_recording(trace,thermal,power,cpu,accelerated,output):
    _require_apple()
    _ensure_new(output)
    members=_trace_members(trace)
    if output.parent.resolve().is_relative_to(trace.resolve()):
        raise ValueError('store the package outside the input Instruments trace')
    supporting=[('thermal.jsonl',thermal),('power-recording.raw',power),('cpu.json',cpu),('accelerated.json',accelerated)]
    with TemporaryDirectory(dir=output.parent,prefix='.apple-accelerator-') as work:
        toc=Path(work)/'instrument-toc.xml'
        subprocess.run([_XCRUN,'xctrace','export','--input',str(trace.resolve()),'--toc','--output',str(toc)],
                       stdin=subprocess.DEVNULL,stdout=sys.stderr,check=True,timeout=120)
        schemas=instrument_schemas(_read_file(toc,_MAX_SMALL))
        supporting.append(('instrument-toc.xml',toc))
        observed={}
        asset_digests={}
        temporary=Path(work)/'evidence.tar.gz'
        with _open_private(temporary) as stream:
            with tarfile.open(fileobj=stream,mode='w:gz') as archive:
                for path,identity in members:
                    if _identity(path.lstat())!=identity:
                        raise ValueError('Instruments trace changed before packaging')
                    item=archive.gettarinfo(str(path),arcname=str(Path('instrument.trace')/path.relative_to(trace)))
                    if not item.isdir() and not item.isfile():
                        raise ValueError('unsupported Instruments trace member')
                    if item.isfile():
                        flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
                        fd=os.open(path,flags)
                        with os.fdopen(fd,'rb') as source:
                            if _identity(os.fstat(fd))!=identity:
                                raise ValueError('Instruments trace input changed')
                            archive.addfile(item,source)
                            if _identity(os.fstat(fd))!=identity:
                                raise ValueError('Instruments trace changed during archive')
                    else:
                        archive.addfile(item)
                for name,path in supporting:
                    data=_read_file(path,_MAX_SMALL)
                    if name=='thermal.jsonl':
                        observed=thermal_summary(data,min_duration=1,max_gap=65)
                    asset_digests[name]=sha256(data).hexdigest()
                    item=tarfile.TarInfo(name)
                    item.size=len(data)
                    item.mode=0o600
                    archive.addfile(item,io.BytesIO(data))
            stream.flush()
            os.fsync(stream.fileno())
        if members!=_trace_members(trace):
            raise ValueError('Instruments trace changed before publication')
        os.link(temporary,output)
    return dict(schema='aerospatial.apple-accelerator-observation/1',trace_sha256=_sha(output),
                exported_schemas=schemas,thermal=observed,asset_sha256=asset_digests,
                cpu_report_sha256=asset_digests['cpu.json'],
                accelerated_report_sha256=asset_digests['accelerated.json'],
                placement_attested=False,power_attested=False,qualification=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='mode',required=True)
    thermal=commands.add_parser('thermal')
    thermal.add_argument('--seconds',type=float,default=600)
    thermal.add_argument('--interval',type=float,default=2)
    package=commands.add_parser('bundle')
    for key in ('trace','thermal','power','cpu','accelerated'):
        package.add_argument('--'+key,type=Path,required=True)
    for command in (thermal,package):
        command.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.mode=='thermal':
            result=capture_thermal(args.seconds,args.interval,args.output)
        else:
            result=bundle_recording(args.trace,args.thermal,args.power,args.cpu,args.accelerated,args.output)
        print(json.dumps(result,allow_nan=False,sort_keys=True))
        return 2 if result.get('complete') is False else 0
    except (OSError,ValueError,RecursionError,subprocess.SubprocessError) as exc:
        print(f'Apple accelerator capture unavailable: {exc}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
