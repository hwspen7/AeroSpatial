"""A strict process-tree contract, not a renamed local RSS check."""

import contextlib
import os
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.Memory.process_tree import main, windows_tree, linux_tree_snapshot, run_windows_tree
from aerospatial_tools.process_memory import HardResourceLimitUnavailable


class ProcessTreeBudgetTests(unittest.TestCase):
    def test_invalid_limit_is_never_translated_into_unbounded(self):
        for value in (0, True, -1, 2**63):
            with self.assertRaises(ValueError):
                linux_tree_snapshot('/aero-test', value)
            with self.assertRaises(ValueError):
                windows_tree(value)

    def test_strict_tree_refuses_privilege_and_invalid_kernel_status(self):
        from aerospatial_tools.cgroup_budget import _require_unprivileged_tree

        valid=b'Name:\tpython\nCapEff:\t0000000000000000\nCapPrm:\t0000000000000000\n'
        _require_unprivileged_tree(valid,1000)
        for invalid,euid in (
            (valid,0),
            (valid.replace(b'CapEff:\t0000000000000000',b'CapEff:\t0000000000200000'),1000),
            (valid.replace(b'CapPrm:\t0000000000000000',b'CapPrm:\t0000000000200000'),1000),
            (valid+ b'CapPrm:\t0000000000000000\n',1000),
            (valid.partition(b'CapPrm')[0],1000),
            (valid.replace(b'CapEff:\t0000000000000000',b'CapEff:\t00000oops0000000'),1000),
        ):
            with self.assertRaisesRegex(HardResourceLimitUnavailable,'unprivileged'):
                _require_unprivileged_tree(invalid,euid)

    def test_forged_kernel_directory_cannot_authorize_a_command(self):
        with TemporaryDirectory(prefix='aero-scope-') as workspace:
            root = Path(workspace)
            for name, value in (
                ('memory.max', str(1 << 30)), ('memory.swap.max', '0'),
                ('memory.oom.group', '1'), ('memory.peak', '1024'),
                ('memory.current', '1024'), ('cgroup.procs', str(os.getpid())),
                ('cgroup.type', 'domain'),
            ):
                (root / name).write_text(value)
            marker = root / 'ran'
            # Explicitly select Linux even on Windows: never reinterpret failed
            # Linux proof as an invitation to start a different authority.
            child = subprocess.run(
                [sys.executable, '-m', 'aerospatial_tools.Memory.process_tree',
                 '--linux-group', str(root), '--max-bytes', str(1 << 30),
                 sys.executable, '-c', f'from pathlib import Path; Path({str(marker)!r}).touch()'],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(child.returncode, 2, child.stderr)
            self.assertIn('strict process-tree authority', child.stderr)
            self.assertFalse(marker.exists())

    def test_no_platform_fallback_without_authority(self):
        if sys.platform == 'win32':
            with self.assertRaises(HardResourceLimitUnavailable):
                linux_tree_snapshot('/system.slice/fixture', 1 << 30)
            return
        with self.assertRaises(HardResourceLimitUnavailable):
            windows_tree(1 << 30)
        with self.assertRaises(SystemExit) as error, contextlib.redirect_stderr(io.StringIO()):
            main(['--max-bytes', str(1 << 30), sys.executable, '-c', 'raise Exception("must not run")'])
        self.assertEqual(error.exception.code, 2)

    def test_real_workloads_are_independent_concurrent_and_reopen(self):
        from aerospatial_tools.Validation.process_tree_qualification import _read, _workers

        with TemporaryDirectory() as temporary:
            root=Path(temporary)
            _workers(root,None,rehearsal=True)
            verified=_read(root/'workers.json')
        self.assertEqual(len({row['pid'] for row in verified.values()}),3)
        self.assertEqual(verified['decode']['proof'],{'frames':3})
        self.assertEqual(verified['inference']['proof'],{'real_cpu_onnx':True})
        self.assertEqual(verified['map']['proof'],{'reopened_poses':1})

    def test_failed_workload_emits_no_admitted_marker(self):
        from aerospatial_tools.Validation.process_tree_qualification import _read

        with TemporaryDirectory() as temporary:
            corrupt=Path(temporary)/'invalid.json'
            corrupt.write_bytes(b'{\xff')
            with self.assertRaises(ValueError):
                _read(corrupt)
            self.assertFalse((Path(temporary)/'workers.json').exists())

    def test_windows_rejected_reservation_peak_is_not_successful_commit(self):
        from aerospatial_tools.Validation.process_tree_qualification import (
            _CAP, _PRESSURE, _validate_windows_denial,
        )

        # Reproduce the Windows accounting shape without pretending to
        # reproduce a kernel allocation in this portable negative test.
        held={'memory_limit_bytes':_CAP,'active_processes':4,
              'peak_bytes':700<<20,'current_commit_bytes':700<<20}
        denied=dict(held,peak_bytes=1212<<20,current_commit_bytes=701<<20)
        refusal=dict(pid=47,winerror=1455,bytes=_PRESSURE)
        _validate_windows_denial(held,denied,refusal,47,47,False)
        for wrong,native_pid,marker in (
            (dict(denied,current_commit_bytes=_CAP+4096),47,False),
            (dict(denied,memory_limit_bytes=_CAP+4096),47,False),
            (dict(denied,active_processes=3),47,False),
            (dict(denied,current_commit_bytes=_CAP-_PRESSURE),47,False),
            (denied,48,False),
            (denied,47,True),
        ):
            with self.assertRaises(ValueError):
                _validate_windows_denial(held,wrong,refusal,47,native_pid,marker)
        with self.assertRaises(ValueError):
            _validate_windows_denial(held,denied,dict(refusal,winerror=1),47,47,False)

    def test_windows_timeout_kills_grandchild_and_authority_is_queryable(self):
        if sys.platform!='win32':
            with self.assertRaises(HardResourceLimitUnavailable):
                run_windows_tree([sys.executable,'-c','raise AssertionError'],1 << 30,timeout=.1)
            return
        with TemporaryDirectory() as temporary:
            folder=Path(temporary)
            ready=folder/'grandchild-executed'
            late=folder/'grandchild-escaped'
            grandchild=(f'from pathlib import Path; import time; '
                        f'Path({str(ready)!r}).touch(); time.sleep(2); Path({str(late)!r}).touch()')
            parent=f'import subprocess,sys; subprocess.Popen([sys.executable,"-c",{grandchild!r}])'
            # Native job must wait for the still-running child even though the
            # job root exits immediately. A kill of just the root won't pass.
            with self.assertRaises(TimeoutError):
                run_windows_tree([sys.executable,'-c',parent],1 << 30,timeout=1.25)
            self.assertTrue(ready.is_file(),'descendant did not enter before timeout')
            import time
            time.sleep(1.2)
            self.assertFalse(late.exists(),'grandchild outlived closed job')
            code,snapshot=run_windows_tree([sys.executable,'-c','pass'],1 << 30,timeout=5)
            self.assertEqual(code,0)
            self.assertEqual(snapshot['active_processes'],0)
            self.assertEqual(snapshot['memory_limit_bytes'],1 << 30)
            self.assertGreater(snapshot['peak_bytes'],0)
