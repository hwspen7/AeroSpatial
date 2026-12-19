"""Bounded, opt-in real NVIDIA pressure test in a preconfigured dedicated job."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import re
import stat
from time import time_ns

from aerospatial_tools.cgroup_budget import _PROC_LIMIT, _bounded, _candidate_mounts, _open_group
from aerospatial_tools.device_memory_domain import (
    NvidiaDeviceMemoryDomain, _DRIVERS, _UUID, _driver, _nvml_call, _region_value,
)
from aerospatial_tools.process_memory import HardResourceLimitUnavailable


_MIB=1024**2
_MIN_CAP=64*_MIB
_MAX_CAP=512*_MIB
_BELOW=4*_MIB
_EXCESS=4*_MIB
_MARGIN=256*_MIB
_TOLERANCE=2*_MIB
_SCHEMA='aerospatial.nvidia-memory-pressure/1'
_AUTHORITY='linux-cgroup-v2-nvidia-dmem'
_ROOT='/sys/fs/cgroup'
_CUDA_OOM=2  # CUDA_ERROR_OUT_OF_MEMORY is the documented driver response.


class _NvMemory(c.Structure):
    _fields_=[('total',c.c_ulonglong),('free',c.c_ulonglong),('used',c.c_ulonglong)]


class _NvProcess(c.Structure):
    _fields_=[('pid',c.c_uint),('used',c.c_ulonglong),('gpu_instance',c.c_uint),('compute_instance',c.c_uint)]


def _number(value,minimum=0,maximum=2**63-1):
    return type(value) is int and minimum<=value<=maximum


def _require_small_cap(value):
    if not _number(value,_MIN_CAP,_MAX_CAP):
        raise ValueError('NVIDIA pressure cap must be between 64 and 512 MiB')


def _processes(lib,handle,name):
    count=c.c_uint(16)
    processes=(_NvProcess*16)()
    _nvml_call(lib,name,(c.c_void_p,c.POINTER(c.c_uint),c.POINTER(_NvProcess)),
               handle,c.byref(count),processes)
    if count.value>len(processes):
        raise ValueError('NVIDIA GPU process inventory is not bounded')
    return {processes[i].pid for i in range(count.value)}


def _physical_observation(domain,*,active):
    snapshot=domain.check()
    mounts=[dev for mount,dev in _candidate_mounts(_bounded('/proc/self/mountinfo',_PROC_LIMIT))
            if mount==_ROOT]
    if len(mounts)!=1:
        raise ValueError('physical pressure requires an actual cgroup hierarchy mount')
    root_fd=_open_group(_ROOT,'/',mounts[0])
    try:
        group_fd=_open_group(_ROOT,snapshot.group,mounts[0])
        try:
            membership=_bounded('cgroup.procs',65536,group_fd).splitlines()
            descendants=[row for line in _bounded('cgroup.stat',4096,group_fd).splitlines()
                         if (row:=line.split()) and row[0]==b'nr_descendants']
            if membership!=[str(os.getpid()).encode()] or descendants!=[[b'nr_descendants',b'0']]:
                raise ValueError('pressure requires a dedicated one-process cgroup with no child groups')
            capacity=_region_value(_bounded('dmem.capacity',256*1024,root_fd),snapshot.region)
            root_used=_region_value(_bounded('dmem.current',256*1024,root_fd),snapshot.region)
        finally:
            os.close(group_fd)
    finally:
        os.close(root_fd)
    with _driver(domain.device_uuid) as (lib,handle,region):
        if region!=snapshot.region:
            raise ValueError('driver region changed during physical readback')
        mode=c.c_uint()
        display=c.c_uint()
        _nvml_call(lib,'nvmlDeviceGetComputeMode',(c.c_void_p,c.POINTER(c.c_uint)),handle,c.byref(mode))
        _nvml_call(lib,'nvmlDeviceGetDisplayActive',(c.c_void_p,c.POINTER(c.c_uint)),handle,c.byref(display))
        # A racing compute process cannot establish another context in
        # exclusive-process mode. A live display is never a pressure target.
        if mode.value!=3 or display.value!=0:
            raise ValueError('GPU is not preconfigured exclusive-process and display-inactive')
        compute=_processes(lib,handle,'nvmlDeviceGetComputeRunningProcesses_v3')
        graphics=_processes(lib,handle,'nvmlDeviceGetGraphicsRunningProcesses_v3')
        if graphics or compute!=({os.getpid()} if active else set()):
            raise ValueError('another GPU client is present or this process is not attested')
        info=_NvMemory()
        _nvml_call(lib,'nvmlDeviceGetMemoryInfo',(c.c_void_p,c.POINTER(_NvMemory)),handle,c.byref(info))
        physical_total,physical_free=info.total,info.free
        if (not snapshot.limit_bytes+_MARGIN<=physical_total<=capacity+64*_MIB
                or abs(physical_total-capacity)>max(64*_MIB,capacity//16)
                or not 0<=root_used<=capacity or not 0<physical_free<=physical_total):
            raise ValueError('device-wide NVML reading is cap-adjusted or cannot corroborate physical capacity')
        # Require both physical-wide NVML free and root kernel headroom: a
        # scoped CUDA memory-info call must not be used for physical safety.
        free=min(physical_free,capacity-root_used)
        if free<snapshot.limit_bytes+_EXCESS+_MARGIN:
            raise ValueError('insufficient independent physical headroom to attempt bounded pressure')
        return {'limit_bytes':snapshot.limit_bytes,'charged_bytes':snapshot.charged_bytes,
                'headroom_bytes':snapshot.headroom_bytes,'region':region,
                'device_total_bytes':physical_total,'device_free_bytes':physical_free,
                'root_capacity_bytes':capacity,'root_charged_bytes':root_used,
                'device_safe_headroom_bytes':free,'one_process_group':True,
                'exclusive_compute':True,'display_inactive':True,
                'foreign_gpu_processes':0,'phase_active_context':active}


def _trusted_cuda():
    for folder in _DRIVERS:
        try:
            file=(Path(folder)/'libcuda.so.1').resolve(strict=True)
            if not str(file).startswith(('/usr/lib/','/usr/lib64/')):
                continue
            if any((meta:=item.stat()).st_uid!=0 or meta.st_mode&0o022
                   or not (stat.S_ISREG(meta.st_mode) if i==0 else stat.S_ISDIR(meta.st_mode))
                   for i,item in enumerate((file,*file.parents))):
                continue
            return c.CDLL(str(file))
        except OSError:
            continue
    raise ValueError('trusted system CUDA driver library is unavailable')


def _functions():
    driver=_trusted_cuda()
    result=[]
    for name,signature in (('cuMemAlloc_v2',(c.POINTER(c.c_uint64),c.c_size_t)),
                           ('cuMemFree_v2',(c.c_uint64,)),
                           ('cuMemsetD8_v2',(c.c_uint64,c.c_ubyte,c.c_size_t)),
                           ('cuCtxSynchronize',())):
        api=getattr(driver,name)
        api.argtypes=signature
        api.restype=c.c_int
        result.append(api)
    return result


def _pressure(domain,report):
    from aerospatial_tools.geometry_dispatch import _physical_cuda, _pinned_cuda_context
    report['samples']['precontext']=_physical_observation(domain,active=False)
    report['authority']=_AUTHORITY
    _require_small_cap(report['samples']['precontext']['limit_bytes'])
    alloc,free,touch,sync=_functions()
    with _pinned_cuda_context(domain.device_uuid):
        reason,current=_physical_cuda()
        if (reason!='physical-cuda' or not current.accounting_valid
                or current.uuid.casefold()!=domain.device_uuid.casefold()):
            raise ValueError('active context does not bind the named physical CUDA device')
        phase=_physical_observation(domain,active=True)
        report['samples']['baseline']=phase
        cap=phase['limit_bytes']
        if phase['headroom_bytes']<_BELOW or current.total_bytes>cap or current.free_bytes<_BELOW:
            raise ValueError('insufficient actual cap-scoped CUDA space for safe below-cap allocation')
        report['physical_trial']=True
        pointer=c.c_uint64()
        status=alloc(c.byref(pointer),_BELOW)
        report['below']={'requested_bytes':_BELOW,'allocation_driver_status':status}
        if status!=0:
            raise ValueError('small allocation refused unexpectedly')
        try:
            report['below']['touch_driver_status']=touch(pointer.value,90,_BELOW)
            report['below']['sync_driver_status']=sync()
            if report['below']['touch_driver_status']!=0 or report['below']['sync_driver_status']!=0:
                raise ValueError('below-cap allocation could not be touched and synchronized')
            report['samples']['allocated']=_physical_observation(domain,active=True)
        finally:
            report['below']['free_driver_status']=free(pointer.value)
        if report['below']['free_driver_status']!=0 or sync()!=0:
            raise ValueError('below-cap allocation failed to release')
        released=report['samples']['released']=_physical_observation(domain,active=True)
        if (report['samples']['allocated']['charged_bytes']-phase['charged_bytes']<_BELOW
                or abs(released['charged_bytes']-phase['charged_bytes'])>_TOLERANCE):
            raise ValueError('kernel accounting did not witness allocation and release')
        # One raw CUDA driver attempt, with no allocator cache, retries or
        # touching bytes if the configured limit proves broken.
        pointer=c.c_uint64()
        status=alloc(c.byref(pointer),cap+_EXCESS)
        report['over']={'requested_bytes':cap+_EXCESS,'allocation_driver_status':status,
                        'attempts':1,'touched':False}
        if status==0:
            report['over']['unexpected_release_driver_status']=free(pointer.value)
            raise ValueError('driver allocated beyond the verified GPU cap')
        if status!=_CUDA_OOM:
            raise ValueError('driver refusal did not report CUDA_ERROR_OUT_OF_MEMORY')
        report['samples']['after_refusal']=_physical_observation(domain,active=True)


def validate_pressure(report,*,device_uuid=None):
    """Audit numeric and provenance consistency; never authenticate external hardware."""
    if (type(report) is not dict or report.get('schema')!=_SCHEMA or report.get('accepted') is not True
            or report.get('physical_trial') is not True or report.get('authority')!=_AUTHORITY
            or report.get('source')!='direct-nvml-kernel-cuda-driver' or report.get('reason') is not None
            or type(report.get('device_uuid')) is not str or _UUID.fullmatch(report['device_uuid']) is None
            or device_uuid is not None and (type(device_uuid) is not str
                or device_uuid.casefold()!=report['device_uuid'].casefold())
            or type(report.get('group')) is not str or not report['group'].startswith('/')
            or report['group']=='/' or not _number(report.get('started_unix_ns'),1)
            or not _number(report.get('finished_unix_ns'),report['started_unix_ns'])):
        raise ValueError('pressure evidence does not attest a qualified physical trial')
    _require_small_cap(report.get('requested_maximum_bytes'))
    samples=report.get('samples')
    keys=('precontext','baseline','allocated','released','after_refusal')
    if type(samples) is not dict or set(samples)!=set(keys):
        raise ValueError('pressure evidence requires all before/after samples')
    if any(type(samples[key]) is not dict for key in keys):
        raise ValueError('invalid device pressure sample')
    baseline=samples['baseline']
    cap=baseline.get('limit_bytes')
    _require_small_cap(cap)
    if cap>report['requested_maximum_bytes']:
        raise ValueError('measured pressure cap exceeds requested ceiling')
    region=baseline.get('region')
    if type(region) is not str or re.fullmatch(r'nvidia/[0-9a-f]{8}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]/vidmem',region) is None:
        raise ValueError('pressure evidence does not identify an exact NVIDIA PCI region')
    for key,value in samples.items():
        if (value.get('region')!=region or value.get('limit_bytes')!=cap
                or value.get('one_process_group') is not True or value.get('exclusive_compute') is not True
                or value.get('display_inactive') is not True or type(value.get('foreign_gpu_processes')) is not int
                or value['foreign_gpu_processes']!=0 or value.get('phase_active_context') is not (key!='precontext')
                or not all(_number(value.get(k)) for k in (
                    'charged_bytes','headroom_bytes','device_total_bytes','device_free_bytes',
                    'root_capacity_bytes','root_charged_bytes','device_safe_headroom_bytes'))):
            raise ValueError('physical sample lacks job, context or accounting evidence')
        device_total=value['device_total_bytes']
        root=value['root_capacity_bytes']
        if (not 0<=value['charged_bytes']<=cap
                or not 0<=value['headroom_bytes']<=cap-value['charged_bytes']
                or not cap+_MARGIN<=device_total<=root+64*_MIB
                or abs(device_total-root)>max(64*_MIB,root//16)
                or not 0<=value['root_charged_bytes']<=root
                or not 0<value['device_free_bytes']<=device_total
                or value['device_safe_headroom_bytes']!=min(value['device_free_bytes'],root-value['root_charged_bytes'])
                or value['device_safe_headroom_bytes']<cap+_EXCESS+_MARGIN):
            raise ValueError('unsafe or inconsistent reported physical headroom')
    if (baseline['headroom_bytes']<_BELOW or samples['allocated']['charged_bytes']-baseline['charged_bytes']<_BELOW
            or any(abs(samples[key]['charged_bytes']-baseline['charged_bytes'])>_TOLERANCE
                   for key in ('released','after_refusal'))):
        raise ValueError('pressure evidence lacks observed allocation, release or refusal stability')
    below=report.get('below')
    over=report.get('over')
    if (type(below) is not dict or type(over) is not dict
            or not _number(below.get('requested_bytes'),_BELOW,_BELOW)
            or any(not _number(below.get(key),0,0) for key in
                   ('allocation_driver_status','touch_driver_status','sync_driver_status','free_driver_status'))
            or not _number(over.get('requested_bytes'),cap+_EXCESS,cap+_EXCESS)
            or not _number(over.get('allocation_driver_status'),_CUDA_OOM,_CUDA_OOM)
            or not _number(over.get('attempts'),1,1) or over.get('touched') is not False
            or 'unexpected_release_driver_status' in over):
        raise ValueError('evidence lacks one measured over-cap driver refusal')
    return True


def _private_output(path):
    # Explicit destination may not replace media or leave a world-readable
    # hardware identifier. Parent must be a caller-owned private directory.
    directory=path.parent
    mode=directory.lstat()
    if (not stat.S_ISDIR(mode.st_mode) or hasattr(os,'geteuid')
            and (mode.st_uid!=os.geteuid() or mode.st_mode&0o077)):
        raise ValueError('pressure output requires a private caller-owned directory')
    dir_flags=os.O_RDONLY|getattr(os,'O_DIRECTORY',0)|getattr(os,'O_NOFOLLOW',0)
    parent=os.open(directory,dir_flags)
    try:
        now=os.fstat(parent)
        if (now.st_dev,now.st_ino)!=(mode.st_dev,mode.st_ino):
            raise ValueError('pressure output directory changed')
        fd=os.open(path.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=parent)
        return os.fdopen(fd,'w',encoding='utf-8')
    finally:
        os.close(parent)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group',required=True)
    parser.add_argument('--device',required=True)
    parser.add_argument('--maximum-bytes',required=True,type=int)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args(argv)
    if os.name!='posix':
        parser.error('NVIDIA pressure requires a POSIX private report destination; no physical attempt made')
    try:
        _require_small_cap(args.maximum_bytes)
        domain=NvidiaDeviceMemoryDomain(args.group,args.device,args.maximum_bytes)
        with _private_output(args.output) as output:
            report=dict(schema=_SCHEMA,source='direct-nvml-kernel-cuda-driver',authority=None,accepted=False,
                        physical_trial=False,reason=None,device_uuid=args.device,group=args.group,
                        requested_maximum_bytes=args.maximum_bytes,started_unix_ns=time_ns(),
                        samples={},below=None,over=None)
            try:
                _pressure(domain,report)
                report.update(accepted=True,finished_unix_ns=time_ns())
                validate_pressure(report,device_uuid=args.device)
            except (HardResourceLimitUnavailable,ValueError,OSError,RuntimeError,AttributeError,ImportError) as exc:
                report.update(accepted=False,reason=str(exc)[:400],finished_unix_ns=time_ns())
            print(json.dumps(report,sort_keys=True,allow_nan=False),file=output)
            output.flush()
            os.fsync(output.fileno())
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
    return 0 if report['accepted'] else 2


if __name__=='__main__':
    raise SystemExit(main())
