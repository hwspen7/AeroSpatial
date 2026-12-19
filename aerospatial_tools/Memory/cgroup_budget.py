"""Verify a supervisor-provisioned Linux cgroup memory limit without changing it."""
import argparse
from dataclasses import asdict, dataclass
import json
import os
import re
import stat
import sys

from aerospatial_tools.process_memory import HardResourceLimitUnavailable


_PROC_LIMIT=2*1024**2
_GROUP=re.compile(r'/(?:[A-Za-z0-9_.:@-]+(?:/[A-Za-z0-9_.:@-]+)*)?\Z')
_MOUNT=re.compile(r'/(?:[A-Za-z0-9_.:@-]+(?:/[A-Za-z0-9_.:@-]+)*)?\Z')


def _fail(message):
    return HardResourceLimitUnavailable('kernel memory domain: '+message)


def _require_unprivileged_tree(status,euid):
    privileges={}
    for row in status.splitlines():
        name,separator,value=row.partition(b':')
        if separator and name in (b'CapEff',b'CapPrm'):
            if name in privileges:
                raise _fail('unprivileged workload has ambiguous Linux capability status')
            privileges[name]=value.strip()
    if (euid==0 or set(privileges)!={b'CapEff',b'CapPrm'}
            or any(re.fullmatch(rb'0{1,32}',mask) is None for mask in privileges.values())):
        raise _fail('unprivileged workload without effective or permitted capabilities required')


def _path(value,pattern):
    return (type(value) is str and pattern.fullmatch(value) is not None
            and not any(part in ('.','..') for part in value.split('/')))


