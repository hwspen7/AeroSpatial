"""Supervise a fresh process for trusted numerical inference, not a sandbox."""

import os
from pathlib import Path
import queue
import signal
import struct
import subprocess
import sys
from threading import Thread
from time import monotonic_ns, perf_counter_ns, sleep

_LIMIT=65536
WORKER_CLEANUP_GRACE_SECONDS=.2
WORKER_WAIT_POLL_NS=50_000_000
_JOB_ACCOUNTING_POLL_NS=5_000_000
_TARGETS={
    'onnx':'aerospatial_tools.Perception.inference_worker',
    'test':'ToolkitTests.Runtime.test_contained_inference_worker',
}
_ROOT=Path(__file__).resolve().parents[2]
_BOOT=r"""
import os, struct, sys
inp=sys.stdin.buffer
protocol=os.fdopen(os.dup(1),'wb')
with open(os.devnull,'wb') as discard:
    os.dup2(discard.fileno(),1)
protocol.write(b'R')
protocol.flush()
head=inp.read(4)
if len(head)!=4: raise SystemExit(7)
size=struct.unpack('!I',head)[0]
if size>65536: raise SystemExit(7)
request=inp.read(size)
if len(request)!=size or inp.read(1): raise SystemExit(7)
sys.path.insert(0,sys.argv[1])
target=__import__(sys.argv[2],fromlist=['handle_request'])
result=target.handle_request(request)
if type(result) is not bytes or len(result)>65536: raise SystemExit(8)
protocol.write(struct.pack('!I',len(result)))
protocol.write(result)
protocol.close()
"""


class WorkerProtocolError(RuntimeError):
    pass


class WorkerCleanupPending(TimeoutError):
    """Do not release the operation's resources until worker.cleanup() succeeds."""

    def __init__(self,worker):
        super().__init__('termination requested; inference process cleanup is pending')
        self.worker=worker


def _time_left(deadline):
    ns=deadline-monotonic_ns()
    if ns<=0:
        raise TimeoutError('inference worker deadline expired')
    return ns/1e9


def _thread(fn):
    results=queue.SimpleQueue()
    def run():
        try:
            results.put((True,fn()))
        except Exception as exc:
            results.put((False,exc))
    Thread(target=run,daemon=True).start()
    return results


def _get(results,deadline,*,stopped_probe=None):
    while True:
        remaining = _time_left(deadline)
        interval = WORKER_WAIT_POLL_NS / 1e9
        try:
            ok,value=results.get(timeout=remaining if stopped_probe is None
                                 else min(remaining, interval))
        except queue.Empty as exc:
            if stopped_probe is None or monotonic_ns() >= deadline:
                raise TimeoutError('inference worker deadline expired') from exc
            if stopped_probe():
                raise TimeoutError('inference worker is externally stopped') from exc
            continue
        if not ok:
            raise WorkerProtocolError('inference worker transport failed') from value
        return value


