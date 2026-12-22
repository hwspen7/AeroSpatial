import hashlib
import io
import json
from pathlib import Path
import struct
import tarfile
import tempfile
import unittest

from aerospatial_tools.Distribution import sdk_supported_targets as gate


LEGACY = "1" * 40
CURRENT = "2" * 40
TARGETS = {
    "ubuntu-22.04": ("Linux", "x86_64", "lib/libaerospatial_sdk.so"),
    "windows-latest": ("Windows", "x86_64", "bin/aerospatial_sdk.dll"),
    "macos-latest": ("Darwin", "arm64", "lib/libaerospatial_sdk.dylib"),
}


def image(system, *, wrong=False):
    if system == "Linux":
        ident = b"\x7fELF\x02\x01\x01" + bytes(9)
        return ident + struct.pack("<HHIQQQIHHHHHH", 3, 183 if wrong else 62, 1,
                                   0, 0, 0, 0, 64, 0, 0, 0, 0, 0)
    if system == "Darwin":
        return struct.pack("<8I", 0xFEEDFACF, 0x1000007 if wrong else 0x100000C, 0, 6,
                           1, 24, 0, 0) + struct.pack("<6I", 0x32, 24, 1, 27<<16, 0, 0)
    dos = bytearray(64)
    dos[:2] = b"MZ"
    struct.pack_into("<I", dos, 60, 64)
    return bytes(dos) + b"PE\0\0" + struct.pack("<HHIIIHH", 0xAA64 if wrong else 0x8664,
                                               1, 0, 0, 0, 2, 0x2000) + b"\x0b\x02"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class SupportedTargetsTests(unittest.TestCase):
    def gate(self, path):
        return gate.verify_matrix(Path(path), LEGACY, CURRENT)

    def fixture(self, root, *, mismatch=None):
        for runner, (system, machine, entry) in TARGETS.items():
            lane = root / f"sdk-release-evidence-{runner}-{CURRENT}"
            lane.mkdir()
            results = []
            for role, rev, minor in (("old", LEGACY, 4), ("new", CURRENT, 6)):
                folder = lane / role
                folder.mkdir()
                stem = f"sdk-{system.lower()}-{machine}"
                binary = image(system, wrong=mismatch == (system, role))
                archive = folder / f"{stem}.tar.gz"
                with tarfile.open(archive, "w:gz") as out:
                    member = tarfile.TarInfo(entry)
                    member.size = len(binary)
                    out.addfile(member, io.BytesIO(binary))
                tag = f"sdk-{role}"
                manifest = dict(schema="aerospatial.sdk-release-asset/1", platform=system,
                                architecture=machine, revision=rev, archive=archive.name,
                                archive_sha256=sha(archive.read_bytes()), library_sha256=sha(binary),
                                release_tag=tag, abi_minor=minor)
                data = json.dumps(manifest).encode()
                (folder / f"{stem}.json").write_bytes(data)
                results.append(dict(tag=tag, revision=rev, archive_sha256=manifest["archive_sha256"],
                                    manifest_sha256=sha(data),
                                    native=dict(status="passed", sha256=sha(binary),
                                                expected_sha256=sha(binary), abi=f"1.{minor}",
                                                platform=system, machine=machine, artifact=Path(entry).name,
                                                checks=["legacy-cue-create/destroy"],
                                                legacy_runtime_client=f"legacy-sdk-client: ABI 1.{minor} passed")))
            report = dict(status="passed", source="local-unpublished-assets", platform=system,
                          architecture=machine, results=results)
            (lane / "local-matrix.json").write_text(json.dumps(report), encoding="utf-8")
            if system == "Darwin":
                (lane / "macos-minimum-host.json").write_text(
                    json.dumps(dict(passed=True, architecture=machine, os_release="27.0.1",
                                    os_build="example", native=report)), encoding="utf-8")

    def test_full_set_and_unsupported_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.fixture(Path(tmp))
            result = self.gate(tmp)
            self.assertEqual(result["verified_targets"], 3)
            self.assertEqual(result["verified_archives"], 6)
            self.assertEqual(result["other_targets"], "unsupported")

    def test_current_ci_scope_never_claims_the_full_release_matrix(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            shutil.rmtree(root / f"sdk-release-evidence-macos-latest-{CURRENT}")
            with self.assertRaisesRegex(ValueError, "target directories"):
                self.gate(root)
            result = gate.verify_matrix(root, LEGACY, CURRENT, ci_active_targets=True)
            self.assertEqual(result["verified_targets"], 2)
            self.assertEqual(result["verified_archives"], 4)
            self.assertEqual(result["source"], "ci-active-targets-only")
            self.assertEqual(result["other_targets"], "not-verified-in-this-ci-run")
            shutil.rmtree(root / f"sdk-release-evidence-windows-latest-{CURRENT}")
            with self.assertRaisesRegex(ValueError, "target directories"):
                gate.verify_matrix(root, LEGACY, CURRENT, ci_active_targets=True)

    def test_missing_and_surplus_targets_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            extra = root / "sdk-release-evidence-freebsd"
            extra.mkdir()
            with self.assertRaisesRegex(ValueError, "target directories"):
                self.gate(root)
            extra.rmdir()
            (root / f"sdk-release-evidence-macos-latest-{CURRENT}").rename(extra)
            with self.assertRaisesRegex(ValueError, "target directories"):
                self.gate(root)

    def test_architecture_is_checked_in_archive_native_bytes_even_when_manifest_and_log_match(self):
        for system in ("Linux", "Windows", "Darwin"):
            with self.subTest(system=system), tempfile.TemporaryDirectory() as tmp:
                self.fixture(Path(tmp), mismatch=(system, "new"))
                with self.assertRaisesRegex(ValueError, "binary does not match"):
                    self.gate(tmp)

    def test_missing_failed_or_cross_revision_runtime_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            path = next(root.glob("*windows*/local-matrix.json"))
            data = json.loads(path.read_text())
            for field, replacement in (("sha256", "f" * 64), ("status", "failed"), ("machine", "arm64")):
                changed = json.loads(json.dumps(data))
                changed["results"][0]["native"][field] = replacement
                path.write_text(json.dumps(changed))
                with self.assertRaisesRegex(ValueError, "native evidence"):
                    self.gate(tmp)
            path.write_text(json.dumps({**data, "results": data["results"][:1]}))
            with self.assertRaisesRegex(ValueError, "two generations"):
                self.gate(tmp)
            path.unlink()
            with self.assertRaises(ValueError):
                self.gate(tmp)

    def test_missing_unrelated_and_duplicate_archives_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            folder = next(root.glob("*windows*/old"))
            archive = next(folder.glob("*.tar.gz"))
            original = archive.read_bytes()
            archive.write_bytes(original + b"tampered")
            with self.assertRaisesRegex(ValueError, "archive digest"):
                self.gate(tmp)
            archive.write_bytes(original)
            (folder / "unlisted.tar.gz").write_bytes(original)
            with self.assertRaisesRegex(ValueError, "archive set"):
                self.gate(tmp)

    def test_newer_macos_receipt_does_not_cover_the_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            target = next(root.glob("*macos*/macos-minimum-host.json"))
            data = json.loads(target.read_text())
            data["os_release"] = "27.3"
            target.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "macOS floor"):
                self.gate(root)
