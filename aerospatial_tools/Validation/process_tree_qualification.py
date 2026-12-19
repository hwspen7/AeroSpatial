"""Exercise one kernel cap with concurrent real decode, inference and map work."""

import argparse
import json
import mmap
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from aerospatial_tools.Memory.process_tree import linux_tree_snapshot, windows_tree

_CAP=1 << 30
_PRESSURE=_CAP//2
_ROLES=('decode','inference','map')
_MODULE='aerospatial_tools.Validation.process_tree_qualification'
_JOB=re.compile(r'/aeroquotas([0-9a-f]{16})\.slice/aeroquotas\1-pressure\.service\Z')


def _require(condition,message):
    if not condition:
        raise ValueError(message)


def _record(path, payload):
    temporary=path.with_suffix('.pending')
    with temporary.open('x',encoding='ascii') as stream:
        stream.write(json.dumps(payload,sort_keys=True,allow_nan=False))
    temporary.replace(path)


def _read(path):
    with path.open('rb') as stream:
        raw=stream.read(8193)
    _require(len(raw)<=8192,'oversized fixture evidence')
    evidence=json.loads(raw)
    _require(isinstance(evidence,dict),'invalid fixture evidence')
    return evidence


def _await(paths, children=(),timeout=15):
    deadline=monotonic()+timeout
    while not all(p.is_file() for p in paths):
        if any(child.poll() is not None for child in children):
            raise ValueError('workload exited before fixture synchronization')
        if monotonic()>=deadline:
            raise TimeoutError(f'fixture synchronization expired: {[p.name for p in paths if not p.exists()]}')
        sleep(.02)


def _work(role,workdir):
    if role=='decode':
        import cv2
        import numpy as np
        from aerospatial_tools.video_source import VideoFileSource
        cv2.setNumThreads(1)
        source=workdir/'clip.avi'
        writer=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*'MJPG'),10,(96,64))
        try:
            _require(writer.isOpened(),'real MJPEG encoder unavailable')
            for level in (32,65,128):
                writer.write(np.full((64,96,3),level,dtype=np.uint8))
        finally:
            writer.release()
        frames=list(VideoFileSource(source).frames())
        _require([f.index for f in frames]==list(range(3)),'real decoder did not return all frames')
        _require(frames[1].image.shape==(64,96,3),'real decoder returned wrong geometry')
        return {'frames':len(frames)}
    if role=='inference':
        from ToolkitTests.Integration.test_accelerator_scheduler import AcceleratorSchedulerTests
        fixture=AcceleratorSchedulerTests('test_real_cpu_forward_with_exact_model_and_conditional_fallback')
        try:
            fixture.setUp()
            fixture.test_real_cpu_forward_with_exact_model_and_conditional_fallback()
        finally:
            fixture.doCleanups()
        return {'real_cpu_onnx':True}
    if role=='map':
        from aerospatial_tools.metric_slam import MetricMap
        points={'a':(0,0,0),'b':(1,0,0),'c':(0,1,0),'d':(0,0,1)}
        output=workdir/'map.sqlite3'
        with MetricMap(output,'tree-qualification') as store:
            _require(store.observe(1,points).timestamp_ns==1,'real map publish failed')
        with MetricMap(output,'tree-qualification') as reopened:
            count=reopened.db.execute('SELECT count(*) FROM metric_poses').fetchone()[0]
        _require(count==1,'real map state missing on reopen')
        return {'reopened_poses':count}
    raise ValueError('unknown workload')


def _allocation():
    if sys.platform=='win32':
        import ctypes as c
        from ctypes import wintypes as w
        win=c.WinDLL('kernel32',use_last_error=True)
        allocate,free=win.VirtualAlloc,win.VirtualFree
        allocate.argtypes=[w.LPVOID,c.c_size_t,w.DWORD,w.DWORD]
        allocate.restype=w.LPVOID
        free.argtypes=[w.LPVOID,c.c_size_t,w.DWORD]
        free.restype=w.BOOL
        address=allocate(None,_PRESSURE,0x3000,4)  # MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE
        if not address:
            raise c.WinError(c.get_last_error())
        return lambda: free(address,0,0x8000)  # MEM_RELEASE
    allocation=mmap.mmap(-1,_PRESSURE)
    for index in range(0,_PRESSURE,mmap.PAGESIZE):
        allocation[index]=1
    return allocation.close


