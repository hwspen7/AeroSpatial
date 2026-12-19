from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aerospatial_tools.Algorithms.sdk_contract import VerifiedPose
from aerospatial_tools.Transport.pose_network import (
    Observation, PoseObserver, request_packet, response_packet, decode_packet,
)


class PoseNetworkTests(unittest.TestCase):
    def pose(self, stamp=1_000_000_000, sequence=1):
        return VerifiedPose("map", stamp, (1., 2., 3.), (0., 0., 0., 1.), sequence, True)

    def observer(self, clock_error_ns=1_000_000):
        return PoseObserver(("127.0.0.1", 1), clock_error_ns=clock_error_ns)

    def test_live_expires_at_conservative_age_and_after_a_failure(self):
        with self.observer() as observer, patch(
            "aerospatial_tools.Transport.pose_network._monotonic_ns", return_value=5_000_000
        ) as tick:
            nonce = "0" * 32
            data = response_packet(nonce, Observation(self.pose(), "live"))
            self.assertEqual(observer.accept(data, nonce, 1_098_000_000).kind, "live")
            tick.return_value = 6_000_000
            self.assertIsNotNone(observer.current(1_099_000_000))
            self.assertIsNone(observer.current(1_099_000_001))
            renewed = response_packet(nonce, Observation(self.pose(1_001_000_000, 2), "live"))
            self.assertEqual(observer.accept(renewed, nonce, 1_099_000_000).kind, "live")
            tick.return_value = 7_000_000
            self.assertIsNotNone(observer.current(1_099_000_000))
            tick.return_value += 1
            self.assertIsNone(observer.current(1_099_000_000))
            invalid = observer.accept(data, "1" * 32, 1_010_000_000)
            self.assertEqual(invalid.kind, "mismatched-response")
            self.assertIsNone(observer.current(1_010_000_000))

    def test_pre_disconnect_pose_and_future_pose_are_rejected(self):
        nonce = "2" * 32
        with self.observer() as observer:
            data = response_packet(nonce, Observation(self.pose(), "live"))
            self.assertEqual(observer.accept(data, nonce, 1_002_000_000).kind, "live")
            observer.invalidate()
            self.assertEqual(observer.accept(data, nonce, 1_002_000_000).kind, "old-pose")
            newer = response_packet(nonce, Observation(self.pose(1_020_000_000, 2), "live"))
            self.assertEqual(observer.accept(newer, nonce, 1_002_000_000).kind, "stale-pose")
            self.assertIsNone(observer.current(1_002_000_000))

    def test_no_trusted_clock_or_replay_never_labels_live(self):
        nonce = "3" * 32
        with self.observer(None) as observer:
            data = response_packet(nonce, Observation(self.pose(), "live"))
            self.assertEqual(observer.accept(data, nonce, 1_001_000_000).kind, "unverified-clock")
        with self.observer() as observer:
            data = response_packet(nonce, Observation(self.pose(), "replay"))
            result = observer.accept(data, nonce, 1_001_000_000)
            self.assertEqual((result.kind, result.observation.pose), ("replay", self.pose()))
            self.assertIsNone(observer.current(1_001_000_000))
        with self.assertRaises(ValueError):
            self.observer(10_000_001)

    def test_malformed_and_oversized_frames_cannot_be_decoded(self):
        packet = request_packet("4" * 32)
        for value in (b"x" * 1201, packet[:-1], packet[:2] + b"X" + packet[3:]):
            with self.assertRaises(ValueError):
                decode_packet(value)
        nonce = "4" * 32
        with self.observer() as observer:
            data = response_packet(nonce, Observation(self.pose(), "live"))
            self.assertEqual(observer.accept(data, nonce, 1_000_000_000).kind, "live")
            self.assertEqual(observer.accept(b"damaged", nonce, 1_000_000_000).kind, "invalid-packet")
            self.assertIsNone(observer.current(1_000_000_000))

    def test_permission_denial_is_not_a_live_pose_or_a_retry(self):
        with patch("aerospatial_tools.Transport.pose_network.socket.socket") as make:
            channel = make.return_value
            channel.connect.side_effect = PermissionError("network denied")
            with self.assertRaises(PermissionError):
                self.observer()
            channel.close.assert_called_once()
        with self.observer() as observer:
            with patch.object(observer, "_channel") as channel:
                channel.send.side_effect = PermissionError("network denied")
                self.assertEqual(observer.observe().kind, "disconnected")
                channel.send.assert_called_once()
                self.assertIsNone(observer.current())

    def test_unpinned_recording_is_rejected_before_archive_parsing(self):
        from aerospatial_tools.Transport.pose_network_gate import load_recording

        with TemporaryDirectory() as folder:
            path = Path(folder) / "damaged.tar.gz"
            path.write_bytes(b"not a pinned capture")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                load_recording(path)

    def test_isolated_network_refuses_missing_or_same_namespace(self):
        from aerospatial_tools.Transport.pose_network_gate import isolated_network

        with self.assertRaisesRegex(ValueError, "source network namespace"):
            isolated_network(Path("/proc/self/ns/mnt"))
        with self.assertRaisesRegex(ValueError, "source network namespace"):
            isolated_network(Path("/proc/self/ns/net"))
        with TemporaryDirectory() as scratch:
            with self.assertRaisesRegex(ValueError, "source network namespace"):
                isolated_network(Path(scratch) / "missing")

    def test_real_datagrams_across_processes_with_faults(self):
        from aerospatial_tools.Transport.pose_network_gate import exercise_network

        reference = [self.pose(i * 8_334_000, i) for i in range(1, 33)]
        result = exercise_network(reference)
        self.assertTrue(result["passed"], result)
        self.assertEqual(len(set(result["process_ids"].values())), 3)
        self.assertEqual(result["replay_poses_received"], 8)
        self.assertGreaterEqual(result["discarded_old_datagrams"], 2)
        self.assertEqual(result["timed_out_requests"], 6)
        self.assertEqual(result["replay_marked_live"], 0)


if __name__ == "__main__":
    unittest.main()
