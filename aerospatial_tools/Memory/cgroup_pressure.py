#!/usr/bin/env python3
"""Prove real grouped kernel memory enforcement on a disposable hosted Linux runner."""
import argparse
import json
import mmap
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time


MIB=1024**2
CAP=256*MIB
CHILD=144*MIB
ROOT=Path(__file__).resolve().parents[2]
MODULE='aerospatial_tools.cgroup_pressure'
_CGROUP=Path('/sys/fs/cgroup')
_SYSTEMD='/usr/bin/systemd-run'
_SYSTEMCTL='/usr/bin/systemctl'
_SUDO='/usr/bin/sudo'
_SLEEP='/usr/bin/sleep'


def _command(args,timeout=8,check=True):
    completed=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,timeout=timeout)
    if check and completed.returncode!=0:
        raise ValueError('transient runner operation failed: '+completed.stderr[-500:].strip())
    return completed


def _property(unit,key):
    return _command([_SYSTEMCTL,'show',unit,'--property='+key,'--value']).stdout.strip()


def _events(path):
    required={'max','oom','oom_kill'}
    with path.open('rb') as reader:
        raw=reader.read(4097)
    if len(raw)>4096:
        raise ValueError('unexpected oversized kernel event file')
    found={}
    for line in raw.splitlines():
        fields=line.split()
        if len(fields)!=2 or fields[0].decode('ascii',errors='replace') not in required:
            continue
        key=fields[0].decode('ascii')
        if key in found or re.fullmatch(rb'[0-9]{1,19}',fields[1]) is None:
            raise ValueError('invalid kernel event counter')
        found[key]=int(fields[1])
    if found.keys()!=required:
        raise ValueError('kernel did not supply required memory event counters')
    return found


def verdict(result,before,after,stdout,expected_group,anchor_alive):
    if result!='oom-kill' or anchor_alive is not True:
        raise ValueError('missing grouped kernel OOM with an independently surviving sibling witness')
    increments={key:after[key]-before[key] for key in ('max','oom','oom_kill')}
    if increments['max']<1 or increments['oom']<1 or increments['oom_kill']<2:
        raise ValueError('kernel counters do not prove that both charged worker processes were killed')
    try:
        payload=json.loads(stdout)
    except ValueError as exc:
        raise ValueError('missing below-limit witness from actual capped job') from exc
    if (type(payload) is not dict or set(payload)!={'event','group','cap','swap','oom_group','charged'}
            or payload['event']!='first-child-under-limit' or payload['group']!=expected_group
            or payload['cap']!=CAP or payload['swap']!=0 or payload['oom_group']!=1
            or type(payload['charged']) is not int or not CHILD<=payload['charged']<CAP):
        raise ValueError('below-limit kernel evidence contradicts job identity or policy')
    return dict(result='verified-kernel-oom',group=expected_group,cap_bytes=CAP,
                first_worker_charged_bytes=payload['charged'],second_allocation_bytes=CHILD,
                kernel_before=before,kernel_after=after,max_delta=increments['max'],
                oom_delta=increments['oom'],oom_kill_delta=increments['oom_kill'])


def _require_hosted():
    # The caller must be explicitly invoked by a trusted workflow on a
    # disposable runner, never by ordinary unit tests or default installation.
    if (not sys.platform.startswith('linux') or os.getuid()==0 or os.environ.get('GITHUB_ACTIONS')!='true'
            or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted' or os.environ.get('RUNNER_OS')!='Linux'
            or re.fullmatch(r'[1-9][0-9]{0,24}',os.environ.get('GITHUB_RUN_ID','')) is None
            or not os.environ.get('GITHUB_JOB')):
        raise ValueError('qualification runs only on explicitly authorized GitHub-hosted Linux CI')
    sys.path.insert(0,str(ROOT))
    from aerospatial_tools.cgroup_budget import _candidate_mounts, _bounded
    devices=dict(_candidate_mounts(_bounded('/proc/self/mountinfo',2*1024**2)))
    if str(_CGROUP) not in devices or _CGROUP.stat().st_dev!=devices[str(_CGROUP)]:
        raise ValueError('runner has no mount for the actual Linux unified memory controller')
    if Path('/proc/1/comm').read_text(encoding='ascii').strip()!='systemd':
        raise ValueError('runner has no systemd supervisor')
    _command([_SUDO,'-n','/usr/bin/true'])