def _role(worker,shared,group,rehearsal=False):
    if not rehearsal and group:
        linux_tree_snapshot(group,_CAP)
    result=_work(worker,shared)
    _record(shared/(worker+'.ready'),dict(pid=os.getpid(),proof=result))
    if rehearsal or worker=='inference':
        _await([shared/'stop'])
        return
    _await([shared/(worker+'.allocate')])
    try:
        release=_allocation()
    except (OSError,MemoryError) as error:
        _require(sys.platform=='win32' and worker=='map'
                 and getattr(error,'winerror',None) in (8,14,1455), 'unexpected kernel allocation failure')
        _record(shared/'map.refused',dict(winerror=error.winerror,pid=os.getpid(),bytes=_PRESSURE))
        _await([shared/'map.retry'])
        release=_allocation()
        try:
            _record(shared/'map.retried',dict(pid=os.getpid(),bytes=_PRESSURE))
            _await([shared/'map.release'])
        finally:
            release()
        return
    try:
        _record(shared/(worker+'.charged'),dict(pid=os.getpid(),bytes=_PRESSURE))
        _await([shared/'stop'])
    finally:
        release()


def _worker_matches_launch(launcher, worker_pid, *, rehearsal):
    if type(worker_pid) is not int or worker_pid <= 0 or launcher.poll() is not None:
        return False
    if launcher.pid == worker_pid:
        return True
    if sys.platform != 'win32' or not rehearsal or sys.prefix == sys.base_prefix:
        return False
    # A Windows venv interpreter can have a redirector and one Python child.
    # Verify the still-live OS parent and its exact executable. A native job
    # qualification never accepts indirect membership or changes its count.
    import psutil
    try:
        worker = psutil.Process(worker_pid)
        return worker.ppid() == launcher.pid and os.path.samefile(worker.exe(), sys._base_executable)
    except (OSError, psutil.Error):
        return False


def _workers(shared,group,rehearsal=False):
    children=[]
    try:
        for role in _ROLES:
            command=[sys.executable,'-B','-m',_MODULE,'--role',role,'--directory',str(shared)]
            if group:
                command+=['--group',group]
            if rehearsal:
                command+=['--rehearsal']
            children.append(subprocess.Popen(command))
        files=[shared/(name+'.ready') for name in _ROLES]
        _await(files,children)
        workers={name:_read(path) for name,path in zip(_ROLES,files)}
        _require(len({row['pid'] for row in workers.values()})==len(_ROLES) and all(
                 _worker_matches_launch(child, workers[name]['pid'], rehearsal=rehearsal)
                 for name, child in zip(_ROLES, children)), 'worker PIDs do not match actual workload processes')
        _require({name:row['proof'] for name,row in workers.items()}==
                 {'decode':{'frames':3},'inference':{'real_cpu_onnx':True},'map':{'reopened_poses':1}},
                 'missing real product workload')
        _record(shared/'workers.json',workers)
        if rehearsal:
            (shared/'stop').touch()
        elif group:
            (shared/'decode.allocate').touch()
            _await([shared/'decode.charged'],children)
            sample=linux_tree_snapshot(group,_CAP)
            _require(_PRESSURE<sample['current_bytes']<=_CAP and sample['memory_limit_bytes']==_CAP,
                     'under-limit shared charge or cap is missing')
            _record(shared/'linux-below-cap.json',sample)
            (shared/'map.allocate').touch()
        for process in children:
            process.wait(timeout=25)
        _require(all(process.returncode==0 for process in children),'a qualified child failed')
        if group:
            raise ValueError('grouped Linux pressure survived')
    finally:
        for process in children:
            if process.poll() is None:
                process.kill()
        for process in children:
            process.wait(timeout=5)


def _commit_snapshot(job):
    result=job.snapshot()
    result['current_commit_bytes']=job.commit_bytes()
    return result


