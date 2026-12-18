#!/usr/bin/env python3
"""Fail-closed inspection of manually collected physical bench evidence.

No flags or fixture can prove the measurements came from real hardware.
The program checks structural completeness, constraints, and numerical bounds.
It deliberately cannot grant flight or gimbal permissions.
"""

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path


REQUIRED_STRING = ("device_model", "ios_version", "dji_sdk_version", "aircraft_firmware")
REQUIRED_TRUE = ("physical_device", "propellers_removed", "manual_controller_ready",
                 "sdk_linked", "sdk_registered", "verified_mavic_air_2",
                 "manual_stop_observed", "disconnect_stopped_video")
COUNTERS = ("encoded_callbacks", "complete_access_units", "decoded_pixel_buffers")


def measured_number(value, *, low=0, high=2**53-1):
    return (type(value) in (int, float) and low <= value <= high
            and (type(value) is int or math.isfinite(value)))


def audit(record: object) -> list[str]:
    if not isinstance(record, dict):
        return ["Evidence must be a JSON object"]
    problems: list[str] = []
    if record.get("simulated", False) is not False or record.get("synthetic", False) is not False:
        problems.append("Synthetic or ambiguous input is not physical evidence")
    for key in REQUIRED_STRING:
        if not isinstance(record.get(key), str) or not record[key].strip():
            problems.append(f"Missing {key}")
    if record.get("device_model") != "DJI Mavic Air 2":
        problems.append("Aircraft must be explicitly identified as DJI Mavic Air 2")
    if record.get("dji_sdk_version") != "4.16.2":
        problems.append("SDK version must match the pinned 4.16.2 build")
    for key in REQUIRED_TRUE:
        if record.get(key) is not True:
            problems.append(f"Gate not observed: {key}")
    for key in COUNTERS:
        value = record.get(key)
        if type(value) is not int or value < 30:
            problems.append(f"Insufficient real observations: {key} must be >= 30")
    if all(type(record.get(k)) is int for k in COUNTERS):
        if record["decoded_pixel_buffers"] > record["complete_access_units"]:
            problems.append("Decoded pixel buffers exceed submitted access units")
    for key in ("queue_p95_ms", "decode_p95_ms", "decode_p99_ms", "peak_rss_mb"):
        value = record.get(key)
        if not measured_number(value) or (key == "peak_rss_mb" and value == 0):
            problems.append(f"Missing or non-finite measured value: {key}")
    if measured_number(record.get("decode_p95_ms")) and measured_number(record.get("decode_p99_ms")):
        if record["decode_p99_ms"] < record["decode_p95_ms"]:
            problems.append("p99 cannot be less than p95")
    for key in ("evidence_log_sha256", "operator_review"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            problems.append(f"Missing provenance: {key}")
    digest = record.get("evidence_log_sha256")
    if isinstance(digest, str) and (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
        problems.append("Evidence log SHA-256 must be lowercase hex")
    if record.get("camera_capture_clock_verified") is True:
        skew = record.get("measured_capture_clock_uncertainty_ms")
        if not measured_number(skew):
            problems.append("Capture clock verification requires measured uncertainty")
    return problems


RECONNECT_TIMES = ('link_lost_ns','cleared_ns','link_restored_ns','keyframe_ns',
                   'fresh_video_ns','fresh_telemetry_ns')


def audit_reconnect(record: object) -> list[str]:
    """Numerical and provenance-field checks only; no device attestation."""
    if not isinstance(record,dict) or record.get('reconnect_schema')!='aerospatial.video-reconnect/1':
        return ['Missing or unsupported reconnect evidence schema']
    trials=record.get('reconnect_trials')
    if not isinstance(trials,list) or not 3<=len(trials)<=12:
        return ['Require 3–12 distinct physical reconnect trials']
    result=[]
    previous=0
    for number,trial in enumerate(trials,1):
        problems=[]
        if not isinstance(trial,dict):
            result.append(f'Trial {number}: invalid record')
            continue
        raw=[trial.get(k) for k in RECONNECT_TIMES]
        if any(type(v) is not str or re.fullmatch(r'[1-9][0-9]{0,18}',v) is None for v in raw):
            result.append(f'Trial {number}: require monotonic decimal-string host timestamps')
            continue
        lost,cleared,restored,keyframe,video,telemetry=map(int,raw)
        if (max(lost,cleared,restored,keyframe,video,telemetry)>=2**63 or
                not previous<lost<=cleared<restored<=keyframe<=video or telemetry<restored):
            problems.append('invalid event order, bounds or overlapping trial')
        if not 0<=cleared-lost<=2_000_000_000:
            problems.append('clearing stale state exceeded 2 s')
        if restored-cleared<1_000_000_000:
            problems.append('observe the cleared state for at least 1 s before reconnect')
        if not 0<=video-restored<=10_000_000_000 or not 0<=telemetry-restored<=10_000_000_000:
            problems.append('fresh video and telemetry required within 10 s of reconnect')
        for key in ('stale_video_published','stale_telemetry_published'):
            if type(trial.get(key)) is not int or trial[key]!=0:
                problems.append(f'{key} must be measured zero')
        for key in ('video_from_new_keyframe','telemetry_from_new_observation'):
            if trial.get(key) is not True:
                problems.append(f'{key} not established by the reviewed log')
        previous=max(previous,video,telemetry)
        result.extend(f'Trial {number}: {problem}' for problem in problems)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate collected Mavic Air 2 bench evidence")
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--log", type=Path, help="Match the raw evidence log against its declared SHA-256")
    parser.add_argument("--require-reconnect",action="store_true",help="Check three or more ordered reconnect trials and require the raw log")
    args = parser.parse_args()
    try:
        record = json.loads(args.evidence.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"BLOCKED: unable to read evidence: {error}")
        return 2
    problems = audit(record)
    if args.require_reconnect:
        problems.extend(audit_reconnect(record))
        if not args.log:
            problems.append('Strict reconnect evidence requires --log')
    if args.log:
        digest = hashlib.sha256()
        try:
            with args.log.open("rb") as source:
                for block in iter(lambda: source.read(1048576), b""):
                    digest.update(block)
        except OSError as error:
            print(f"BLOCKED: unable to read log: {error}")
            return 2
        if not isinstance(record, dict) or record.get("evidence_log_sha256") != digest.hexdigest():
            problems.append("Raw log digest mismatches evidence")
    if problems:
        print("BLOCKED: physical preflight evidence is incomplete")
        for problem in problems:
            print(" -", problem)
        return 2
    if not args.log:
        print("Structural check only. Raw log digest was not verified.")
    report=dict(structure=True,digest_matched=bool(args.log),performance=None,attestation=False)
    if args.require_reconnect:
        report['reconnect_trials_checked']=len(record['reconnect_trials'])
    print(json.dumps(report))
    print("This is not proof of measurement authenticity, flightworthiness, or calibrated SLAM.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