def supervise():
    _require_hosted()
    namespace='aeromemory'+secrets.token_hex(8)
    unit=namespace+'-pressure.service'
    anchor=namespace+'-anchor.service'
    slice_name=namespace+'.slice'
    path='/'+slice_name
    group=path+'/'+unit
    user=str(os.getuid())
    common=[_SUDO,'-n',_SYSTEMD,'--quiet','--slice='+slice_name,'--uid='+user,
            '--property=MemoryAccounting=yes','--property=TimeoutStopSec=3s',
            '--property=NoNewPrivileges=yes','--property=TasksMax=8']
    try:
        _command([*common,'--unit='+anchor,'--property=RuntimeMaxSec=60s','--',_SLEEP,'55'])
        if _property(slice_name,'ControlGroup')!=path or _property(anchor,'ActiveState')!='active':
            raise ValueError('cannot verify private supervisor witness group')
        events=_CGROUP.joinpath(*Path(path).parts[1:],'memory.events')
        before=_events(events)
        command=[*common,'--unit='+unit,'--wait','--pipe','--working-directory='+str(ROOT),
                 '--property=RuntimeMaxSec=22s','--property=MemoryMax='+str(CAP),
                 '--property=MemorySwapMax=0','--property=OOMPolicy=kill',
                 '--',sys.executable,'-B','-m',MODULE,'--fixture-group',group]
        observed=_command(command,timeout=30,check=False)
        if observed.returncode==0:
            raise ValueError('over-limit worker exited successfully; no kernel enforcement demonstrated')
        return verdict(_property(unit,'Result'),before,_events(events),observed.stdout,group,
                       _property(anchor,'ActiveState')=='active')
    finally:
        # Only ever operate on our random, per-run temporary units.
        _command([_SUDO,'-n',_SYSTEMCTL,'stop',unit,anchor,slice_name],timeout=12,check=False)
        _command([_SUDO,'-n',_SYSTEMCTL,'reset-failed',unit,anchor,slice_name],check=False)


def _touch(mapping):
    for offset in range(0,len(mapping),mmap.PAGESIZE):
        mapping[offset]=1


def fixture(group,hold_child):
    sys.path.insert(0,str(ROOT))
    from aerospatial_tools.cgroup_budget import KernelMemoryDomain
    domain=KernelMemoryDomain(group,CAP)
    start=domain.check()
    if start.memory_limit_bytes!=CAP:
        raise ValueError('fixture is not inside the expected capped job')
    if hold_child:
        with mmap.mmap(-1,CHILD) as allocation:
            _touch(allocation)
            print('charged',flush=True)
            time.sleep(19)
        return
    with subprocess.Popen([sys.executable,'-B','-m',MODULE,'--fixture-group',group,'--hold-child'],
                          stdout=subprocess.PIPE,text=True) as other:
        try:
            if other.stdout.readline(128).strip()!='charged':
                raise ValueError('under-limit worker did not establish actual charges')
            witnessed=domain.check()
            if not CHILD<=witnessed.current_bytes<CAP:
                raise ValueError('under-limit allocation is not reflected in kernel accounting')
            print(json.dumps(dict(event='first-child-under-limit',group=group,cap=CAP,
                                  swap=witnessed.swap_limit_bytes,oom_group=witnessed.oom_group,
                                  charged=witnessed.current_bytes)),flush=True)
            with mmap.mmap(-1,CHILD) as pressure:
                _touch(pressure)
            raise ValueError('second worker survived pressure without grouped kernel OOM')
        finally:
            if other.poll() is None:
                other.terminate()
                other.wait(timeout=4)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--hosted-ci',action='store_true')
    mode.add_argument('--fixture-group',help=argparse.SUPPRESS)
    parser.add_argument('--hold-child',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    try:
        if args.hosted_ci:
            if args.hold_child:
                raise ValueError('invalid hosted supervisor options')
            print(json.dumps(supervise(),allow_nan=False))
        else:
            # A fixture invocation can allocate only after verifying that it
            # has the exact externally adopted cap and our unique unit path.
            if re.fullmatch(r'/aeromemory([0-9a-f]{16})\.slice/aeromemory\1-pressure\.service',
                            args.fixture_group) is None:
                raise ValueError('invalid dedicated fixture group')
            fixture(args.fixture_group,args.hold_child)
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
