"""Qualify a preconfigured NVIDIA Linux dmem ceiling; never configure the device."""
from contextlib import contextmanager, ExitStack
import ctypes as c
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
import sys
from threading import Lock

from aerospatial_tools.cgroup_budget import (
    _GROUP, _PROC_LIMIT, _bounded, _candidate_mounts, _membership, _open_group, _path,
)
from aerospatial_tools.process_memory import HardResourceLimitUnavailable


_UUID=re.compile(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z')
_PCI=re.compile(r'([0-9a-fA-F]{4}|[0-9a-fA-F]{8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])\Z')
_ROOT='/sys/fs/cgroup'
_DRIVERS=('/usr/lib/x86_64-linux-gnu','/usr/lib/aarch64-linux-gnu','/usr/lib64','/usr/lib')
_OVERRIDE_KEYS=('LD_PRELOAD','LD_LIBRARY_PATH','LD_AUDIT','NUMBA_CUDA_DRIVER','CUDA_INJECTION64_PATH',
                'CUDA_MPS_PINNED_DEVICE_MEM_LIMIT')
_REGION_LIMIT=256*1024


def _no(reason):
    return HardResourceLimitUnavailable('NVIDIA dmem: '+reason)


def _driver_region(bus_id,domain,bus,device):
    match=_PCI.fullmatch(bus_id) if type(bus_id) is str else None
    if match is None or tuple(int(value,16) for value in match.groups()[:3])!=(domain,bus,device):
        raise _no('NVML PCI location is missing or inconsistent')
    if not 0<=device<=31:
        raise _no('invalid physical PCI device index')
    return f'nvidia/{domain:08x}:{bus:02x}:{device:02x}.{match[4]}/vidmem'


def _region_value(raw,region,*,allow_max=False):
    marker=region.encode('ascii')
    matches=[row for line in raw.splitlines() if (row:=line.split()) and row[0]==marker]
    if len(matches)!=1 or len(matches[0])!=2:
        raise _no('missing, ambiguous or invalid exact device region')
    token=matches[0][1]
    if token==b'max' and allow_max:
        return None
    if re.fullmatch(rb'0|[1-9][0-9]{0,18}',token) is None or int(token)>=2**63:
        raise _no('device cap or counter is unlimited or invalid')
    return int(token)


def _trusted_nvml():
    if any(os.environ.get(name) for name in _OVERRIDE_KEYS):
        raise _no('unchecked driver or per-client allocator overrides are not accepted')
    for folder in _DRIVERS:
        try:
            file=(Path(folder)/'libnvidia-ml.so.1').resolve(strict=True)
            nodes=(file,*file.parents)
            if not str(file).startswith(('/usr/lib/','/usr/lib64/')):
                continue
            if any((info:=node.stat()).st_uid!=0 or info.st_mode&0o022
                   or not (stat.S_ISREG(info.st_mode) if index==0 else stat.S_ISDIR(info.st_mode))
                   for index,node in enumerate(nodes)):
                continue
            return c.CDLL(str(file))
        except OSError:
            continue
    raise _no('trusted system NVML library not available')


class _PciInfo(c.Structure):
    # nvmlDeviceGetPciInfo_v3 public nvmlPciInfo_t ABI.
    _fields_=[('legacy',c.c_char*16),('domain',c.c_uint),('bus',c.c_uint),('device',c.c_uint),
              ('vendor_device',c.c_uint),('subsystem',c.c_uint),('bus_id',c.c_char*32)]


class _MemoryLimits(c.Structure):
    # Public nvmlGetMemoryLimits_v1_t; all counters are bytes.
    _fields_=[('namespace',c.c_char_p),('soft',c.c_ulonglong),('hard',c.c_ulonglong),
              ('current',c.c_ulonglong)]


def _nvml_function(lib,name,signature):
    fun=getattr(lib,name)
    fun.argtypes=signature
    fun.restype=c.c_int
    return fun


def _nvml_call(lib,name,signature,*args):
    result=_nvml_function(lib,name,signature)(*args)
    if result:
        raise _no(f'NVML refused {name} (status {result})')


@contextmanager
def _driver(uuid):
    """Return bound physical adapter handle, exact region and read-only library."""
    try:
        lib=_trusted_nvml()
        _nvml_call(lib,'nvmlInit_v2',())
        try:
            handle=c.c_void_p()
            _nvml_call(lib,'nvmlDeviceGetHandleByUUID',(c.c_char_p,c.POINTER(c.c_void_p)),
                       uuid.encode('ascii'),c.byref(handle))
            shown=c.create_string_buffer(96)
            _nvml_call(lib,'nvmlDeviceGetUUID',(c.c_void_p,c.c_void_p,c.c_uint),
                       handle,shown,len(shown))
            if shown.value.decode('ascii').casefold()!=uuid.casefold():
                raise _no('driver returned a different physical GPU UUID')
            mig=c.c_uint()
            _nvml_call(lib,'nvmlDeviceIsMigDeviceHandle',(c.c_void_p,c.POINTER(c.c_uint)),handle,c.byref(mig))
            if mig.value!=0:
                raise _no('MIG handles have no qualified dmem authority')
            active=c.c_uint()
            pending=c.c_uint()
            state=_nvml_function(lib,'nvmlDeviceGetMigMode',(c.c_void_p,c.POINTER(c.c_uint),
                                                          c.POINTER(c.c_uint)))(handle,c.byref(active),c.byref(pending))
            # 3 is NVML_ERROR_NOT_SUPPORTED on GPUs without MIG mode.
            if state not in (0,3) or (state==0 and (active.value!=0 or pending.value!=0)):
                raise _no('MIG mode is enabled, pending or unverified')
            virtualization=c.c_uint()
            _nvml_call(lib,'nvmlDeviceGetVirtualizationMode',(c.c_void_p,c.POINTER(c.c_uint)),
                       handle,c.byref(virtualization))
            if virtualization.value!=0:
                raise _no('virtual adapter is not a qualified physical NVIDIA dmem domain')
            version=c.c_int()
            _nvml_call(lib,'nvmlSystemGetCudaDriverVersion_v2',(c.POINTER(c.c_int),),c.byref(version))
            if version.value<13040:
                raise _no('CUDA 13.4 or newer device-memory driver required')
            pci=_PciInfo()
            _nvml_call(lib,'nvmlDeviceGetPciInfo_v3',(c.c_void_p,c.POINTER(_PciInfo)),handle,c.byref(pci))
            if (pci.vendor_device&0xffff)!=0x10de:
                raise _no('NVML adapter does not report NVIDIA PCI vendor identity')
            yield lib,handle,_driver_region(pci.bus_id.decode('ascii'),pci.domain,pci.bus,pci.device)
        finally:
            _nvml_call(lib,'nvmlShutdown',())
    except (AttributeError,UnicodeError) as exc:
        raise _no('driver interface or identity is not available') from exc


def _read_ceiling(lib,handle,namespace):
    limits=_MemoryLimits(namespace.encode('ascii'))
    _nvml_call(lib,'nvmlDeviceGetMemoryLimits_v1',(c.c_void_p,c.POINTER(_MemoryLimits)),handle,c.byref(limits))
    return limits.hard


@dataclass(frozen=True)
class DeviceMemorySnapshot:
    group: str
    device_uuid: str
    region: str
    limit_bytes: int
    charged_bytes: int
    headroom_bytes: int
    authority: str='linux-cgroup-v2-nvidia-dmem'


class NvidiaDeviceMemoryDomain:
    """Bind exact leaf, live physical device and verified NVML/kernel limit."""
    def __init__(self,group,device_uuid,ceiling_bytes):
        if (not _path(group,_GROUP) or group=='/' or len(group)>256 or group.count('/')>12
                or type(device_uuid) is not str or _UUID.fullmatch(device_uuid) is None
                or type(ceiling_bytes) is not int or not 0<ceiling_bytes<=2**40):
            raise ValueError('require named non-root cgroup, physical NVIDIA GPU UUID and finite device cap')
        self.group,self.device_uuid,self.ceiling=group,device_uuid,ceiling_bytes
        self._identity=None
        self._lock=Lock()

    def check(self):
        if not sys.platform.startswith('linux'):
            raise _no('requires Linux cgroup-v2 device memory')
        with self._lock:
            try:
                return self._check()
            except HardResourceLimitUnavailable:
                raise
            except OSError as exc:
                raise _no('real kernel controls or driver bindings unavailable') from exc

    def _check(self):
        privileges={name:value for line in _bounded('/proc/self/status',65536).splitlines()
                    if b':' in line and (name:=line.partition(b':')[0]) in (b'CapEff',b'CapPrm')
                    for value in (line.partition(b':')[2].strip(),)}
        if (os.geteuid()==0 or len(privileges)!=2
                or any(re.fullmatch(rb'0+',mask) is None for mask in privileges.values())):
            raise _no('worker may not hold privileged device-limit authority')
        member=_membership(_bounded('/proc/self/cgroup',65536))
        anchors=[device for mount,device in _candidate_mounts(_bounded('/proc/self/mountinfo',_PROC_LIMIT))
                 if mount==_ROOT]
        if member!=self.group or len(anchors)!=1:
            raise _no('current worker is not in the required real mounted cgroup')
        path=member.lstrip('/').split('/')
        groups=['/']+['/'+'/'.join(path[:i]) for i in range(1,len(path)+1)]
        with ExitStack() as stack:
            fds=[_open_group(_ROOT,name,anchors[0]) for name in groups[:1]]
            stack.callback(os.close,fds[0])
            for name in groups[1:]:
                fd=_open_group(_ROOT,name,anchors[0])
                stack.callback(os.close,fd)
                fds.append(fd)
            leaf=fds[-1]
            for fd in fds:
                if os.access('.',os.W_OK,dir_fd=fd,effective_ids=True):
                    raise _no('worker can mutate its authoritative cgroup path')
            for fd in fds[:-1]:
                if b'dmem' not in _bounded('cgroup.subtree_control',4096,fd).split():
                    raise _no('device controller is not contiguous down to the real leaf')
                if os.access('cgroup.subtree_control',os.W_OK,dir_fd=fd,effective_ids=True):
                    raise _no('worker can reconfigure the authoritative device hierarchy')
            for fd in fds[1:]:
                for control in ('dmem.max','cgroup.procs','cgroup.threads'):
                    if os.access(control,os.W_OK,dir_fd=fd,effective_ids=True):
                        raise _no('worker can change the device limit or job membership')
            if (str(os.getpid()).encode() not in _bounded('cgroup.procs',65536,leaf).splitlines()
                    or _bounded('cgroup.type',64,leaf).strip()!=b'domain'):
                raise _no('process membership or leaf type cannot be verified')
            with _driver(self.device_uuid) as (lib,handle,region):
                capacity=_region_value(_bounded('dmem.capacity',_REGION_LIMIT,fds[0]),region)
                limits=tuple(_region_value(_bounded('dmem.max',_REGION_LIMIT,fd),region,allow_max=True)
                             for fd in fds[1:])
                if (limits[-1] is None or not 0<limits[-1]<=min(self.ceiling,capacity)
                        or any(value is not None and not 0<value<=capacity for value in limits)):
                    raise _no('exact leaf has no finite authoritative device ceiling')
                driver_limit=_read_ceiling(lib,handle,_ROOT+member)
                if driver_limit!=limits[-1]:
                    raise _no('driver and kernel leaf device ceilings do not match')
                current=[_region_value(_bounded('dmem.current',_REGION_LIMIT,fd),region) for fd in fds[1:]]
                if any(amount>capacity or cap is not None and amount>cap
                       for amount,cap in zip(current,limits)):
                    raise _no('device charges are above authoritative bounds')
                recaptured=tuple(_region_value(_bounded('dmem.max',_REGION_LIMIT,fd),region,allow_max=True)
                                 for fd in fds[1:])
                if (recaptured!=limits or _membership(_bounded('/proc/self/cgroup',65536))!=member
                        or str(os.getpid()).encode() not in _bounded('cgroup.procs',65536,leaf).splitlines()):
                    raise _no('device ceiling or process membership changed during readback')
                reopened=_open_group(_ROOT,member,anchors[0])
                stack.callback(os.close,reopened)
                metas=[os.fstat(fd) for fd in fds]
                identities=tuple((meta.st_dev,meta.st_ino) for meta in metas)
                reopened_meta=os.fstat(reopened)
                if identities[-1]!=(reopened_meta.st_dev,reopened_meta.st_ino):
                    raise _no('physical device job identity changed')
                identity=(identities,region,capacity,limits)
                if self._identity is not None and identity!=self._identity:
                    raise _no('authoritative device domain changed after admission')
                self._identity=identity
                finite=[(cap,amount) for amount,cap in zip(current,limits) if cap is not None]
                return DeviceMemorySnapshot(member,self.device_uuid,region,min(cap for cap,_ in finite),
                                            current[-1],min(cap-amount for cap,amount in finite))
