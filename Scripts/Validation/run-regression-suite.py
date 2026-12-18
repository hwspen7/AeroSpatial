#!/usr/bin/env python3
"""Run explicitly named regression suites without filename-based release stages."""

import argparse
import sys
import unittest
from pathlib import Path

SUITES = {
    "spatial": (
        "ToolkitTests.Spatial.test_camera",
        "ToolkitTests.Spatial.test_fusion",
        "ToolkitTests.Spatial.test_incremental_camera",
        "ToolkitTests.Spatial.test_metric_map",
        "ToolkitTests.Spatial.test_spatial_cli",
        "ToolkitTests.Spatial.test_spatial",
        "ToolkitTests.Spatial.test_spatial_quality",
        "ToolkitTests.Spatial.test_surface",
    ),
    "developer": (
        "ToolkitTests.DeveloperContracts.test_camera_retention",
        "ToolkitTests.DeveloperContracts.test_checkpoint_crypto",
        "ToolkitTests.DeveloperContracts.test_cli",
        "ToolkitTests.DeveloperContracts.test_evidence_sdk",
        "ToolkitTests.DeveloperContracts.test_graph_sdk",
        "ToolkitTests.DeveloperContracts.test_models_experiments",
        "ToolkitTests.DeveloperContracts.test_retention_replay",
        "ToolkitTests.DeveloperContracts.test_submap_alignment",
        "ToolkitTests.DeveloperContracts.test_submap_catalog",
        "ToolkitTests.DeveloperContracts.test_submap_refresh",
        "ToolkitTests.DeveloperContracts.test_supervisor",
        "ToolkitTests.Spatial.test_camera_checkpoint",
        "ToolkitTests.Spatial.test_relocalization",
        "ToolkitTests.Storage.test_camera_transfer",
    ),
    "integration": (
        "ToolkitTests.Integration.test_evidence_gate",
        "ToolkitTests.Integration.test_onnx_inference",
        "ToolkitTests.Integration.test_ros2_bridge",
        "ToolkitTests.Integration.test_video_evidence",
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("all", *SUITES))
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    loader = unittest.defaultTestLoader
    tests = loader.discover("ToolkitTests") if args.suite == "all" else loader.loadTestsFromNames(SUITES[args.suite])
    count = tests.countTestCases()
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    if result.skipped:
        print(f"Required regression skipped {len(result.skipped)} tests", file=sys.stderr)
    return 0 if count and result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
