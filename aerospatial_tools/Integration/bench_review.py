"""Inspect passive diagnostics and recorded DJI pitch response without issuing commands."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from aerospatial_tools.digest import file_sha256
from aerospatial_tools.events import read_events


def number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def check_profile(data, minimum_seconds):
    """A collection coverage check. No inference of power, model accuracy or provenance."""
    if not isinstance(data, dict) or not number(minimum_seconds, 1, 86400):
        raise ValueError('invalid diagnostic input')
    p = data.get('session_profile')
    if (data.get('source') != 'DJI MSDK V4' or data.get('physical_aircraft_connected') is not True
            or data.get('headphone_motion_active') is not True or not isinstance(p, dict)
            or data.get('evidence_class') != 'device_observation_not_attestation'):
        raise ValueError('connected DJI and headphone observations required')
    for key in ('decoded_frames_accepted', 'decoder_decoded', 'complete_access_units'):
        if type(data.get(key)) is not int or data[key] < 30:
            raise ValueError('insufficient video observations')
    counts = p.get('thermal_samples')
    if (not isinstance(counts, list) or len(counts) != 4 or
            any(type(n) is not int or n < 0 for n in counts) or
            type(p.get('sample_errors')) is not int or p['sample_errors'] != 0):
        raise ValueError('thermal sampling incomplete')
    duration = p.get('duration_s')
    total = sum(counts)
    if (not number(duration, minimum_seconds, 86400) or not number(p.get('max_sample_gap_s'), 1, 2)
            or not duration/2 + 1 <= total <= math.floor(duration) + 1
            or not number(p.get('mean_cpu_cores'), 0, 1024)
            or not number(p.get('process_peak_rss_bytes'), 1, 2**50)):
        raise ValueError('incomplete profile or sampling interruption')
    for key in ('paired_fresh_samples', 'fresh_gimbal_samples'):
        if type(p.get(key)) is not int or not .95*total <= p[key] <= total:
            raise ValueError('insufficient fresh samples for ' + key)
    return dict(seconds=duration, samples=total, hot_samples=sum(counts[2:]),
                peak_rss_bytes=p['process_peak_rss_bytes'], mean_cpu_cores=p['mean_cpu_cores'])


def check_response(path, *, tolerance_deg, deadline_s):
    """Conservative isolated-step review. Two distinct post-command measurements required."""
    if not number(tolerance_deg, .01, 5) or not number(deadline_s, .05, 10):
        raise ValueError('invalid review limits')
    session, last_time, latest, pending, ended = None, -1, None, None, False
    completed, max_age, max_error = 0, 0., 0.
    for index, event in enumerate(read_events(path)):
        if index == 0:
            if event.kind != 'session_start' or not event.session_id:
                raise ValueError('versioned session start required')
            session = event.session_id
        if (event.session_id != session or event.sequence != index or event.uptime < last_time
                or ended or (index and event.kind == 'session_start')):
            raise ValueError('non-contiguous or mixed session')
        last_time = event.uptime
        values = event.fields
        if event.source == 'simulator' or event.kind in ('mode', 'command_timeout', 'gimbal_error'):
            raise ValueError('source change, simulator or command failure')
        if event.kind in ('telemetry', 'gimbal_command', 'gimbal_ack') and event.source != 'dji':
            raise ValueError('DJI records required')
        if event.kind == 'gimbal_command':
            target = values.get('target_pitch')
            if (pending or not number(target, -85, 0) or latest is None or last_time-latest[0] > .5
                    or abs(latest[1]-target) <= 2*tolerance_deg
                    or not number(values.get('head_timestamp'), last_time-.4, last_time)):
                raise ValueError('isolated pitch step and fresh baseline required')
            pending = (last_time, target)
            acknowledged = False
            settled = 0
        elif event.kind == 'gimbal_ack':
            if (not pending or acknowledged or values.get('target_pitch') != pending[1]
                    or not number(values.get('command_uptime'), pending[0]-.05, pending[0])
                    or last_time-pending[0] > deadline_s):
                raise ValueError('unpaired or delayed callback')
            acknowledged = True
        elif event.kind == 'telemetry' and 'gimbal_pitch' in values:
            stamp, pitch = values.get('gimbal_uptime'), values['gimbal_pitch']
            if not number(stamp, max(0, last_time-.5), last_time) or not -180 <= pitch <= 180:
                raise ValueError('invalid gimbal observation')
            if latest and stamp <= latest[0]:
                if latest == (stamp, pitch):
                    continue  # cached values do not provide fresh evidence
                raise ValueError('inconsistent gimbal clock')
            latest = stamp, pitch
            if pending and stamp > pending[0]:
                age = stamp-pending[0]
                if age > deadline_s:
                    raise ValueError('no timely measured response')
                error = abs(pitch-pending[1])
                settled = settled+1 if error <= tolerance_deg else 0
                if settled >= 2 and acknowledged:
                    completed += 1
                    max_age = max(max_age, age)
                    max_error = max(max_error, error)
                    pending = None
        elif event.kind in ('disarm', 'session_end'):
            if pending:
                raise ValueError('missing callback or sustained pitch readback')
            latest = None
            ended = event.kind == 'session_end'
    if not ended or not completed:
        raise ValueError('no complete measured pitch steps')
    return dict(confirmed_steps=completed, max_confirmation_s=max_age, max_final_error_deg=max_error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    profile = commands.add_parser('profile')
    profile.add_argument('--seconds', type=float, required=True)
    response = commands.add_parser('response')
    response.add_argument('--tolerance-deg', type=float, required=True)
    response.add_argument('--deadline-s', type=float, required=True)
    for command in (profile, response):
        command.add_argument('path', type=Path)
    args = parser.parse_args()
    try:
        digest = file_sha256(args.path)
        if args.mode == 'profile':
            result = check_profile(json.loads(args.path.read_text(encoding='utf-8')), args.seconds)
        else:
            result = check_response(args.path, tolerance_deg=args.tolerance_deg, deadline_s=args.deadline_s)
        if file_sha256(args.path) != digest:
            raise ValueError('evidence changed during review')
        print(json.dumps(dict(review=args.mode, sha256=digest, measurements=result, attestation=False)))
    except (ValueError, OSError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
