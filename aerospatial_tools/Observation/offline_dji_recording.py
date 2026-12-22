"""Read physical DJI Fly recordings without inventing callback or exposure times."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path


def _number(row, field):
    try:
        value = float(row.get(field, ""))
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) else None


def parse_record(row, source_row):
    """Translate documented fields, preserving the log clock and coarse UTC label."""
    clock = _number(row, "Clock:offsetTime")
    lat = _number(row, "IMU_ATTI(0):Latitude")
    lon = _number(row, "IMU_ATTI(0):Longitude")
    try:
        utc = datetime.fromisoformat(row["GPS:dateTimeStamp"].replace("Z", "+00:00"))
        if utc.tzinfo is None:
            return None
        utc = utc.astimezone(timezone.utc)
    except (KeyError, ValueError, AttributeError):
        return None
    if clock is None or lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    if lat == lon == 0:
        return None
    return {
        "source_row": source_row,
        "log_clock_s": clock,
        "reported_utc": utc.isoformat(),
        "reported_latitude_deg": lat,
        "reported_longitude_deg": lon,
        "reported_relative_height": _number(row, "IMU_ATTI(0):relativeHeight:C"),
        "reported_roll": _number(row, "IMU_ATTI(0):roll:C"),
        "reported_pitch": _number(row, "IMU_ATTI(0):pitch:C"),
        "reported_yaw": _number(row, "IMU_ATTI(0):yaw:C"),
        "reported_satellites": _number(row, "IMU_ATTI(0):numSats"),
        "source": "datcon-derived-dji-fly-log",
        "position_validity": "numeric-range-only",
    }


def read_full_source(stream):
    """Yield every source field, preserving blank strings and absent trailing cells."""
    reader = csv.reader(stream)
    columns = next(reader, None)
    if not columns or any(not name for name in columns) or len(set(columns)) != len(columns):
        raise ValueError("missing or ambiguous source header")

    def records():
        for source_row, values in enumerate(reader, start=1):
            if len(values) > len(columns):
                raise ValueError("source row exceeds declared columns")
            fields = {key: values[i] if i < len(values) else None for i, key in enumerate(columns)}
            yield {"source_row": source_row, "fields": fields}

    return columns, records()


def export_full_source(source, output):
    """All owner-submitted CSV columns are available to downstream observation readers."""
    with source.open(newline="", encoding="utf-8-sig") as stream:
        columns, rows = read_full_source(stream)
        count = 0
        absent = 0
        blank = 0
        with output.open("x", encoding="utf-8") as destination:
            destination.write(json.dumps({"kind": "source_schema", "columns": columns,
                                          "source_sha256": _digest(source)}, allow_nan=False) + "\n")
            for row in rows:
                count += 1
                absent += sum(value is None for value in row["fields"].values())
                blank += sum(value == "" for value in row["fields"].values())
                destination.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
    return {"rows": count, "columns": len(columns), "absent_cells": absent,
            "blank_cells": blank, "source_sha256": _digest(source)}


def matching_observations(rows, start, duration):
    if start.tzinfo is None or not math.isfinite(duration) or duration <= 0:
        raise ValueError("invalid video interval")
    end = start + timedelta(seconds=duration)
    return [row for row in rows if row is not None and
            start <= datetime.fromisoformat(row["reported_utc"]) < end]


def _digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inspect_recording(directory, video_timeline):
    manifest = json.loads((directory / "manifest.json").read_text())
    for name in ("video.mp4", "telemetry.dat", "telemetry.csv"):
        expected = manifest["files"][name]
        path = directory / name
        if path.is_symlink() or path.stat().st_size != expected["bytes"] or _digest(path) != expected["sha256"]:
            raise ValueError("source identity mismatch: " + name)
    timeline = json.loads(video_timeline.read_text())
    if timeline["source_sha256"] != manifest["files"]["video.mp4"]["sha256"]:
        raise ValueError("video timeline source identity mismatch")
    pts = timeline["presentation_seconds"]
    if not pts or any(type(x) not in (float, int) or not math.isfinite(x) for x in pts):
        raise ValueError("empty/invalid frame timeline")
    if any(b <= a for a, b in zip(pts, pts[1:])):
        raise ValueError("unordered or duplicate frame timestamps")
    start = datetime.fromisoformat(manifest["video_creation_utc"].replace("Z", "+00:00"))
    duration = float(manifest["video_duration_s"])
    rows = []
    seen = 0
    with (directory / "telemetry.csv").open(newline="", encoding="utf-8-sig") as stream:
        for seen, row in enumerate(csv.DictReader(stream), start=1):
            item = parse_record(row, seen)
            if item is not None:
                rows.append(item)
    selected = matching_observations(rows, start, duration)
    if not selected:
        raise ValueError("no observed telemetry timestamp overlaps video metadata interval")
    offsets = [datetime.fromisoformat(row["reported_utc"]).timestamp() - row["log_clock_s"] for row in selected]
    report = {
        "status": 1,
        "scope": "offline-source-intake-only",
        "source_kind": "submitted-physical-recording",
        "decoded_video_frames": len(pts),
        "video_pts_span_s": pts[-1] - pts[0],
        "log_rows": seen,
        "numeric_position_rows": len(rows),
        "overlapping_utc_label_rows": len(selected),
        "observed_clock_offset_spread_s": max(offsets) - min(offsets),
        "timing_semantics": "container-creation-time-plus-presentation-time vs coarse reported log UTC; not exposure or callback time",
        "independent_reference": 0,
        "cross_modal_calibration": 0,
        "validated_fusion": 0,
        "metric_map": 0,
        "source_hashes": manifest["files"],
    }
    return report, selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("video_timeline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--all-source-output", type=Path)
    args = parser.parse_args()
    report, selected = inspect_recording(args.recording, args.video_timeline)
    if args.all_source_output is not None:
        report["full_source"] = export_full_source(args.recording / "telemetry.csv", args.all_source_output)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump({"report": report, "observations": selected}, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
