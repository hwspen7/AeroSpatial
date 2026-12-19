"""Fail closed on missing Windows check dependencies, probes or SDK."""

import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import sys

from aerospatial_tools.native_abi import load_sdk

_ARTIFACTS = ("AEROSPATIAL_SDK", "AEROSPATIAL_NATIVE_PROBE",
              "AEROSPATIAL_WIRE_PROBE", "AEROSPATIAL_QOS_PROBE")
_DEPENDENCIES = ("numpy", "cv2", "scipy", "psutil", "cryptography",
                 "numba", "onnx", "onnxruntime", "setuptools", "wheel")


def check(mode, *, importer=import_module, sdk_loader=load_sdk):
    if mode == "dependencies":
        for name in _DEPENDENCIES:
            try:
                importer(name)
            except (ImportError, OSError) as error:
                raise ValueError(f"cannot load required dependency {name}: {error}") from error
        return {"required_dependencies": list(_DEPENDENCIES)}
    artifacts = {}
    for name in _ARTIFACTS:
        value = os.environ.get(name)
        path = Path(value) if value else None
        if path is None or not path.is_absolute() or not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"missing required artifact {name}")
        artifacts[name] = str(path)
    sdk_loader(artifacts["AEROSPATIAL_SDK"])
    return {"required_artifacts": artifacts, "sdk_abi_load": "passed"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("dependencies", "artifacts"))
    try:
        print(json.dumps(check(parser.parse_args().mode), sort_keys=True))
    except (OSError, RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
