"""Defensive replay frontier continuity with an explicit private enrollment."""
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from Studio.Sources.host_sources import HostSources


def publish(path, sequence, stamp, **updates):
    data = dict(schema="aerospatial.host-diagnostics/1", generation=1,
                sequence=sequence, observed_unix_ms=stamp, connected=True,
                decoded_frames=12, callback_failures=0, thermal_level=0)
    data.update(updates)
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(data))
    staged.chmod(0o600)
    staged.replace(path)


def poll_child(snapshot, frontier):
    return HostSources([("rig", snapshot)], frontier_paths=[("rig", frontier)]).get("rig", 30)[0]["state"]


@unittest.skipUnless(os.name == "posix", "durable private state requires POSIX")
class HostFrontiers(unittest.TestCase):
    def setUp(self):
        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.base = Path(self.root.name)
        self.snapshot = self.base / "snapshot.json"
        self.state = self.base / "state"
        self.now = time.time_ns() // 1_000_000 - 200
        HostSources.initialize_frontier("rig", self.snapshot, self.state)

    def get(self):
        return poll_child(self.snapshot, self.state)

    def test_restart_preserves_fresh_identical_poll_and_rejects_rollback(self):
        publish(self.snapshot, 8, self.now)
        self.assertEqual(self.get(), "current")
        with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
            def poll():
                return pool.submit(poll_child, self.snapshot, self.state).result(timeout=5)

            self.assertEqual(poll(), "current")
            publish(self.snapshot, 7, self.now - 10)
            self.assertEqual(poll(), "replayed")
            publish(self.snapshot, 8, self.now, thermal_level=3)
            self.assertEqual(poll(), "replayed")
            publish(self.snapshot, 1, self.now + 10, generation=2, connected=False)
            self.assertEqual(poll(), "disconnected")
            publish(self.snapshot, 9, self.now + 20)
            self.assertEqual(poll(), "replayed")
            publish(self.snapshot, 2, self.now + 25, generation=2)
            self.assertEqual(poll(), "current")

    def test_state_damage_missing_and_permissions_never_reset_or_affect_peer(self):
        peer = self.base / "peer.json"
        publish(self.snapshot, 8, self.now)
        publish(peer, 1, self.now)
        self.assertEqual(self.get(), "current")
        hosts = HostSources([("rig", self.snapshot), ("peer", peer)], frontier_paths=[("rig", self.state)])
        valid = self.state.read_bytes()
        self.state.chmod(0o644)
        self.assertEqual(hosts.get("rig", 30)[0]["state"], "unavailable")
        self.state.chmod(0o600)
        self.state.write_text(valid.decode().replace(",8,", ",7,", 1))
        self.assertNotEqual(valid, self.state.read_bytes())
        self.assertEqual(hosts.get("rig", 30)[0]["state"], "unavailable")
        self.state.unlink()
        self.assertEqual(hosts.get("rig", 30)[0]["state"], "unavailable")
        self.assertEqual(hosts.get("peer", 30)[0]["state"], "current")

    def test_concurrent_processes_serialize_publication(self):
        publish(self.snapshot, 8, self.now)
        with ProcessPoolExecutor(4, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(poll_child, self.snapshot, self.state) for _ in range(12)]
            self.assertEqual([f.result(timeout=8) for f in futures], ["current"] * 12)
        publish(self.snapshot, 7, self.now - 10)
        self.assertEqual(self.get(), "replayed")

    def test_initialization_refuses_existing_and_wrong_enrollment(self):
        with self.assertRaises(FileExistsError):
            HostSources.initialize_frontier("rig", self.snapshot, self.state)
        other = self.base / "other.json"
        publish(other, 1, self.now)
        wrong = HostSources([("rig", other)], frontier_paths=[("rig", self.state)])
        self.assertEqual(wrong.get("rig", 30)[0]["state"], "unavailable")

    def test_persistence_failure_does_not_publish_or_reset(self):
        import errno
        from unittest.mock import patch

        publish(self.snapshot, 3, self.now)
        self.assertEqual(self.get(), "current")
        publish(self.snapshot, 4, self.now + 10)
        for error in (OSError(errno.ENOSPC, "exhausted"), PermissionError(errno.EACCES, "denied")):
            with patch("Studio.Sources.host_frontier.os.replace", side_effect=error):
                self.assertEqual(self.get(), "unavailable")
            self.assertEqual(list(self.base.glob(".host-frontier-*")), [])
        publish(self.snapshot, 3, self.now)
        self.assertEqual(self.get(), "current")
        publish(self.snapshot, 2, self.now - 10)
        self.assertEqual(self.get(), "replayed")

    def test_lock_timeout_keeps_frontier_and_legacy_peer_available(self):
        from unittest.mock import patch
        from Studio.Sources.host_frontier import FrontierFile

        publish(self.snapshot, 3, self.now)
        self.assertEqual(self.get(), "current")
        publish(self.snapshot, 4, self.now + 10)
        legacy = self.base / "legacy.json"
        publish(legacy, 1, self.now)
        hosts = HostSources([("rig", self.snapshot), ("peer", legacy)], frontier_paths=[("rig", self.state)])
        with FrontierFile(self.state, "rig", self.snapshot).locked(), patch("Studio.Sources.host_frontier.LOCK_TIMEOUT", 0):
            self.assertEqual(hosts.get("rig", 30)[0]["state"], "unavailable")
            self.assertEqual(hosts.get("peer", 30)[0]["state"], "current")
        self.assertEqual(hosts.get("rig", 30)[0]["state"], "current")

    def test_http_service_restart_keeps_frontier(self):
        import contextlib
        import selectors
        import subprocess
        import sys
        from urllib.request import urlopen

        def bound_service():
            return [sys.executable, "Studio/serve.py", "--host-source", f"rig={self.snapshot}",
                    "--host-frontier", f"rig={self.state}", "--port", "0", "--stale-after", "30"]

        @contextlib.contextmanager
        def running():
            with subprocess.Popen(bound_service(), stdout=subprocess.PIPE, text=True) as proc:
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(proc.stdout, selectors.EVENT_READ)
                        self.assertTrue(selector.select(5), "Studio startup timed out")
                    url = proc.stdout.readline().strip().removesuffix("/")
                    self.assertRegex(url, r"^http://127\.0\.0\.1:[0-9]+$")
                    yield url
                finally:
                    proc.terminate()
                    proc.wait(timeout=5)

        def state(url):
            with urlopen(url + "/api/external-sources", timeout=3) as response:
                return json.load(response)["sources"][0]["state"]

        publish(self.snapshot, 3, self.now)
        with running() as first:
            self.assertEqual(state(first), "current")
        publish(self.snapshot, 2, self.now - 10)
        with running() as second:
            self.assertEqual(state(second), "replayed")
            publish(self.snapshot, 4, self.now + 10)
            self.assertEqual(state(second), "current")