class ContainedWorker:
    """Execute one fixed worker request and keep its process handle until reaped."""

    def __init__(self,target,directory):
        if type(target) is not str or target not in _TARGETS or os.name not in ('posix','nt'):
            raise ValueError('unsupported inference worker target or platform')
        self._used=False
        self._ack=False
        self._reaped=False
        self._reap_result=None
        self._kill_sent=False
        self._job=None
        self._process=subprocess.Popen(
            [sys.executable,'-I','-B','-c',_BOOT,str(_ROOT),_TARGETS[target]],
            cwd=directory,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            close_fds=True,bufsize=0,start_new_session=(os.name=='posix'))
        if os.name=='nt':
            try:
                self._job=_job_for(self._process.pid)
            except BaseException:
                # Bootstrap has not received its request and cannot start
                # target work before successful process containment.
                if not self.cleanup():
                    raise WorkerCleanupPending(self)
                raise
        self._ready=_thread(lambda: self._process.stdout.read(1))

    @property
    def pid(self):
        return self._process.pid

    @property
    def reaped(self):
        return self._reaped

    def _stop_probe(self):
        # Only observe the unreaped child already owned by this worker. A
        # status query cannot reap it or transfer its resource reservation.
        if os.name != 'posix' or self._reaped or self._reap_result is not None:
            return None
        try:
            import psutil
        except ImportError:
            return None
        try:
            child = psutil.Process(self.pid)
        except (psutil.Error, OSError):
            return None

        def stopped():
            try:
                return not self._reaped and child.status() == psutil.STATUS_STOPPED
            except (psutil.Error, OSError):
                return False
        return stopped

    def ready(self,deadline):
        if not self._ack:
            if _get(self._ready,deadline,stopped_probe=self._stop_probe())!=b'R':
                raise WorkerProtocolError('inference worker did not enter its barrier')
            self._ack=True

    def request(self,data,deadline):
        if type(data) is not bytes or len(data)>_LIMIT or self._used:
            raise ValueError('invalid or repeated inference worker request')
        try:
            return self._exchange(data,deadline)
        except TimeoutError:
            # Stop native work immediately on the transport cutoff, without
            # waiting for deferred context cleanup on the admission lane.
            self._begin_teardown()
            raise

    def _exchange(self,data,deadline):
        self.ready(deadline)
        self._used=True
        child=self._process
        def send():
            remaining=memoryview(struct.pack('!I',len(data))+data)
            try:
                while remaining:
                    count=child.stdin.write(remaining)
                    if not count:
                        raise OSError('short inference worker request')
                    remaining=remaining[count:]
            finally:
                child.stdin.close()
        def receive():
            output=bytearray()
            while len(output)<=_LIMIT+4:
                chunk=child.stdout.read(_LIMIT+5-len(output))
                if not chunk:
                    break
                output.extend(chunk)
            return output
        writer=_thread(send)
        reader=_thread(receive)
        stopped_probe=self._stop_probe()
        _get(writer,deadline,stopped_probe=stopped_probe)
        record=_get(reader,deadline,stopped_probe=stopped_probe)
        if len(record)<4 or len(record)>_LIMIT+4 or struct.unpack('!I',record[:4])[0]!=len(record)-4:
            raise WorkerProtocolError('inference worker returned an invalid frame')
        try:
            code=child.wait(timeout=_time_left(deadline))
            self._reaped=True
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError('inference worker deadline expired') from exc
        _time_left(deadline)
        if code:
            raise WorkerProtocolError(f'inference worker exited with status {code}')
        return bytes(record[4:])

    def _begin_teardown(self):
        child=self._process
        if not self._kill_sent and not self._reaped:
            try:
                if os.name=='posix':
                    os.killpg(child.pid,signal.SIGKILL)
                elif self._job is not None:
                    self._job.terminate()
                else:
                    child.kill()
            except ProcessLookupError:
                pass
            except OSError:
                return False
            self._kill_sent=True
        if not self._reaped and self._reap_result is None:
            # Begin exactly one blocking wait without consuming caller grace.
            self._reap_result=_thread(child.wait)
        return True

    def cleanup(self,grace=WORKER_CLEANUP_GRACE_SECONDS):
        # Reaping the process and independently observing an empty Windows
        # job share one cleanup budget, measured on a high-resolution clock.
        deadline=perf_counter_ns()+int(grace*1e9)
        child=self._process
        if not self._begin_teardown():
            return False
        if not self._reaped:
            try:
                reaped,_=self._reap_result.get(timeout=max(0,deadline-perf_counter_ns())/1e9)
            except queue.Empty:
                return False
            self._reap_result=None
            if not reaped:
                return False
            self._reaped=True
        if os.name=='posix':
            try:
                os.killpg(child.pid,0)
            except ProcessLookupError:
                pass
            except PermissionError:
                return False
            else:
                return False
        if self._job is not None:
            try:
                termination_requested=False
                while self._job.active():
                    # WaitForSingleObject can report a terminated parent
                    # before Job Object accounting reflects its exit. Use
                    # the remaining grace to verify the entire contained job.
                    # The original job handle remains authoritative even
                    # after the original process ID has been reaped.
                    if not termination_requested:
                        self._job.terminate()
                        termination_requested=True
                    remaining=deadline-perf_counter_ns()
                    if remaining<=0:
                        return False
                    sleep(min(remaining,_JOB_ACCOUNTING_POLL_NS)/1e9)
                self._job.close()
            except OSError:
                return False
            self._job=None
        child.stdin.close()
        child.stdout.close()
        return True

    def __enter__(self):
        return self

    def __exit__(self,*_):
        if not self.cleanup():
            raise WorkerCleanupPending(self)


def _job_for(pid):
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_=[('process_time',c.c_int64),('job_time',c.c_int64),('flags',w.DWORD),
                  ('minimum_working_set',c.c_size_t),('maximum_working_set',c.c_size_t),
                  ('active_process_limit',w.DWORD),('affinity',c.c_size_t),
                  ('priority',w.DWORD),('scheduling',w.DWORD)]

    class IO(c.Structure):
        _fields_=[(name,c.c_uint64) for name in (
            'read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]

    class Extended(c.Structure):
        _fields_=[('basic',Basic),('io',IO),('process_memory',c.c_size_t),
                  ('job_memory',c.c_size_t),('peak_process',c.c_size_t),('peak_job',c.c_size_t)]

    class Accounting(c.Structure):
        _fields_=[(name,c.c_int64) for name in (
            'user','kernel','period_user','period_kernel')]+[(name,w.DWORD) for name in (
            'faults','total','active','terminated')]

    win=c.WinDLL('kernel32',use_last_error=True)
    def api(name,result,*arguments):
        fn=getattr(win,name)
        fn.argtypes=arguments
        fn.restype=result
        return fn
    def checked(value):
        if not value:
            raise c.WinError(c.get_last_error())
        return value
    create=api('CreateJobObjectW',w.HANDLE,w.LPVOID,w.LPCWSTR)
    configure=api('SetInformationJobObject',w.BOOL,w.HANDLE,c.c_int,w.LPVOID,w.DWORD)
    open_process=api('OpenProcess',w.HANDLE,w.DWORD,w.BOOL,w.DWORD)
    assign=api('AssignProcessToJobObject',w.BOOL,w.HANDLE,w.HANDLE)
    query=api('QueryInformationJobObject',w.BOOL,w.HANDLE,c.c_int,w.LPVOID,w.DWORD,c.POINTER(w.DWORD))
    terminate=api('TerminateJobObject',w.BOOL,w.HANDLE,w.UINT)
    close=api('CloseHandle',w.BOOL,w.HANDLE)
    job=checked(create(None,None))
    limits=Extended()
    limits.basic.flags=0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    try:
        checked(configure(job,9,c.byref(limits),c.sizeof(limits)))
        process=checked(open_process(0x0100|0x0001,False,pid))  # SET_QUOTA | TERMINATE
        try:
            checked(assign(job,process))
        finally:
            close(process)
    except BaseException:
        close(job)
        raise

    class Job:
        def terminate(self):
            checked(terminate(job,137))

        def active(self):
            accounting=Accounting()
            checked(query(job,1,c.byref(accounting),c.sizeof(accounting),None))
            return accounting.active

        def close(self):
            checked(close(job))

    return Job()
