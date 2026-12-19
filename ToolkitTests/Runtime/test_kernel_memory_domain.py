"""Kernel memory controller evidence is never replaced by a local lookalike."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.cgroup_budget import KernelMemoryDomain, _candidate_mounts, _membership
from aerospatial_tools.process_memory import HardResourceLimitUnavailable, ResourceBudget


class KernelMemoryDomainTests(unittest.TestCase):
    def test_parse_unified_membership_and_reject_ambiguous_or_escaped_mounts(self):
        self.assertEqual(_membership(b'7:freezer:/\n0::/isolated/workload.scope\n'),'/isolated/workload.scope')
        for contents in (b'2:memory:/x\n', b'0::/a\n0::/b\n', b'0::/outer/../inner\n'):
            with self.assertRaises(HardResourceLimitUnavailable):
                _membership(contents)
        lines=(b'123 12 0:19 / /sys/fs/cgroup ro,nosuid - cgroup2 cgroup ro\n'
               b'124 12 0:20 /rootless /temporary ro - cgroup2 cgroup ro\n'
               b'125 12 0:23 / /alias\\040name ro - cgroup2 cgroup ro\n'
               b'126 12 8:21 / /fake rw - tmpfs tmpfs rw\n')
        self.assertEqual(_candidate_mounts(lines),[('/sys/fs/cgroup',os.makedev(0,19))] if hasattr(os,'makedev') else [])

    def test_real_process_cannot_attest_fake_named_group_or_plain_files(self):
        with TemporaryDirectory() as directory:
            fake=Path(directory)
            for name,value in (('memory.max','1048576'),('memory.swap.max','0'),('memory.current','0'),
                               ('memory.oom.group','1'),('cgroup.procs',str(os.getpid()))):
                (fake/name).write_text(value)
            group = str(fake) if os.name != "nt" else "/" + fake.name
            if os.name == "nt":
                with self.assertRaises(ValueError):
                    KernelMemoryDomain(str(fake),1 << 20)
            with self.assertRaises(HardResourceLimitUnavailable):
                KernelMemoryDomain(group,1 << 20).check()
            with self.assertRaises(HardResourceLimitUnavailable):
                ResourceBudget(1024,hard_group_path=group,hard_group_memory_bytes=1 << 20)
            refusal=subprocess.run([sys.executable,'-m','aerospatial_tools.cgroup_budget',group,'--max-mib','1'],
                                   capture_output=True,text=True,timeout=12)
            self.assertEqual((refusal.returncode,refusal.stdout),(2,''))
            self.assertIn('kernel memory domain',refusal.stderr)
        with self.assertRaises(ValueError):
            KernelMemoryDomain('/',1 << 20)

    def test_real_current_group_or_explicit_unavailable_reason(self):
        expected=os.environ.get('AEROSPATIAL_TEST_CGROUP')
        if expected:
            # Set only when the external test supervisor provisions finite
            # limits and places this actual interpreter in a test group.
            ceiling=int(os.environ['AEROSPATIAL_TEST_CGROUP_CAP_BYTES'])
            marker=KernelMemoryDomain(expected,ceiling).check()
            self.assertEqual(marker.group,expected)
            self.assertEqual(marker.swap_limit_bytes,0)
            self.assertLessEqual(marker.memory_limit_bytes,ceiling)
            budget=ResourceBudget(1024,hard_group_path=expected,hard_group_memory_bytes=ceiling)
            self.assertTrue(budget.hard_group_bound)
            with budget.reserve('decode',host_bytes=10):
                self.assertGreaterEqual(budget.check_host(),0)
        else:
            with self.assertRaises(HardResourceLimitUnavailable):
                KernelMemoryDomain('/nonprovisioned-workload.scope',16 << 20).check()
