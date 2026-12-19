"""Fresh Windows SDK loader policy, tested independently of installing a toolchain."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location('pe_contract',ROOT/'Scripts'/'Distribution'/'sdk-pe-contract.py')
PE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PE)


class SDKWindowsDependencies(unittest.TestCase):
    def test_only_windows_system_dependencies_are_permitted(self):
        self.assertEqual(PE.require_system_dependencies(['KERNEL32.dll','bcrypt.dll','ADVAPI32.DLL']),
                         ['advapi32.dll','bcrypt.dll','kernel32.dll'])
        for name in ('MSVCP140.dll','VCRUNTIME140_1.dll','api-ms-win-crt-runtime-l1-1-0.dll',
                     'libstdc++-6.dll','ucrtbase.dll','unexpected-debug-runtime.dll'):
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'external Windows SDK dependency'):
                PE.require_system_dependencies(['KERNEL32.dll',name])

    def test_empty_missing_and_duplicate_dependency_metadata_is_rejected(self):
        for names in ([], ['KERNEL32.dll','Kernel32.DLL']):
            with self.assertRaisesRegex(ValueError,'Windows SDK dependency metadata'):
                PE.require_system_dependencies(names)
