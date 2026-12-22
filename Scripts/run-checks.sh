#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Keep dependencies from an isolated environment visible to Python and children.
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
python3 Scripts/check-layout.py
python3 Scripts/Validation/check-descriptive-naming.py
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_BUILD_BUS_BENCHMARK=ON -DAEROSPATIAL_BUILD_SOAK=ON -DAEROSPATIAL_BUILD_FUZZ_SMOKE=ON -DAEROSPATIAL_SHARED_SDK=ON
cmake --build build-native --parallel "${CMAKE_BUILD_PARALLEL_LEVEL:-4}"
ctest --test-dir build-native --output-on-failure
./build-native/aerospatial-fuzz-smoke
./build-native/aerospatial-soak 25000
python3 -m aerospatial_tools.soak ./build-native/aerospatial-bus-bench \
    --count 20000 --payload 1024 --readers 4 --repeats 2
swift test
python3 -m aerospatial_tools bus-audit Fixtures/multimodal.jsonl
swift run aerospatial-replay Fixtures/session.jsonl
SCENARIO_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/aerospatial-swift-scenario-XXXXXX")"
SCENARIO="$SCENARIO_ROOT/output.jsonl"
trap 'rm -f "$SCENARIO"; rmdir "$SCENARIO_ROOT"' EXIT
swift run aerospatial-scenario "$SCENARIO" 5 42 2
case "$(uname -s)" in
  Darwin) sdk="$PWD/build-native/libaerospatial_sdk.dylib" ;;
  MINGW*|MSYS*|CYGWIN*) sdk="$PWD/build-native/aerospatial_sdk.dll" ;;
  *) sdk="$PWD/build-native/libaerospatial_sdk.so" ;;
esac
export AEROSPATIAL_SDK="${AEROSPATIAL_SDK:-$sdk}"
export AEROSPATIAL_NATIVE_PROBE="$PWD/build-native/aerospatial-native-probe"
export AEROSPATIAL_WIRE_PROBE="$PWD/build-native/aerospatial-wire-probe"
export AEROSPATIAL_QOS_PROBE="$PWD/build-native/aerospatial-qos-probe"
# This is software parity. No physical accelerator qualification is implied.
export NUMBA_ENABLE_CUDASIM="${NUMBA_ENABLE_CUDASIM:-1}"
python3 Scripts/Validation/run-regression-suite.py all
python3 -m aerospatial_tools validate Fixtures/session.jsonl
python3 -m aerospatial_tools validate "$SCENARIO"
python3 -m aerospatial_tools audit "$SCENARIO"