def _validate_windows_denial(held,denied,refusal,worker_pid,event_pid,has_success_marker):
    # The extended raw peak can include a rejected native commit attempt.
    # Keep it in the receipt but require live kernel accounting and a
    # job-specific native notification, never infer success from that peak.
    _require(held['memory_limit_bytes']==denied['memory_limit_bytes']==_CAP
             and held['active_processes']==denied['active_processes']==4
             and _PRESSURE<held['current_commit_bytes']<=held['peak_bytes']<=_CAP
             and held['current_commit_bytes']+_PRESSURE>_CAP
             and _PRESSURE<denied['current_commit_bytes']<=_CAP
             and refusal.get('bytes')==_PRESSURE and refusal.get('winerror') in (8,14,1455)
             and refusal.get('pid')==worker_pid==event_pid and not has_success_marker,
             'Windows job denial evidence inconsistent: '+json.dumps(
                 dict(before_attempt=held,after_attempt=denied,refusal=refusal,
                      worker_pid=worker_pid,kernel_event_pid=event_pid,
                      has_success_marker=has_success_marker),sort_keys=True))


def _windows_qualification(shared):
    command=[sys.executable,'-B','-m',_MODULE,'--workers','--directory',str(shared)]
    with windows_tree(_CAP) as job:
        job.watch_memory_denials()
        with job.start(command) as process:
            _await([shared/'workers.json'],timeout=25)
            workers=_read(shared/'workers.json')
            before=_commit_snapshot(job)
            # Root plus three independent live operations in exactly one job.
            _require(before['active_processes']==4 and before['total_processes']>=5,
                     'kernel membership misses a workload or the scheduled inference worker')
            (shared/'decode.allocate').touch()
            _await([shared/'decode.charged'])
            held=_commit_snapshot(job)
            _require(_PRESSURE<held['current_commit_bytes']<=held['peak_bytes']<=_CAP,
                     'kernel did not charge the first allocation: '+json.dumps(held,sort_keys=True))
            (shared/'map.allocate').touch()
            _await([shared/'map.refused'])
            refusal=_read(shared/'map.refused')
            denied=_commit_snapshot(job)
            worker_pid=workers['map']['pid']
            try:
                event_pid=job.memory_denial_pid(worker_pid)
            except TimeoutError as error:
                raise ValueError('missing job-wide memory event: '+json.dumps(
                    dict(under_cap=held,at_denial=denied,refusal=refusal),sort_keys=True)) from error
            _validate_windows_denial(held,denied,refusal,worker_pid,event_pid,
                                     (shared/'map.charged').exists())
            (shared/'stop').touch()
            deadline=monotonic()+8
            while job.snapshot()['active_processes']>2:
                if monotonic()>=deadline:
                    raise TimeoutError('holding Windows workers did not release their charge')
                sleep(.02)
            released=_commit_snapshot(job)
            _require(released['current_commit_bytes']+_PRESSURE<=_CAP,
                     'Windows job did not release enough commit for the exact retry')
            (shared/'map.retry').touch()
            _await([shared/'map.retried'])
            retry=_read(shared/'map.retried')
            retried=_commit_snapshot(job)
            _require(retry==dict(pid=worker_pid,bytes=_PRESSURE)
                     and _PRESSURE<retried['current_commit_bytes']<=_CAP,
                     'retry failed to commit the exact request within the same hard limit')
            (shared/'map.release').touch()
            while job.snapshot()['active_processes']:
                if monotonic()>=deadline:
                    raise TimeoutError('Windows job did not finish')
                sleep(.02)
            _require(process.exit_code()==0,'native Windows workload host failed')
            return dict(passed=True,workers=workers,before=before,under_cap=held,
                        denial=refusal,at_denial=denied,kernel_event_pid=event_pid,
                        after_release=released,retry=retry,at_retry=retried)


