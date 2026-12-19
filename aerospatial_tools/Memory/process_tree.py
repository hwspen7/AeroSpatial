"""Strict host process-tree budgets enforced by operating-system controllers."""

import argparse
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import shutil
import sys
from time import monotonic, sleep

from aerospatial_tools.process_memory import HardResourceLimitUnavailable


def _limit(limit_bytes):
    if type(limit_bytes) is not int or not 0 < limit_bytes < 2**63:
        raise ValueError('require a finite positive process-tree memory ceiling')
    return limit_bytes


def linux_tree_snapshot(group, limit_bytes):
    """Inspect the named, supervisor-owned kernel domain from inside it."""
    from aerospatial_tools.cgroup_budget import KernelMemoryDomain

    domain = KernelMemoryDomain(group, _limit(limit_bytes))
    snapshot, peak = domain.tree_snapshot()
    return dict(asdict(snapshot), peak_bytes=peak, allocation_authority=True)


def windows_tree(limit_bytes):
    """Create a new unnamed job with no breakaway or inherited control handle."""
    _limit(limit_bytes)
    if sys.platform != 'win32':
        raise HardResourceLimitUnavailable('Windows Job Object unavailable on this platform')
    try:
        from aerospatial_tools.Memory.windows_tree import WindowsProcessTree
        return WindowsProcessTree(limit_bytes)
    except OSError as error:
        raise HardResourceLimitUnavailable('Windows Job Object memory limit not established') from error


def _command(args):
    if (not isinstance(args,(list,tuple)) or not args
            or any(not isinstance(value,str) or '\x00' in value for value in args)):
        raise ValueError('require an executable and argument vector')
    found=shutil.which(args[0])
    if not found or not Path(found).is_file():
        raise ValueError('workload executable was not found')
    return [str(Path(found).resolve()),*args[1:]]


def _wait(tree, root, timeout):
    if timeout is not None and (not math.isfinite(timeout) or timeout <= 0):
        raise ValueError('require finite positive job wait duration')
    horizon=None if timeout is None else monotonic()+timeout
    while True:
        snapshot=tree.snapshot()
        if snapshot['active_processes']==0:
            return root.exit_code(), snapshot
        if horizon is not None and monotonic()>=horizon:
            raise TimeoutError('strict process-tree job timed out')
        sleep(.01)


def run_windows_tree(arguments, limit_bytes, *, timeout=None):
    """Run and wait for all inherited workers in one finite charged job."""
    with windows_tree(limit_bytes) as tree, tree.start(_command(arguments)) as root:
        return _wait(tree,root,timeout)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-bytes',required=True,type=int)
    parser.add_argument('--linux-group')
    parser.add_argument('--inspect',action='store_true',help='report live Linux group authority without launching')
    parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args(argv)
    try:
        if args.linux_group is not None and sys.platform.startswith('linux'):
            snapshot=linux_tree_snapshot(args.linux_group,args.max_bytes)
            if args.inspect and not args.command:
                print(json.dumps(snapshot,sort_keys=True))
                return 0
            if args.inspect:
                raise ValueError('inspection and execution are mutually exclusive')
            cmd=_command(args.command)
            # The OS supervisor, not a transient Python wrapper, owns
            # lifetime, cleanup, and OOM handling for the entire cgroup.
            os.execv(cmd[0],cmd)
        if sys.platform=='win32' and args.linux_group is None and not args.inspect:
            code, snapshot=run_windows_tree(args.command,args.max_bytes)
            print(json.dumps(snapshot,sort_keys=True),file=sys.stderr)
            return code
        raise HardResourceLimitUnavailable('no supported authoritative controller selected')
    except (ValueError,OSError) as error:
        parser.exit(2,f'strict process-tree authority: {error}\n')


if __name__=='__main__':
    raise SystemExit(main())
