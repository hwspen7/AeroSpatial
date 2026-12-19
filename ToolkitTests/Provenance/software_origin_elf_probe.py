"""Explicit Linux provenance integration test; requires real GCC and readelf."""

from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SoftwareOriginELFProbe(unittest.TestCase):
    def test_inspects_real_elf_and_refuses_unlisted_dynamic_library(self):
        gate = runpy.run_path(str(ROOT/'Scripts/Distribution/check-software-and-data-manifest.py'))
        inventory = gate['load_manifest'](ROOT)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'probe.c').write_text('#include <stdio.h>\nint f(void){return puts("test");}\n')
            library = root/'proof.so'
            subprocess.run(['gcc','-shared','-fPIC',str(root/'probe.c'),'-o',str(library)], check=True)
            observed = gate['dependencies'](library, 'linux-x86_64')
            self.assertEqual(observed, ['libc.so.6'])
            self.assertEqual(gate['classify'](inventory, 'linux-x86_64', observed), {'libc.so.6': 'glibc'})
            (root/'origin.c').write_text('int origin(void){return 0;}\n')
            subprocess.run(['gcc','-shared','-fPIC',str(root/'origin.c'),'-o',str(root/'liborigin.so')], check=True)
            subprocess.run(['gcc','-shared','-fPIC',str(root/'probe.c'),'-L'+temp,
                            '-Wl,--no-as-needed','-lorigin','-o',str(library)], check=True)
            observed = gate['dependencies'](library, 'linux-x86_64')
            self.assertIn('liborigin.so', observed)
            with self.assertRaisesRegex(ValueError, 'unregistered dynamic dependency: liborigin.so'):
                gate['classify'](inventory, 'linux-x86_64', observed)
