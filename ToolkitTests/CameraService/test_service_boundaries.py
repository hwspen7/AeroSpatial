import ast
from pathlib import Path
import unittest

from aerospatial_tools.CameraService import request_framing as protocol, tracking


class CameraBoundaries(unittest.TestCase):
    def test_request_routing_is_bounded_and_transport_only(self):
        import io
        self.assertEqual(list(protocol.requests(io.StringIO("abcdefgh\n\n locate:x\n"), 10)),
                         [protocol.Request("abcdefgh", "batch"), protocol.Request("locate:x", "locate")])
        self.assertEqual(list(protocol.requests(io.StringIO("abcdefghij\nreset:x\n"), 10)),
                         [protocol.Request(None, "oversized"), protocol.Request("reset:x", "reset")])
        self.assertEqual(protocol.route("verify-map-anchor:x"), "anchor")
        self.assertEqual(protocol.route("reacquire:x"), "reacquire")

    def test_pure_tracking_state_remains_unchanged_until_adopted(self):
        initial = tracking.TrackingState()
        self.assertEqual(initial.report(), {"state": "initializing", "reason": "awaiting_frames"})
        lost = initial.lost(123, "visual_support_lost")
        self.assertEqual(lost.report(), {"state": "lost", "reason": "visual_support_lost", "loss_boundary_ns": "123"})
        self.assertEqual(lost.accepted().report(), {"state": "tracking", "reason": "pose_available"})
        self.assertEqual(initial.phase, "initializing")

    def test_protocol_tracking_and_commit_do_not_import_camera_estimator(self):
        root = Path("aerospatial_tools/CameraService")
        for name in ("request_framing", "tracking", "commit"):
            tree = ast.parse((root / (name + ".py")).read_text())
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    modules = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module]
                    self.assertTrue(all(m and not m.startswith(("aerospatial_tools", "numpy")) for m in modules))
        stream = ast.parse(Path("aerospatial_tools/Reconstruction/camera_stream.py").read_text())
        for node in ast.walk(stream):
            if isinstance(node, ast.FunctionDef) and (node.name in ("_serve", "run_requests") or node.name.startswith("handle_")):
                def own(n):
                    yield n
                    for child in ast.iter_child_nodes(n):
                        if not isinstance(child, ast.FunctionDef):
                            yield from own(child)
                branches = sum(isinstance(n, (ast.If, ast.For, ast.While, ast.Try, ast.ExceptHandler))
                               for n in own(node))
                self.assertLessEqual(branches, 32, node.name)
                self.assertFalse(any(isinstance(n, ast.Attribute) and n.attr == "commit" and
                                     isinstance(n.value, ast.Name) and n.value.id == "checkpoint"
                                     for n in own(node)), node.name)

    def test_failed_resource_or_storage_commit_never_advances_generation(self):
        from unittest.mock import Mock
        from aerospatial_tools.CameraService.commit import CommitCoordinator

        checkpoint = Mock()
        check = Mock(side_effect=ValueError("resource budget exhausted"))
        serialize = Mock(return_value=b"state")
        gate = CommitCoordinator(checkpoint, check, serialize, 7)
        with self.assertRaisesRegex(ValueError, "resource budget"):
            gate.admit()
        checkpoint.commit.assert_not_called()
        checkpoint.commit.side_effect = PermissionError("commit denied")
        with self.assertRaisesRegex(PermissionError, "commit denied"):
            gate.commit(object(), "calibrated", {}, 19)
        self.assertEqual(gate.generation, 7)
        checkpoint.commit.side_effect = None
        checkpoint.commit.return_value = 8
        gate.commit(object(), "calibrated", {}, 19)
        self.assertEqual(gate.generation, 8)
        self.assertEqual(checkpoint.commit.call_args.kwargs,
                         {"deadline_ns": 19, "precommit_check": check})