def _bounded(path,limit,fd=None):
    flags=os.O_RDONLY|getattr(os,'O_CLOEXEC',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)
    with os.fdopen(os.open(path,flags,dir_fd=fd),'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise _fail('control is not a regular kernel interface')
        raw=stream.read(limit+1)
    if len(raw)>limit:
        raise _fail('control data exceeds bounded read')
    return raw


def _membership(raw):
    entries=[row[3:] for row in raw.splitlines() if row.startswith(b'0::')]
    if len(entries)!=1:
        raise _fail('ambiguous or absent unified process membership')
    value=entries[0].decode('ascii',errors='replace')
    if not _path(value,_GROUP):
        raise _fail('unsupported unified membership path')
    return value


def _candidate_mounts(raw):
    """Use only mounts exposing hierarchy root; never guess a namespace offset."""
    if not hasattr(os,'makedev'):
        return []
    result=[]
    for line in raw.splitlines():
        before,sep,after=line.partition(b' - ')
        tokens=before.split()
        if (not sep or len(tokens)<6 or not after.startswith(b'cgroup2 ')
                or tokens[3]!=b'/'):
            continue
        mount=tokens[4].decode('ascii',errors='replace')
        dev=tokens[2].split(b':')
        if not _path(mount,_MOUNT) or not all(re.fullmatch(rb'[0-9]{1,8}',num) for num in dev) or len(dev)!=2:
            continue
        result.append((mount,os.makedev(*map(int,dev))))
    return result


def _open_group(mount,group,device):
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    fd=os.open('/',flags)
    try:
        # Walk with openat and no symlinks: an ordinary path that merely uses
        # the cgroup file names cannot replace the registered kernel mount.
        for part in filter(None,mount.split('/')):
            following=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=following
        if os.fstat(fd).st_dev!=device:
            raise _fail('mount device identity changed')
        for part in filter(None,group.split('/')):
            following=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=following
            if os.fstat(fd).st_dev!=device:
                raise _fail('unexpected filesystem within the cgroup hierarchy')
        return os.dup(fd)
    finally:
        os.close(fd)


def _count(raw,name):
    value=raw.strip()
    if re.fullmatch(rb'0|[1-9][0-9]{0,18}',value) is None or int(value)>=2**63:
        raise _fail(f'{name} is unbounded or invalid')
    return int(value)


@dataclass(frozen=True)
class KernelMemorySnapshot:
    group: str
    memory_limit_bytes: int
    swap_limit_bytes: int
    current_bytes: int
    oom_group: int
    charged_scope: str='linux-cgroup-v2-host-memory'


class KernelMemoryDomain:
    """Read back the actual named cgroup at each admission/publication boundary."""
    def __init__(self, group, ceiling_bytes):
        if (not _path(group,_GROUP) or group=='/' or len(group)>1024
                or type(ceiling_bytes) is not int or not 0<ceiling_bytes<2**63):
            raise ValueError('require an explicitly named non-root job and finite memory policy')
        self.group,self.ceiling=group,ceiling_bytes
        self._anchor=None

    @property
    def memory_limit_bytes(self):
        return self._anchor[2]

    def check(self):
        return self._inspect()

    def tree_snapshot(self):
        """A separately enforced tree policy; reject a delegable workload."""
        return self._inspect(strict_tree=True)

    def _inspect(self, strict_tree=False):
        if not sys.platform.startswith('linux'):
            raise _fail('verification requires Linux')
        try:
            if strict_tree:
                _require_unprivileged_tree(_bounded('/proc/self/status',65536),os.geteuid())
            member=_membership(_bounded('/proc/self/cgroup',65536))
            mounts=_candidate_mounts(_bounded('/proc/self/mountinfo',_PROC_LIMIT))
        except HardResourceLimitUnavailable:
            raise
        except OSError as exc:
            raise _fail('cannot inspect process namespace') from exc
        if member!=self.group or not mounts:
            raise _fail('named job is not backed by the current mounted cgroup')
        choices={}
        for mount,device in mounts:
            try:
                fd=_open_group(mount,member,device)
            except OSError:
                continue
            try:
                info=os.fstat(fd)
                key=(info.st_dev,info.st_ino)
                if key in choices:
                    continue
                if strict_tree:
                    self._immutable_tree(mount, member, device, fd)
                first=self._limits(fd)
                current=_count(_bounded('memory.current',64,fd),'memory.current')
                peak=_count(_bounded('memory.peak',64,fd),'memory.peak') if strict_tree else None
                second=self._limits(fd)
                members=_bounded('cgroup.procs',65536,fd).splitlines()
                if str(os.getpid()).encode() not in members or first!=second:
                    raise _fail('membership or configured limit changed during verification')
                choices[key]=(*first,current,peak)
            except HardResourceLimitUnavailable:
                raise
            except OSError as exc:
                raise _fail('kernel memory interface is inaccessible') from exc
            finally:
                os.close(fd)
        try:
            unchanged=_membership(_bounded('/proc/self/cgroup',65536))==member
        except HardResourceLimitUnavailable:
            raise
        except OSError as exc:
            raise _fail('cannot reconfirm process membership') from exc
        if len(choices)!=1 or not unchanged:
            raise _fail('kernel group identity could not be verified uniquely')
        key,(maximum,swap,oom,current,peak)=next(iter(choices.items()))
        identity=(*key,maximum,swap,oom)
        if self._anchor is not None and identity!=self._anchor:
            raise _fail('kernel job identity or limit changed after admission')
        self._anchor=identity
        if current>maximum:
            raise _fail('transient kernel usage above limit; refusing admission')
        snapshot=KernelMemorySnapshot(member,maximum,swap,current,oom)
        if strict_tree:
            if peak < current:
                raise _fail('kernel peak contradicts kernel memory charge')
            return snapshot,peak
        return snapshot

    @staticmethod
    def _immutable_tree(mount,group,device,fd):
        # Test effective permission of the actual workload on the pinned
        # kernel hierarchy, not file-owner flags or a separate demo directory.
        # A writable ancestor migration file can move a worker out of the cap.
        for control in ('.','memory.max','memory.swap.max','memory.oom.group',
                        'memory.peak','cgroup.procs','cgroup.threads','cgroup.subtree_control'):
            if os.access(control,os.W_OK,dir_fd=fd,effective_ids=True):
                raise _fail('workload can change the group policy or membership')
        parts=group.split('/')[1:]
        for depth in range(len(parts)):
            ancestor='/'+'/'.join(parts[:depth])
            ancestor_fd=_open_group(mount,ancestor,device)
            try:
                if any(os.access(control,os.W_OK,dir_fd=ancestor_fd,effective_ids=True)
                       for control in ('.','cgroup.procs','cgroup.threads','cgroup.subtree_control')):
                    raise _fail('workload can modify ancestor cgroup policy or membership')
            finally:
                os.close(ancestor_fd)

    def _limits(self,fd):
        # memory.high is advisory; it must not be accepted as a hard limit.
        if _bounded('cgroup.type',64,fd).strip()!=b'domain':
            raise _fail('require a domain cgroup, not a threaded subtree')
        maximum=_count(_bounded('memory.max',64,fd),'memory.max')
        swap=_count(_bounded('memory.swap.max',64,fd),'memory.swap.max')
        oom=_count(_bounded('memory.oom.group',64,fd),'memory.oom.group')
        if not 0<maximum<=self.ceiling or swap!=0 or oom!=1:
            raise _fail('configured memory ceiling, zero swap or grouped OOM policy is not in force')
        return maximum,swap,oom


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('group',help='full kernel membership path of the isolated job')
    parser.add_argument('--max-mib',type=int,required=True)
    args=parser.parse_args()
    try:
        if not 1<=args.max_mib<=2**30:
            raise ValueError('provide a positive bounded MiB limit')
        observed=KernelMemoryDomain(args.group,args.max_mib*1024**2).check()
        print(json.dumps(asdict(observed),allow_nan=False))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
