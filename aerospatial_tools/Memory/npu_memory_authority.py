"""Read-only diagnostics for the QNN/HTP allocation admission boundary."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys

from aerospatial_tools.cgroup_budget import _PROC_LIMIT, _bounded, _candidate_mounts, _open_group
from aerospatial_tools.process_memory import HardResourceLimitUnavailable


_SYS=Path('/sys')
_CGROUP='/sys/fs/cgroup'
# Linux FastRPC names for the compute-DSP domain (not the audio/sensor domains).
_TRANSPORTS=('fastrpc-cdsp','fastrpc-cdsp-secure','fastrpc-cdsp1','fastrpc-cdsp1-secure')
_DENIAL='NPU allocation authority unavailable for the QNN/HTP allocator'


def _sysfs_device(mounts):
    matching=[]
    for line in mounts.splitlines():
        left,sep,right=line.partition(b' - ')
        columns=left.split()
        if (sep and right.startswith(b'sysfs ') and len(columns)>=6
                and columns[3:5]==[b'/',b'/sys']):
            numbers=columns[2].split(b':')
            if len(numbers)!=2 or any(re.fullmatch(rb'[0-9]{1,8}',n) is None for n in numbers):
                return None
            matching.append(os.makedev(*map(int,numbers)))
    if len(matching)!=1 or _SYS.stat().st_dev!=matching[0]:
        return None
    return matching[0]


def _linux_qnn_transport(mounts):
    """Corroborate visible character-device and kernel sysfs metadata without opening it."""
    try:
        device=_sysfs_device(mounts)
    except (OSError,ValueError):
        return 'sysfs-unavailable'
    if device is None:
        return 'sysfs-unavailable'
    inaccessible=False
    for name in _TRANSPORTS:
        try:
            node=(Path('/dev')/name).lstat()
            if not stat.S_ISCHR(node.st_mode):
                inaccessible=True
                continue
            kernel=(_SYS/'dev'/'char'/f'{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}').resolve(strict=True)
            registered=(_SYS/'class'/'misc'/name).resolve(strict=True)
            if kernel!=registered or not kernel.is_relative_to(_SYS/'devices') or kernel.stat().st_dev!=device:
                inaccessible=True
                continue
            # The kernel registers FastRPC as a misc device. On some
            # kernels it lives under devices/virtual and has no driver link.
            # Corroborate the registered kernel numbers and name instead;
            # this is transport evidence, not allocator/device authority.
            event=_bounded(kernel/'uevent',4096).splitlines()
            expected=(f'MAJOR={os.major(node.st_rdev)}',f'MINOR={os.minor(node.st_rdev)}',
                      f'DEVNAME={name}')
            if all(record.encode('ascii') in event for record in expected):
                return 'kernel-fastrpc-compute-transport-visible'
            inaccessible=True
        except FileNotFoundError:
            continue
        except (OSError,RuntimeError,ValueError):
            inaccessible=True
    return 'unverified-transport' if inaccessible else 'not-detected'


def _linux_dmem_controller(mounts):
    """Check controller visibility only; no NPU region name is accepted as authority."""
    homes=[dev for mount,dev in _candidate_mounts(mounts) if mount==_CGROUP]
    if len(homes)!=1:
        return 'unavailable'
    try:
        fd=_open_group(_CGROUP,'/',homes[0])
        try:
            controllers=_bounded('cgroup.controllers',4096,fd).split()
        finally:
            os.close(fd)
    except (OSError,ValueError):
        return 'unavailable'
    return 'visible-not-an-npu-authority' if b'dmem' in controllers else 'not-enabled'


def inspect_npu_memory_authority(maximum_bytes):
    """Return stable diagnostics without querying ORT or executing vendor code."""
    if type(maximum_bytes) is not int or not 0<maximum_bytes<=8*1024**3:
        raise ValueError('NPU allocation policy requires a positive bounded byte amount')
    transport='not-inspectable-on-this-platform'
    controller='not-inspectable-on-this-platform'
    if sys.platform.startswith('linux'):
        try:
            mounts=_bounded('/proc/self/mountinfo',_PROC_LIMIT)
        except OSError:
            mounts=b''
        transport=_linux_qnn_transport(mounts)
        controller=_linux_dmem_controller(mounts)
    return dict(schema='aerospatial.npu-memory-authority/1',provider='QNNExecutionProvider',
                allocator='Qualcomm-HTP',platform=sys.platform,requested_maximum_bytes=maximum_bytes,
                observed_transport=transport,kernel_device_memory_controller=controller,
                allocation_authority=False,effective_device_limit_bytes=None,provider_loaded=False,
                reason='qnn-htp-has-no-verified-allocation-bound-interface')


def require_npu_memory_authority(maximum_bytes):
    # The public provider SDK does not currently give this application a
    # trustworthy scoped, enforceable readback for all allocations. Fail
    # closed even if vendor transport, an unrelated dmem region or a headroom
    # setting is present. Do not load vendor code to test for authority.
    inspect_npu_memory_authority(maximum_bytes)
    raise HardResourceLimitUnavailable(_DENIAL)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--maximum-bytes',required=True,type=int)
    args=parser.parse_args()
    try:
        report=inspect_npu_memory_authority(args.maximum_bytes)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report,sort_keys=True,allow_nan=False))
    return 0 if report['allocation_authority'] else 2


if __name__=='__main__':
    raise SystemExit(main())