def _linux_qualification(shared):
    from aerospatial_tools.cgroup_pressure import (
        _CGROUP,_SYSTEMD,_SYSTEMCTL,_SUDO,_SLEEP,_command,_events,_property,_require_hosted,
    )
    _require_hosted()
    unique='aeroquotas'+secrets.token_hex(8)
    unit=unique+'-pressure.service'
    witness=unique+'-witness.service'
    scope=unique+'.slice'
    group='/'+scope+'/'+unit
    scope_path=_CGROUP/scope
    event_path=scope_path/'memory.events'
    common=[_SUDO,'-n',_SYSTEMD,'--quiet','--slice='+scope,'--uid='+str(os.getuid()),
            '--property=MemoryAccounting=yes','--property=TimeoutStopSec=5s',
            '--property=NoNewPrivileges=yes','--property=TasksMax=64']
    try:
        _command([*common,'--unit='+witness,'--property=RuntimeMaxSec=60s','--',_SLEEP,'55'])
        _require(_property(witness,'ActiveState')=='active','independent witness is not running')
        before=_events(event_path)
        command=[*common,'--unit='+unit,'--wait','--pipe','--working-directory='+os.getcwd(),
                 '--setenv=OPENBLAS_NUM_THREADS=1','--setenv=OMP_NUM_THREADS=1',
                 '--property=RuntimeMaxSec=45s','--property=MemoryMax='+str(_CAP),
                 '--property=MemorySwapMax=0','--property=OOMPolicy=kill',
                 '--',sys.executable,'-B','-m',_MODULE,'--workers','--directory',str(shared),'--group',group]
        outcome=_command(command,timeout=52,check=False)
        after=_events(event_path)
        increments={key:after[key]-value for key,value in before.items()}
        _require(outcome.returncode!=0 and _property(unit,'Result')=='oom-kill'
                 and _property(witness,'ActiveState')=='active'
                 and increments['max']>0 and increments['oom']>0 and increments['oom_kill']>=4,
                 'isolated grouped OOM not established: '+outcome.stderr[-500:])
        peak=int((scope_path/'memory.peak').read_text(encoding='ascii').strip())
        _require(not (shared/'map.charged').exists() and peak>=_PRESSURE,
                 'over-limit mapping worker reached publication or peak charge was missing')
        return dict(passed=True,workers=_read(shared/'workers.json'),group=group,
                    cap_bytes=_CAP,under_cap=_read(shared/'linux-below-cap.json'),
                    parent_slice_peak_bytes=peak,events=increments,
                    result='verified-grouped-kernel-oom')
    finally:
        _command([_SUDO,'-n',_SYSTEMCTL,'stop',unit,witness,scope],timeout=12,check=False)
        _command([_SUDO,'-n',_SYSTEMCTL,'reset-failed',unit,witness,scope],check=False)


def qualify(shared):
    if sys.platform=='win32':
        return _windows_qualification(shared)
    if sys.platform.startswith('linux'):
        return _linux_qualification(shared)
    # Explicit platform policy: no sampled memory or per-process RLIMIT
    # is allowed to impersonate a macOS hard tree authority.
    command=[sys.executable,'-B','-m','aerospatial_tools.Memory.process_tree',
             '--max-bytes',str(_CAP),sys.executable,'-c','raise Exception("unadmitted preview")']
    checked=subprocess.run(command,capture_output=True,text=True,timeout=5)
    _require(checked.returncode==2 and 'no supported authoritative controller' in checked.stderr
             and not checked.stdout,'strict admission did not clearly reject unavailable authority')
    return dict(passed=True,platform=sys.platform,
                allocation_authority=False,result='strictly-rejected-before-launch')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--workers',action='store_true')
    mode.add_argument('--role',choices=_ROLES)
    parser.add_argument('--directory',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--rehearsal',action='store_true')
    args=parser.parse_args(argv)
    try:
        if args.workers or args.role:
            _require(args.directory is not None and args.directory.is_dir(),'isolated fixture directory required')
            if not args.rehearsal:
                # A caller cannot directly launch the pressure roles in an
                # uncontained terminal. Windows requires a real Job Object
                # memory flag and limit visible in the current process chain.
                if sys.platform=='win32':
                    from aerospatial_tools.Memory.windows_tree import assert_current_job
                    assert_current_job(_CAP)
                else:
                    _require(args.group is not None and _JOB.fullmatch(args.group),'isolated capped service required')
                    linux_tree_snapshot(args.group,_CAP)
            if args.role:
                _role(args.role,args.directory,args.group,args.rehearsal)
            else:
                _workers(args.directory,args.group,args.rehearsal)
        else:
            _require(not (args.group or args.directory or args.rehearsal),'fixture overrides cannot change gate policy')
            with TemporaryDirectory(prefix='as-process-quota-') as tmp:
                print(json.dumps(qualify(Path(tmp)),allow_nan=False,sort_keys=True))
        return 0
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        print(f'process-tree acceptance failed: {error}',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
