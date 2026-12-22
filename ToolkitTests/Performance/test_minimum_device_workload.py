"""Minimum-tier acceptance must fail closed without fresh, coherent observations."""
from contextlib import closing
import json
from pathlib import Path, PurePosixPath
import subprocess
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from threading import Event
from time import perf_counter_ns

from aerospatial_tools.Performance import minimum_device_workload as workload


class MinimumDeviceWorkloadTests(unittest.TestCase):
    def trace(self):
        frames = [workload.PERIOD_NS * i + 10_000_000 for i in range(120)]
        return dict(completion_ns=frames, peak_rss_bytes=64*1024**2,
                    energy_uj=150_000_000, throttle_events=0, durable_rows=120)

    def test_metrics_are_independently_computed(self):
        verdict = workload.evaluate(self.trace(), expected=120)
        self.assertTrue(verdict["passed"])
        self.assertEqual(verdict["p95_ms"], 10)
        self.assertEqual(verdict["p99_ms"], 10)
        self.assertEqual(verdict["effective_fps"], 20)
        self.assertEqual(verdict["average_package_watts"], 25)
        self.assertEqual(verdict["dropped_frames"], 0)

    def test_tail_and_loss_cannot_be_hidden_by_good_median(self):
        trace = self.trace()
        trace["completion_ns"][-2:] = [None, workload.PERIOD_NS * 119 + 250_000_000]
        trace["durable_rows"] -= 1
        verdict = workload.evaluate(trace, expected=120)
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["dropped_frames"], 2)

    def test_power_memory_and_thermal_reject_independently(self):
        for field, value, metric in (("energy_uj", 366_000_000, "power"),
                                     ("peak_rss_bytes", 1024**3 + 1, "rss"),
                                     ("throttle_events", 1, "thermal")):
            with self.subTest(field=field):
                verdict = workload.evaluate(dict(self.trace(), **{field:value}), expected=120)
                self.assertFalse(verdict["checks"][metric])
                self.assertFalse(verdict["passed"])

    def test_disconnect_and_corruption_refuse(self):
        before = self.trace()
        for trace in (dict(before, completion_ns=before["completion_ns"][:-1]),
                      dict(before, completion_ns=[True]+before["completion_ns"][1:]),
                      dict(before, completion_ns=[-1]+before["completion_ns"][1:]),
                      dict(before, energy_uj=float("nan")),
                      dict(before, durable_rows=119)):
            with self.subTest(trace_keys=list(trace)):
                with self.assertRaises(ValueError):
                    workload.evaluate(trace, expected=120)

    def test_missing_kernel_telemetry_does_not_become_fixture(self):
        with TemporaryDirectory() as root:
            with self.assertRaises(OSError):
                workload.PackageTelemetry(Path(root), 0)

    def test_kernel_counters_handle_wrap_and_reject_corruption(self):
        # Preserve real Linux sysfs names when testing its parser on Windows,
        # where NTFS does not permit a colon in a directory basename.
        root = PurePosixPath("/sys")
        cpu = root/"devices/system/cpu/cpu0"
        package = root/"class/powercap/intel-rapl:0"
        count = cpu/"thermal_throttle/package_throttle_count"
        data = {
            cpu/"topology/physical_package_id": "0",
            count: "2",
            package/"name": "package-0",
            package/"energy_uj": "999",
            package/"max_energy_range_uj": "1000",
        }
        sampler = workload.PackageTelemetry(root, 0, read_text=data.__getitem__)
        data[package/"energy_uj"] = "8"
        data[count] = "3"
        sampler.update()
        self.assertEqual(sampler.total_energy, 9)
        self.assertEqual(sampler.total_events, 1)
        data[count] = "1"
        with self.assertRaisesRegex(ValueError, "regressed"):
            sampler.update()
        data[count] = "broken"
        with self.assertRaisesRegex(ValueError, "invalid kernel counter"):
            sampler.update()

    def test_native_smbios_capacity_intake_rejects_missing_and_unknown_records(self):
        # Read the parser on all project-supported platforms including Windows;
        # the real worker still needs Linux before attempting measurement.
        from aerospatial_tools.Performance.minimum_device_workload import installed_memory
        record = bytearray([17, 32] + [0] * 30)
        struct.pack_into("<H", record, 12, 4096)
        end = bytes([127, 4, 0, 0, 0, 0])
        self.assertEqual(installed_memory(bytes(record)+b"\0\0"+end), 4*1024**3)
        with self.assertRaisesRegex(ValueError, "malformed|missing|terminator"):
            installed_memory(record)
        struct.pack_into("<H", record, 12, 0xffff)
        with self.assertRaisesRegex(ValueError, "unknown"):
            installed_memory(bytes(record)+b"\0\0"+end)

    def test_decode_overlaps_processing_with_one_pending_frame(self):
        second_started, third_started = Event(), Event()
        def decode(index):
            if index == 2:
                second_started.set()
            elif index == 3:
                third_started.set()
            return index
        with workload.prefetched_frames(decode, 3, perf_counter_ns()-10*workload.PERIOD_NS) as frames:
            self.assertEqual(next(frames), 1)
            self.assertTrue(second_started.wait(2))
            self.assertFalse(third_started.is_set())
            self.assertEqual(next(frames), 2)
            self.assertTrue(third_started.wait(2))
            self.assertEqual(next(frames), 3)
            with self.assertRaises(StopIteration):
                next(frames)

    def test_failed_decode_stops_submission_and_is_not_republished(self):
        requested = []
        def decode(index):
            requested.append(index)
            if index == 2:
                raise ValueError("broken frame")
            return index
        with workload.prefetched_frames(decode, 3, perf_counter_ns()-10*workload.PERIOD_NS) as frames:
            self.assertEqual(next(frames), 1)
            with self.assertRaisesRegex(ValueError, "broken frame"):
                next(frames)
        self.assertEqual(requested, [1, 2])

    def test_writer_reports_only_committed_rows_and_drains_ready_backlog(self):
        import sqlite3
        from aerospatial_tools.Performance.minimum_device_store import DurablePoseStore

        began, release = Event(), Event()
        groups, finished = [], []
        def before_commit(rows):
            groups.append(tuple(row[0] for row in rows))
            if rows[0][0] == 0:
                began.set()
                self.assertTrue(release.wait(2))
        with TemporaryDirectory() as root:
            target = Path(root)/"pose.db"
            with DurablePoseStore(target, lambda index, stamp: finished.append((index, stamp)),
                                  before_commit=before_commit) as writer:
                writer.submit((0, 1, bytes(128)))
                self.assertTrue(began.wait(2))
                writer.submit((1, 2, bytes(128)))
                writer.submit((2, 3, bytes(128)))
                self.assertEqual(finished, [])
                release.set()
                writer.flush()
                self.assertEqual([index for index, _ in finished], [0, 1, 2])
            self.assertEqual(groups, [(0,), (1, 2)])
            self.assertEqual([index for index, _ in finished], [0, 1, 2])
            self.assertEqual(sorted(stamp for _, stamp in finished),
                             [stamp for _, stamp in finished])
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(db.execute("SELECT serial FROM pose ORDER BY serial").fetchall(),
                                 [(0,), (1,), (2,)])

    def test_writer_aborts_failed_transaction_and_does_not_acknowledge_its_rows(self):
        import sqlite3
        from aerospatial_tools.Performance.minimum_device_store import DurablePoseStore

        began, release = Event(), Event()
        finished = []
        def before_commit(rows):
            if rows[0][0] == 0:
                began.set()
                self.assertTrue(release.wait(2))
        with TemporaryDirectory() as root:
            target = Path(root)/"pose.db"
            with self.assertRaises(sqlite3.IntegrityError):
                with DurablePoseStore(target, lambda index, stamp: finished.append(index),
                                      before_commit=before_commit) as writer:
                    writer.submit((0, 1, bytes(128)))
                    self.assertTrue(began.wait(2))
                    writer.submit((1, 2, bytes(128)))
                    writer.submit((2, 2, bytes(128)))
                    release.set()
            self.assertEqual(finished, [0])
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(db.execute("SELECT serial FROM pose ORDER BY serial").fetchall(), [(0,)])

    def test_bounded_coalescing_uses_one_real_transaction_for_two_ready_poses(self):
        import sqlite3
        from time import perf_counter_ns
        from aerospatial_tools.Performance.minimum_device_store import DurablePoseStore

        groups, finished, transactions = [], [], []
        # Submit both under the condition before releasing the writer; this is
        # a deterministic test of batching and post-commit publication.
        with TemporaryDirectory() as root:
            target = Path(root) / "pose.db"
            with DurablePoseStore(target, lambda index, stamp: finished.append((index, stamp)),
                                  before_commit=groups.append,
                                  observe_transaction=lambda *entry: transactions.append(entry)) as writer:
                with writer._condition:
                    cutoff = perf_counter_ns() + workload.PERIOD_NS
                    writer.submit((0, 1, bytes(128)), coalesce_until_ns=cutoff)
                    writer.submit((1, 2, bytes(128)), coalesce_until_ns=cutoff)
                    self.assertEqual(finished, [])
                writer.flush()
            self.assertEqual([[r[0] for r in batch] for batch in groups], [[0, 1]])
            self.assertEqual([entry[0] for entry in transactions], [2])
            self.assertTrue(all(stamp >= transactions[0][2] for _, stamp in finished))
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(db.execute("SELECT serial FROM pose ORDER BY serial").fetchall(),
                                 [(0,), (1,)])

    def test_flush_does_not_wait_for_a_missing_companion(self):
        from time import perf_counter_ns
        from aerospatial_tools.Performance.minimum_device_store import DurablePoseStore

        finished = []
        with TemporaryDirectory() as root:
            target = Path(root) / "pose.db"
            with DurablePoseStore(target, lambda index, stamp: finished.append(index)) as writer:
                writer.submit((0, 1, bytes(128)),
                              coalesce_until_ns=perf_counter_ns() + 10**9)
                writer.flush()
                self.assertEqual(finished, [0])

    def test_controlled_timeout_reaps_child(self):
        with self.assertRaises(TimeoutError):
            workload.run_child([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.1)

    def test_exact_gate_returns_json_on_unsupported_native_capture(self):
        with TemporaryDirectory() as root:
            p = subprocess.run([sys.executable, "-m", "aerospatial_tools.Validation.audit_gate",
                                "minimum-device-workload", "--native", "--recorded-archive",
                                str(Path(root)/"missing.zip")],
                               capture_output=True, text=True, timeout=8)
        self.assertEqual(p.returncode, 1, (p.stdout, p.stderr))
        result = json.loads(p.stdout)
        self.assertFalse(result["passed"])
        self.assertFalse(result["hardware_attested"])

    def test_optional_diagnostics_identify_the_dominant_late_boundary(self):
        from aerospatial_tools.Performance.minimum_device_timing import timing_summary
        # Each record: scheduled, decode started and ready, estimate started
        # and ended, and the original durable completion timestamp.
        rows = [
            (0, 0, 2, 2, 25, 300),
            (50, 60, 170, 180, 190, 205),
        ]
        result = timing_summary(rows, {"cpu_some_us": 10, "io_full_us": 12},
                                {"cpu_some_us": 45, "io_full_us": 92})
        self.assertEqual(result["worst_end_to_end"]["frame"], 0)
        self.assertEqual(result["worst_end_to_end"]["commit_ns"], 275)
        self.assertEqual(result["stage_maxima"]["decode_ns"], {"frame": 1, "ns": 110})
        self.assertEqual(result["counter_delta"], {"cpu_some_us": 35, "io_full_us": 80})

    def test_optional_diagnostics_report_unknown_invalid_counters_and_incomplete_frames(self):
        from aerospatial_tools.Performance.minimum_device_timing import timing_summary
        result = timing_summary([(0, 0, 2, 2, 5, 4), None],
                                {"cpu_full_us": 18, "io_full_us": None},
                                {"cpu_full_us": 10, "io_full_us": 6})
        self.assertEqual(result["observed_frames"], 0)
        self.assertIsNone(result["worst_end_to_end"])
        self.assertEqual(result["counter_delta"], {"cpu_full_us": None, "io_full_us": None})
