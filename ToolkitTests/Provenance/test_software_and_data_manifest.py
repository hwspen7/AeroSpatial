import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / 'Scripts/Distribution/check-software-and-data-manifest.py'


class OriginInventoryTests(unittest.TestCase):
    def test_executable_repository_inventory(self):
        result = subprocess.run([sys.executable, str(GATE)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['platform_count'], 4)
        self.assertGreaterEqual(report['asset_count'], 12)
        self.assertEqual(report['binary_evidence'], [])

    def load(self):
        spec = importlib.util.spec_from_file_location('origin_check', GATE)
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        return gate, gate.load_manifest(ROOT)

    def test_workflow_inputs_include_hash_only_install_and_toolchain_fetch(self):
        gate, _ = self.load()
        commands = [
            "python -m pip --no-cache-dir install --require-hashes -r runtime.lock",
            'swift Scripts/Dependencies/fetch-runtime.swift "$url" "$archive"',
            'sudo apt-get install -y ffmpeg',
            'brew install ffmpeg@8',
            'choco install ffmpeg --version=7.1.1 --yes --no-progress',
            'python Scripts/Distribution/build-visual-sdk.py "$archive"',
            'python Scripts/Distribution/qualify-visual-sdk.py "$archive" --expected-revision "$sha"',
        ]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            relative = ".github/workflows/test.yml"
            file = root / relative
            file.parent.mkdir(parents=True)
            file.write_text("\n".join(commands), encoding="utf-8")
            self.assertEqual(gate.sources(root, [relative]), [[relative, item] for item in sorted(commands)])

    def test_release_floor_reads_dependency_arrays_without_treating_authors_as_dependencies(self):
        gate, inventory = self.load()
        gate.tomllib = None
        self.assertEqual(gate.python_inputs(ROOT), inventory['python_inputs'])

    def test_license_cannot_be_inferred_for_external_data_or_models(self):
        gate, inventory = self.load()
        for identity in ('euroc-asl', 'scene-detector', 'host-supplied-onnx', 'device-field-evidence'):
            changed = copy.deepcopy(inventory)
            changed['external_assets'][identity]['redistribution'] = 'sdk-bundled'
            with self.subTest(identity=identity), self.assertRaisesRegex(ValueError, 'external asset'):
                gate.verify(ROOT, changed)

    def test_rejects_missing_dependency_drift_and_asset_digest(self):
        gate, inventory = self.load()
        edits = [
            ('Python input', lambda data: data['python_inputs'].pop('mapping')),
            ('workflow input', lambda data: data['workflow_inputs'].pop()),
            ('asset coverage', lambda data: data['repository_assets'].pop('Fixtures/models.json')),
            ('asset digest', lambda data: data['repository_assets']['Fixtures/models.json'].update(sha256='0'*64)),
            ('platform contract', lambda data: data['platforms'].pop('windows-x86_64')),
        ]
        for expected, edit in edits:
            with self.subTest(expected=expected):
                changed = copy.deepcopy(inventory)
                edit(changed)
                with self.assertRaisesRegex(ValueError, expected):
                    gate.verify(ROOT, changed)

    def test_native_import_policy_rejects_unknown_and_ambiguous_components(self):
        gate, inventory = self.load()
        self.assertEqual(gate.classify(inventory, 'linux-x86_64', ['libc.so.6', 'libgcc_s.so.1']),
                         {'libc.so.6': 'glibc', 'libgcc_s.so.1': 'gcc-loader-runtime'})
        self.assertEqual(gate.classify(inventory, 'windows-x86_64', ['KERNEL32.dll', 'VCRUNTIME140_1.dll']),
                         {'kernel32.dll': 'win-system', 'vcruntime140_1.dll': 'vc-redist'})
        self.assertEqual(gate.classify(inventory, 'darwin-arm64', ['/usr/lib/libSystem.B.dylib']),
                         {'/usr/lib/libSystem.B.dylib': 'darwin-runtime'})
        with self.assertRaisesRegex(ValueError, 'unregistered dynamic dependency'):
            gate.classify(inventory, 'linux-x86_64', ['libstdc++.so.6'])
        inventory['platforms']['linux-x86_64']['import_rules']['glibc'].append(r'libgcc_s\.so\.1')
        with self.assertRaisesRegex(ValueError, 'unregistered dynamic dependency'):
            gate.classify(inventory, 'linux-x86_64', ['libgcc_s.so.1'])

    def test_install_inventory_rejects_unregistered_packages(self):
        gate, _ = self.load()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prefix, build = root/'installed', root/'build'
            native = prefix/'lib/libaerospatial_sdk.so.1'
            native.parent.mkdir(parents=True)
            native.write_bytes(b'payload-boundary-test')
            (prefix/'aerospatial').mkdir()
            build.mkdir()
            manifest = build/'install_manifest.txt'
            manifest.write_text(str(native)+'\n')
            self.assertEqual(set(gate.install_members(prefix, build, {})), {'lib/libaerospatial_sdk.so.1'})
            supplied = prefix/'aerospatial/customer-provided.onnx'
            supplied.write_bytes(b'not-a-model')
            with self.assertRaisesRegex(ValueError, 'unexpected or absent SDK install payload'):
                gate.install_members(prefix, build, {})
            manifest.write_text(str(native)+'\n'+str(supplied)+'\n')
            with self.assertRaisesRegex(ValueError, 'unapproved CMake SDK install member'):
                gate.install_members(prefix, build, {})
