"""Read real passive device exports without substituting host receive clocks."""

from __future__ import annotations

import argparse
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from time import monotonic,sleep,time_ns
from uuid import uuid4

from .device_workspace import windows_evidence_handle

ROLE_MAP={
    'video-reconnect':('review','trace'),
    'field-track':('candidate','reference','registration'),
    'accelerator':('profile','cpu','accelerated','trace'),
    'airpods':('observations','trace'),
    'passive-camera':('observations','trace'),
    'iphone-endurance':('observations','trace'),
}


def _relative(folder,value,missing_ok=False):
    rel=Path(value)
    if not rel.parts or '..' in rel.parts or rel.is_absolute() or rel.anchor:
        raise ValueError('export paths must be relative to the new configuration directory')
    target=folder
    for component in rel.parts:
        target=target/component
        if target.is_symlink():
            raise ValueError('linked exports are refused')
    if not target.resolve(strict=not missing_ok).is_relative_to(folder):
        raise ValueError('export path left the private collection directory')
    return target


def _observed(path,limit):
    if os.name == "nt":
        with windows_evidence_handle(path, limit, include_identity=True) as (_, fingerprint):
            return fingerprint
    info=path.stat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:
        raise ValueError(f'empty, nonregular or oversized export: {path.name}')
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)


def _hash(path,identity,limit):
    if os.name == "nt":
        with windows_evidence_handle(path, limit, include_identity=True) as (source, fingerprint):
            if fingerprint != identity:
                raise ValueError(f'export changed before reading: {path.name}')
            return _hash_exact(source, path, fingerprint[2])
    flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
    with os.fdopen(os.open(path,flags),'rb') as source:
        start=os.fstat(source.fileno())
        if (start.st_dev,start.st_ino,start.st_size,start.st_mtime_ns)!=identity or not stat.S_ISREG(start.st_mode):
            raise ValueError(f'export changed before reading: {path.name}')
        result = _hash_exact(source, path, start.st_size)
        if _observed(path,limit) != identity:
            raise ValueError(f'export changed during reading: {path.name}')
        return result


def _hash_exact(source, path, size):
    digest = sha256()
    remaining = size
    while remaining:
        block = source.read(min(2**20, remaining))
        if not block:
            raise ValueError(f'export truncated during reading: {path.name}')
        digest.update(block)
        remaining -= len(block)
    if source.read(1):
        raise ValueError(f'export changed during reading: {path.name}')
    return digest.hexdigest()


def _wait(paths,limits,seconds,started):
    if not seconds:
        return {role:_observed(path,limits[role]) for role,path in paths.items()}
    end=monotonic()+seconds
    last=None
    while monotonic()<end:
        current={}
        for role,path in paths.items():
            try:
                seen=_observed(path,limits[role])
            except (FileNotFoundError,ValueError):
                continue
            except OSError as error:
                # A Windows producer may still own a writable handle; wait
                # for it to close rather than weakening read-share guarantees.
                if getattr(error, 'winerror', None) in (32, 33):
                    continue
                raise
            if seen[3]>=started:
                current[role]=seen
        if len(current)==len(paths) and current==last:
            return current
        last=current
        sleep(min(.25,max(0,end-monotonic())))
    missing=', '.join(sorted(set(paths)-(set(last) if last else set()))) or 'exports still changing'
    raise ValueError(f'fresh, settled device exports unavailable: {missing}')


def _write(path,doc):
    flags=os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,'O_NOFOLLOW',0)
    with os.fdopen(os.open(path,flags,0o600),'w',encoding='utf-8') as result:
        json.dump(doc,result,indent=2,sort_keys=True)
        result.write('\n')


