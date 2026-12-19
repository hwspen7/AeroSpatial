"""Windows job-level committed-memory authority for trusted workloads."""

import _winapi
import ctypes as c
from ctypes import wintypes as w
import subprocess


_JOB_MEMORY=0x0200
_KILL_ON_CLOSE=0x2000
_FLAGS=_JOB_MEMORY|_KILL_ON_CLOSE
_EXTENDED=9
_ACCOUNTING=1
_SUSPENDED=0x0004


class _Basic(c.Structure):
    _fields_=[('process_time',c.c_int64),('job_time',c.c_int64),('flags',w.DWORD),
              ('minimum_working_set',c.c_size_t),('maximum_working_set',c.c_size_t),
              ('active_process_limit',w.DWORD),('affinity',c.c_size_t),
              ('priority',w.DWORD),('scheduling',w.DWORD)]


class _Io(c.Structure):
    _fields_=[(name,c.c_uint64) for name in (
        'read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]


class _Extended(c.Structure):
    _fields_=[('basic',_Basic),('io',_Io),('process_memory',c.c_size_t),
              ('job_memory',c.c_size_t),('peak_process',c.c_size_t),('peak_job',c.c_size_t)]


class _Accounting(c.Structure):
    _fields_=[(name,c.c_int64) for name in (
        'user','kernel','period_user','period_kernel')]+[(name,w.DWORD) for name in (
        'faults','total','active','terminated')]


def _api(name,result,*arguments):
    fn=getattr(c.WinDLL('kernel32',use_last_error=True),name)
    fn.argtypes=arguments
    fn.restype=result
    return fn


_create=_api('CreateJobObjectW',w.HANDLE,w.LPVOID,w.LPCWSTR)
_set=_api('SetInformationJobObject',w.BOOL,w.HANDLE,c.c_int,w.LPVOID,w.DWORD)
_query=_api('QueryInformationJobObject',w.BOOL,w.HANDLE,c.c_int,w.LPVOID,w.DWORD,c.POINTER(w.DWORD))
_assign=_api('AssignProcessToJobObject',w.BOOL,w.HANDLE,w.HANDLE)
_member=_api('IsProcessInJob',w.BOOL,w.HANDLE,w.HANDLE,c.POINTER(w.BOOL))
_resume=_api('ResumeThread',w.DWORD,w.HANDLE)


def _ok(value):
    if not value:
        raise c.WinError(c.get_last_error())
    return value


class _Process:
    def __init__(self,handle,pid):
        self._handle,self.pid=handle,pid

    def exit_code(self):
        if _winapi.WaitForSingleObject(self._handle,0)!=_winapi.WAIT_OBJECT_0:
            raise OSError('job appeared empty before workload root terminated')
        return _winapi.GetExitCodeProcess(self._handle)

    def __enter__(self):
        return self

    def __exit__(self,*_):
        _winapi.CloseHandle(self._handle)


class WindowsProcessTree:
    """A shared and non-inherited kernel object held only by the supervisor."""

    def __init__(self,limit_bytes):
        self._limit=limit_bytes
        self._job=_ok(_create(None,None))
        limits=_Extended()
        limits.basic.flags=_FLAGS
        limits.job_memory=limit_bytes
        try:
            _ok(_set(self._job,_EXTENDED,c.byref(limits),c.sizeof(limits)))
            self.snapshot()
        except BaseException:
            self.close()
            raise

    def snapshot(self):
        if self._job is None:
            raise OSError('job is closed')
        limits,accounting=_Extended(),_Accounting()
        _ok(_query(self._job,_EXTENDED,c.byref(limits),c.sizeof(limits),None))
        _ok(_query(self._job,_ACCOUNTING,c.byref(accounting),c.sizeof(accounting),None))
        if limits.basic.flags!=_FLAGS or limits.job_memory!=self._limit:
            raise OSError('job memory limit or descendant policy changed')
        return dict(allocation_authority=True,charged_scope='windows-job-committed-memory',
                    memory_limit_bytes=limits.job_memory,peak_bytes=limits.peak_job,
                    active_processes=accounting.active,total_processes=accounting.total)

    def start(self,arguments):
        # No DLL initialization, Python import, user entry point, or process
        # creation can run before AssignProcessToJobObject and membership proof.
        self.snapshot()
        hp,ht,pid,_tid=_winapi.CreateProcess(
            arguments[0],subprocess.list2cmdline(arguments),None,None,False,
            _SUSPENDED,None,None,subprocess.STARTUPINFO())
        try:
            _ok(_assign(self._job,hp))
            witnessed=w.BOOL()
            _ok(_member(hp,self._job,c.byref(witnessed)))
            if not witnessed.value:
                raise OSError('child is not in the strict memory job')
            self.snapshot()
            if _resume(ht)!=1:
                raise OSError('failed to resume admitted workload exactly once')
            return _Process(hp,pid)
        except BaseException:
            try:
                _winapi.TerminateProcess(hp,137)
                _winapi.WaitForSingleObject(hp,3000)
            finally:
                _winapi.CloseHandle(hp)
            raise
        finally:
            _winapi.CloseHandle(ht)

    def close(self):
        if self._job is not None:
            _winapi.CloseHandle(self._job)
            self._job=None

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()


def assert_current_job(limit_bytes):
    """The qualification fixture must never allocate outside its intended job."""
    limits=_Extended()
    _ok(_query(None,_EXTENDED,c.byref(limits),c.sizeof(limits),None))
    if limits.basic.flags!=_FLAGS or limits.job_memory!=limit_bytes:
        raise OSError('fixture is not inside a dedicated Windows job with the exact aggregate cap')
