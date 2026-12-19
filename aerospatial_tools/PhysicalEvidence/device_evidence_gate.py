"""Run an existing physical-evidence checker and emit exactly one acceptance bit.

The bit reports the checker decision on supplied evidence, not its authenticity.
The detailed report is sent to stderr. No hardware is commanded or configured.
"""
import argparse
import json
import math
import os
from pathlib import Path
import stat
import subprocess
import sys


class GateParser(argparse.ArgumentParser):
    def print_help(self, file=None):
        super().print_help(file=file or sys.stderr)


def _identity(path, observed=None):
    if observed is None:
        observed=path.lstat()
    if not stat.S_ISREG(observed.st_mode) or observed.st_size == 0:
        raise ValueError(f'{path}: expected a nonempty regular file')
    return (observed.st_dev, observed.st_ino, observed.st_size,
            observed.st_mtime_ns, observed.st_ctime_ns)


def _unique_fields(pairs):
    value={}
    for key,item in pairs:
        if key in value:
            raise ValueError('duplicate JSON field')
        value[key]=item
    return value


def _reject_constant(_):
    raise ValueError('nonfinite JSON constant')


def _check_provenance(path, expected):
    bound=64*1024**2
    try:
        if expected[2]>bound:
            raise ValueError('evidence JSON exceeds 64 MiB')
        flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)
        fd=os.open(path,flags)
        with os.fdopen(fd,'rb') as file:
            if _identity(path,os.fstat(file.fileno()))!=expected:
                raise ValueError('evidence changed before reading')
            raw=file.read(bound+1)
        if len(raw)>bound:
            raise ValueError('evidence JSON exceeds 64 MiB')
        doc=json.loads(raw,object_pairs_hook=_unique_fields,parse_constant=_reject_constant)
        if not isinstance(doc,dict):
            raise ValueError('expected a JSON object')
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'{path}: malformed evidence: {exc}') from exc
    if (any(key in doc and doc[key] is not False
            for key in ('synthetic','simulated','fixture','test_fixture')) or
            ('physical_device' in doc and doc['physical_device'] is not True) or
            doc.get('recording_kind') in ('fixture','simulated','synthetic')):
        raise ValueError(f'{path}: declares fixture or simulated evidence')


def _run():
    parser=GateParser(description=__doc__)
    parser.add_argument('--timeout-seconds',type=float,default=120)
    commands=parser.add_subparsers(dest='kind',required=True)
    for name,fields in (
        ('video-reconnect',('evidence','log')),
        ('field-track',('candidate','reference','registration')),
        ('accelerator',('profile','cpu','accelerated','trace')),
        ('airpods',('observations','raw_log')),
        ('passive-camera',('observations','raw_log')),
        ('iphone-endurance',('observations','raw_log')),
    ):
        child=commands.add_parser(name)
        for field in fields:
            child.add_argument(field,type=Path)
        child.set_defaults(fields=fields)
    args=parser.parse_args()
    if not math.isfinite(args.timeout_seconds) or not 0<args.timeout_seconds<=3600:
        raise ValueError('timeout must be positive and at most 3600 seconds')
    paths=[getattr(args,field) for field in args.fields]
    initial=[_identity(path) for path in paths]
    for field,path,identity in zip(args.fields,paths,initial):
        if field not in ('log','trace','raw_log'):
            _check_provenance(path,identity)
    if args.kind=='video-reconnect':
        script='reconnect_evidence'
        command=[paths[0],'--require-reconnect','--log',paths[1]]
    elif args.kind=='field-track':
        script,command='field_track_evidence',paths
    elif args.kind=='accelerator':
        script,command='accelerator_evidence',paths
    else:
        script,command='passive_device_evidence',[args.kind,*paths]
    root=Path(__file__).resolve().parents[2]
    env=os.environ.copy()
    env['PYTHONPATH']=os.pathsep.join(filter(None,(str(root),env.get('PYTHONPATH'))))
    result=subprocess.run([sys.executable,'-m',f'aerospatial_tools.PhysicalEvidence.{script}',*command],
                          env=env,timeout=args.timeout_seconds,
                          stdin=subprocess.DEVNULL, stdout=sys.stderr, stderr=sys.stderr)
    if result.returncode==0 and [_identity(path) for path in paths]!=initial:
        raise ValueError('evidence changed during verification')
    return result.returncode==0


def main():
    try:
        passed=_run()
    except SystemExit:
        passed=False
    except FileNotFoundError as exc:
        print(f'Acceptance gate failed: evidence or checker path not found: {exc.filename}',file=sys.stderr)
        passed=False
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        print(f'Acceptance gate failed: {exc}',file=sys.stderr)
        passed=False
    print(int(passed))
    return 0 if passed else 1


if __name__=='__main__':
    raise SystemExit(main())
