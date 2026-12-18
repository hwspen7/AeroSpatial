"""Exercise only installed artifacts in a separate headless observation host."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "Examples/Consumer/headless_observation_host.py"
ORIGIN = (1 << 54) + 91
CADENCE = 40_000_000


def write_captures(folder, *, failure=None):
    texture = np.random.default_rng(40).integers(0, 256, (128, 160), dtype=np.uint8)
    images = np.array([np.roll(texture, -2 * index, axis=1) for index in range(4)])
    depths = np.full(images.shape, 1.6, dtype=np.float32)
    if failure == "camera":
        depths[1] = 0
    stamps = np.array([ORIGIN + index * CADENCE for index in range(len(images))], dtype=np.int64)
    np.savez(folder / "camera.npz", exposure_ns=stamps, uncertainty_ns=np.full(4, 120_000, dtype=np.int64),
             luma=images, depth_m=depths)
    with (folder / "imu.jsonl").open("w", encoding="utf-8") as dest:
        for i in range(1, 3 if failure == "imu-eof" else 14):
            if failure == "imu" and i > 2:
                dest.write('{"corrupt":true}\n')
                break
            packet = dict(time_ns=str(ORIGIN + i * 10_000_000 + 2_000_000),
                          specific_force=[.015, 0.0, 9.80665], gyro=[0.0, 0.0, 0.0])
            dest.write(json.dumps(packet, separators=(",", ":")) + "\n")


class InstalledExternalHost(unittest.TestCase):
    def run_step(self, command, cwd, env=None, *, prepare=False):
        result = subprocess.run(list(map(str, command)), cwd=cwd, env=env, capture_output=True,
                                text=True, timeout=240 if prepare else 40)
        self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-6000:])
        return result

    def test_separately_installed_wheel_sdk_reconnects_and_never_publishes_failed_map(self):
        self.assertTrue(EXAMPLE.is_file(), "the runnable headless SDK consumer is missing")
        with TemporaryDirectory() as work:
            root = Path(work)
            install = root / "sdk"
            build = root / "native-build"
            self.run_step(["cmake","-S",ROOT/"Kernel","-B",build,"-DCMAKE_BUILD_TYPE=Release",
                           "-DBUILD_TESTING=OFF","-DAEROSPATIAL_SHARED_SDK=ON"],root,prepare=True)
            self.run_step(["cmake","--build",build,"--config","Release","--target","aerospatial_native",
                          "aerospatial_sdk","--parallel","4"],root,prepare=True)
            self.run_step(["cmake","--install",build,"--config","Release","--prefix",install],root,prepare=True)
            lib = {"linux":"lib/libaerospatial_sdk.so","darwin":"lib/libaerospatial_sdk.dylib",
                   "win32":"bin/aerospatial_sdk.dll"}[sys.platform]
            self.assertTrue((install/lib).is_file())
            package_source = root / "wheel-input"
            package_source.mkdir()
            for file in ("pyproject.toml", "LICENSE"):
                shutil.copyfile(ROOT/file,package_source/file)
            shutil.copytree(ROOT/"aerospatial_tools",package_source/"aerospatial_tools",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            # Wheel preparation may use a different tools environment from the run host.
            builder = os.environ.get("AEROSPATIAL_HOST_WHEEL_PYTHON",sys.executable)
            wheels = root / "dist"
            argv=[builder,"-m","pip","wheel","--no-deps","--no-build-isolation",
                  "--wheel-dir",wheels,package_source]
            self.run_step(argv,root,prepare=True)
            install_site = root / "installed-python"
            wheel, = wheels.glob("aerospatial_tools-*.whl")
            self.run_step([builder,"-m","pip","install","--no-index","--no-deps","--target",
                           install_site,wheel],root,prepare=True)
            host = root / "external"
            host.mkdir()
            external_app = host / EXAMPLE.name
            shutil.copyfile(EXAMPLE,external_app)
            entries = []
            for name, failure in (("radio-session",None),("invalid-camera","camera"),
                                  ("interrupted-imu","imu"),("closed-imu","imu-eof"),("reopened",None)):
                folder = host / name
                folder.mkdir()
                write_captures(folder,failure=failure)
                entries.append({"name":name,"camera":f"{name}/camera.npz","imu":f"{name}/imu.jsonl"})
            plan = {"source":"fixed-generated-capture","camera_offset_ns":2_000_000,
                    "calibration":"separate-camera-and-imu-fixture","intrinsics":[125,125,80,64],
                    "enu_from_body":np.eye(4).tolist(),"body_from_camera":np.eye(4).tolist(),
                    "sessions":entries}
            (host/"plan.json").write_text(json.dumps(plan),encoding="utf-8")
            code = ("import pathlib,runpy,sys;"
                    "destination=pathlib.Path(sys.argv.pop(1)).resolve();"
                    "sys.path.insert(0,str(destination));"
                    "import aerospatial_tools;"
                    "assert pathlib.Path(aerospatial_tools.__file__).resolve().is_relative_to(destination);"
                    "sys.argv.pop(0);runpy.run_path(sys.argv[0],run_name='__main__')")
            expected_sha=hashlib.sha256((install/lib).read_bytes()).hexdigest()
            env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","AEROSPATIAL_SDK")}
            out=host/"results"
            argv=[sys.executable,"-I","-c",code,install_site,external_app,
                  "--sdk",install/lib,"--plan",host/"plan.json","--output",out]
            result=subprocess.run(list(map(str,argv)),cwd=host,env=env,capture_output=True,
                                  text=True,timeout=40)
            self.assertEqual(result.returncode,1,(result.stdout+result.stderr)[-6000:])
            summary=json.loads((out/"summary.json").read_bytes())
            self.assertEqual(summary["sdk_sha256"],expected_sha)
            self.assertEqual(summary["source"],"fixed-generated-capture")
            self.assertEqual([s["status"] for s in summary["sessions"]],
                             ["complete","failed","failed","failed","complete"])
            self.assertTrue(all(s["closed"] and s["native_released"] for s in summary["sessions"]))
            self.assertEqual(summary["sessions"][0]["native_predictions"],12)
            for name in ("radio-session","reopened"):
                with self.subTest(name=name):
                    scene=json.loads((out/name/"accepted"/"scene.json").read_bytes())
                    self.assertGreater(len(scene["points"]),30)
                    self.assertEqual([row["time"] for row in scene["trajectory"]],
                                     [str(ORIGIN+i*CADENCE) for i in range(4)])
                    self.assertGreater(abs(scene["trajectory"][-1]["xyz"][0]),.012)
                    phases=[row["event"] for row in map(json.loads,(out/name/"diagnostics.jsonl").read_text().splitlines())]
                    self.assertIn("camera-eof",phases)
                    self.assertIn("imu-eof",phases)
                    self.assertEqual(phases[-1],"closed")
            for name in ("invalid-camera","interrupted-imu","closed-imu"):
                with self.subTest(name=name):
                    self.assertFalse((out/name/"accepted").exists())
                    phases=[row["event"] for row in map(json.loads,(out/name/"diagnostics.jsonl").read_text().splitlines())]
                    self.assertIn("rejected",phases)
                    self.assertEqual(phases[-1],"closed")

            rows=list(map(json.loads,(out/"closed-imu"/"diagnostics.jsonl").read_text().splitlines()))
            self.assertTrue(any(row["event"]=="imu-eof" for row in rows))
            self.assertTrue(any(row["event"]=="rejected" and "disconnected" in row["message"]
                                for row in rows))
            # A healthy-only replay returns success; failure cases are never
            # marked as successful merely because later generations recover.
            (host/"plan.json").write_text(json.dumps(dict(plan,sessions=[entries[0],entries[-1]])),
                                          encoding="utf-8")
            healthy=host/"healthy"
            result=self.run_step([*argv[:-1],healthy],host,env)
            self.assertEqual(result.stderr,"")
            self.assertTrue(all(row["status"]=="complete" for row in
                json.loads((healthy/"summary.json").read_bytes())["sessions"]))
            print("Installed external host: two map exports, three rejected generations, "
                  "five native releases; healthy-only replay exited zero.")
