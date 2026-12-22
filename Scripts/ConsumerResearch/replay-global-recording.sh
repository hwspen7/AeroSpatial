#!/bin/bash
# Offline reconstruction. Keep the input archive read-only.
set -euo pipefail
if [[ "$#" -ne 2 ]]; then
    echo "Usage: $0 FLIGHT_ARCHIVE NEW_OUTPUT" >&2
    exit 2
fi
archive="$(cd "$1" && pwd)"
target="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
if [[ -e "$target" || -L "$target" ]]; then
    echo "Output already exists" >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
umask 077
legacy="${AEROSPATIAL_VISION_PYTHON:-$(dirname "$archive")/vision-env/bin/python}"
global="${AEROSPATIAL_MAPPING_PYTHON:-python3.12}"
"$legacy" -c 'import cv2, numpy'
"$global" -c 'import cv2, numpy, scipy'
scratch="$(mktemp -d)"
trap 'rm -f "$scratch/restored.json"; rmdir "$scratch"' EXIT
"$legacy" -m aerospatial_tools.Observation.offline_multiview_map "$archive" "$scratch/restored.json"
"$global" -m aerospatial_tools.Observation.offline_global_map "$archive" "$target" --restored "$scratch/restored.json"