def _iphone(args,trace):
    if (args.profile!='iphone-endurance' or args.source!='device-export' or args.wait_seconds
            or not re.fullmatch(r'[A-Za-z0-9-]{6,96}',args.iphone_resource or '')
            or not re.fullmatch(r'[A-Za-z0-9.-]{3,160}',args.bundle_id or '')
            or not re.fullmatch(r'resources-[0-9A-Fa-f-]{36}\.jsonl',args.resource_file or '')):
        raise ValueError('iPhone export requires the device identifier, exact bundle ID and known resource filename')
    if sys.platform!='darwin' or not shutil.which('xcrun'):
        raise ValueError('missing macOS Xcode xcrun/devicectl for the read-only device export')
    if trace.exists():
        raise ValueError('refusing to overwrite an earlier device trace')
    find=subprocess.run(['xcrun','--find','devicectl'],check=False,capture_output=True,timeout=15)
    if find.returncode:
        raise ValueError('Xcode devicectl not selected; check xcode-select')
    command=['xcrun','devicectl','device','copy','from','--device',args.iphone_resource,
             '--domain-type','appDataContainer','--domain-identifier',args.bundle_id,
             '--source',f'Library/Application Support/AeroSpatialEndurance/{args.resource_file}',
             '--destination',str(trace)]
    process=subprocess.run(command,check=False,capture_output=True,timeout=90)
    if process.returncode or not trace.is_file():
        raise ValueError(f'authorized iPhone resource copy failed (exit {process.returncode}); '
                         'check pairing, development signing and the displayed resource filename')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',choices=sorted(ROLE_MAP))
    p.add_argument('--commit',required=True)
    p.add_argument('--source',choices=['device-export','instrument-export','fixture'],required=True)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--input',action='append',default=[],metavar='ROLE=PATH')
    p.add_argument('--wait-seconds',type=int,default=0)
    p.add_argument('--iphone-resource',metavar='DEVICE_ID')
    p.add_argument('--bundle-id')
    p.add_argument('--resource-file')
    p.add_argument('--attestation',help='config-relative name for the independently signed review')
    args=p.parse_args(argv)
    try:
        if not re.fullmatch(r'[0-9a-f]{40}',args.commit) or not 0<=args.wait_seconds<=7200:
            raise ValueError('require exact candidate commit and collection wait in 0–7200 seconds')
        admitted_source='instrument-export' if args.profile in ('field-track','accelerator') else 'device-export'
        if args.source not in ('fixture',admitted_source):
            raise ValueError(f'{args.profile} requires {admitted_source} or fixture input')
        folder=args.output.parent.resolve(strict=True)
        dest=folder/args.output.name
        sidecar=dest.with_name(dest.stem+'-receipt.json')
        if any(p.exists() or p.is_symlink() for p in (dest,sidecar)):
            raise ValueError('configuration and receipt must be new files')
        paths, names={},{}
        for entry in args.input:
            role,sep,name=entry.partition('=')
            optional={'pressure','npu_authority'} if args.profile=='accelerator' else set()
            if not sep or not name or role in paths or role not in (*ROLE_MAP[args.profile],*optional):
                raise ValueError('input requires a unique declared role and a local relative path')
            names[role]=name
            paths[role]=_relative(folder,name,True)
        if not set(ROLE_MAP[args.profile]).issubset(paths) or dest in paths.values() or sidecar in paths.values():
            raise ValueError(f'required distinct input roles: {", ".join(ROLE_MAP[args.profile])}')
        if len(set(paths.values()))!=len(paths):
            raise ValueError('each evidence role needs a distinct input file')
        limits={role:((8<<30 if args.profile=='accelerator' else 256<<20) if role=='trace' else 64<<20)
                for role in paths}
        started=time_ns()
        if any((args.iphone_resource,args.bundle_id,args.resource_file)):
            _iphone(args,paths.get('trace'))
        identity=_wait(paths,limits,args.wait_seconds,started)
        observed={role:dict(path=names[role],sha256=_hash(path,identity[role],limits[role]))
                  for role,path in paths.items()}
        capture_id=uuid4().hex
        config=dict(schema='aerospatial.device-kit-input/1',profile=args.profile,source=args.source,
                    commit=args.commit,capture_id=capture_id,inputs=observed)
        if args.attestation:
            attestation=_relative(folder,args.attestation,True)
            if attestation in (dest,sidecar,*paths.values()):
                raise ValueError('independent review must not overwrite a capture file')
            config['attestation']=args.attestation
        receipt=dict(schema='aerospatial.device-capture-receipt/1',capture_id=capture_id,
                     recorded_at_utc=datetime.now(timezone.utc).isoformat(),host_timestamp_only=True,
                     started_host_utc_ns=str(started),export_roles=sorted(observed))
        _write(sidecar,receipt)
        _write(dest,config)
        print(str(dest))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print(f'Passive capture refused: {exc}',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
