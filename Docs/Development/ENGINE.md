# Run AeroSpatial Engine

From the repository root, with a C++17 compiler and CMake installed, run

```sh
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_SHARED_SDK=ON
cmake --build build-native --parallel 4 --config Release
ctest --test-dir build-native --output-on-failure -C Release
./build-native/aerospatial-engine
cmake --install build-native --prefix build-native/install --config Release
```

On multi-configuration generators the executable is in the Release subdirectory.
The synthetic demo in `Kernel/Tools/engine_demo.cpp` runs 100 IMU events and ten
absolute ENU position fixes. It reports camera position and a latency bucket.
Use `Kernel/Engine/engine.hpp` and `modules.hpp` with the static library to build
a graph. Each Module callback sees an immutable source, ordered parents and
one output. Register each stateful module instance in a single graph.
Hooks must be bounded, thread-safe, non-reentrant and able to release partially
initialized state. The host owns physical drivers and must stop producers before
destroying the engine. The graph has no actuator API.

The maximum is 64 devices, 64 nodes and 32 workers. Each sample has up to
16 finite doubles. Register raw imagery with the multimodal bus separately.
For mixed graphs set each root's `streams` to its input IDs. Descendants inherit
the intersection. Independent nodes at the same level may run concurrently.
All input timestamps are nanoseconds. Supply a measured mapping into a common
clock, its uncertainty, and the original source timestamp. A device stream has
strictly increasing sequence and time. Separate devices can share a clock.

A busy result means the caller must decide whether to drop or retry. Invalid
and clock-rejected inputs do not change the last accepted output. A failed
module consumes its sequence, suppresses publication and prevents downstream
execution. It cannot undo private state changes in earlier plugins. Check
the result and output timestamp before use. Restart the graph to reset a
filter invalidated by a time gap. Latency deadlines are observed, not enforced.
The optional external governor is retained by the engine. Its counters cover
payload permits only. Independent allocator and plugin memory must be profiled.

## SDK clients

The Swift `NativeCueEngine` and the Python client use the C ABI for a shared
direction algorithm. Inputs are yaw clockwise from north, pitch up and roll
in degrees, plus listener-relative east, north and up in meters. Run a step
from a worker, not from the app UI. On Linux, for example,

```python
from aerospatial_tools.cue_engine import CueEngine
with CueEngine("build-native/libaerospatial_sdk.so") as engine:
    print(engine.step(1, 1000, 1010, 1, [0, 0, 0], [1, 0, 1]))
```

The expected azimuth is 90 degrees and elevation is 45 degrees.
Use the local .dylib on macOS or .dll on Windows.

## Local mapping and Studio

Install the mapping dependencies with `python -m pip install -e '.[mapping]'`.
Use a fresh database per coordinate frame, calibration and monotonic time base.

```python
from aerospatial_tools.metric_slam import MetricMap
with MetricMap("example.sqlite3", "synthetic-v1") as scene:
    points = {"a": [0, 0, 1], "b": [1, 0, 1], "c": [0, 1, 1], "d": [1, 1, 2]}
    scene.observe(1, points)
    print(scene.observe(2, {k: [x-.1, y, z] for k, (x, y, z) in points.items()}))
```

For aligned, undistorted images call `scene.rgbd(t_ns, gray_uint8, depth_m, (fx,fy,cx,cy))`.
Pixels with invalid depth are ignored. At least four consistent landmark
correspondences are required for tracking. The first sensor frame anchors
the map. When tracking is lost the transaction aborts. Reacquire known points
or start a separate map. A monocular video frame cannot supply metric depth.

```sh
python -m aerospatial_tools.scene_export example.sqlite3 scene.json
python -m aerospatial_tools.scene_export example.sqlite3 scene.ply --ply
```

Open `Studio/index.html` locally and choose **Open map**. Select a point,
edit its label and save a copy. The viewer starts with a synthetic example.
The exported map includes trajectory and landmark locations. Keep it private.

## iPhone reference application

The system image classifier is disabled by default. With a connected DJI feed,
enable **Classify video locally**. A single worker samples up to four frames
per second. Results are tagged as estimated time and low confidence, and
are published only on the perception stream. For a trusted custom classifier,
load a verified `CoreMLModelRunner` off the main thread and call
`LivePerception.install`. Compute policies express allowed hardware. The OS
decides placement. Neither simulator compilation nor a selected policy proves
Neural Engine use. For the one-shot headphone cue, align the head and phone
and obtain fresh locations. The app deliberately avoids mixing height datums.
Consult [the acceptance register](../Validation/ENGINE_GAPS.md) before hardware use.
