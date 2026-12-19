"""The compatibility matrix must select only canonical installed SDK artifacts."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

SCRIPT=Path(__file__).resolve().parents[2]/'Scripts'/'qualify-sdk-abi.py'
spec=importlib.util.spec_from_file_location('sdk_qualification',SCRIPT)
sdk=importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdk)


class SDKInstallLayoutTests(unittest.TestCase):
    def test_platform_names_and_missing_distribution(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            for platform,relative in [('Linux','lib/libaerospatial_sdk.so'),
                                      ('Darwin','lib/libaerospatial_sdk.dylib'),
                                      ('Windows','bin/aerospatial_sdk.dll')]:
                with self.subTest(platform=platform):
                    with self.assertRaisesRegex(ValueError,'installed SDK'):
                        sdk.installed_artifact(root,system=platform)
                    path=root/relative
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(b'layout fixture, not an executable')
                    self.assertEqual(sdk.installed_artifact(root,system=platform),path.resolve(strict=True))
            with self.assertRaisesRegex(ValueError,'unsupported'):
                sdk.installed_artifact(root,system='Other')

    def test_version_alias_resolves_inside_installation_but_cannot_escape(self):
        with TemporaryDirectory() as work:
            root=Path(work)/'sdk'
            (root/'lib').mkdir(parents=True)
            resolved=root/'lib/libaerospatial_sdk.so.1.5.0'
            resolved.write_bytes(b'layout fixture, not an executable')
            alias=root/'lib/libaerospatial_sdk.so'
            alias.symlink_to(resolved.name)
            self.assertEqual(sdk.installed_artifact(root,system='Linux'),resolved.resolve(strict=True))
            outside=Path(work)/'outside'
            outside.write_bytes(b'not declared')
            alias.unlink()
            alias.symlink_to(outside)
            with self.assertRaisesRegex(ValueError,'outside'):
                sdk.installed_artifact(root,system='Linux')
