"""Inspect passive diagnostics and recorded DJI pitch response without issuing commands."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from aerospatial_tools.digest import file_sha256
from aerospatial_tools.events import read_events


def number(value, low, high):
    return (type(value) in (int, float) and low <= value <= high
            and (type(value) is int or math.isfinite(value)))


def check_profile(data, minimum_seconds):
    """A collection coverage check. No inference of power, model accuracy or provenance."""
    if not isinstance(data, dict) or not number(minimum_seconds, 1, 86400):
        raise ValueError('invalid diagnostic input')
    p = data.get('session_profile')
    if (data.get('source') != 'DJI MSDK V4' or data.get('physical_aircraft_connected') is not True
            or data.get('headphone_motion_active') is not True or not isinstance(p, dict)
            or data.get('evidence_class') != 'device_observation_not_attestation'):
        raise ValueError('connected DJI and headphone observations required')
    keys = ('decoded_frames_accepted', 'decoder_decoded', 'decoder_submitted', 'complete_access_units')
    for key in keys:
        if type(data.get(key)) is not int or data[key] < 30:
            raise ValueError('insufficient video observations')
    if not isinstance(p.get('window_id'), str) or not p['window_id'].strip() or data.get('window_id') != p['window_id']:
        raise ValueError('missing or mixed sampling windows')
    start, end = p.get('video_start'), p.get('video_end')
    for row in (start, end, [data[k] for k in keys]):
        if (not isinstance(row, list) or len(row) != 4 or
                any(type(n) is not int or not 0 <= n < 2**64 for n in row) or row != sorted(row)):
            raise ValueError('inconsistent video counters')
    delta = [b-a for a,b in zip(start,end)]
    if (delta != sorted(delta) or delta[0] < 30 or any(n > data[k] for n,k in zip(end,keys))):
        raise ValueError('video counts do not cover the sampling window')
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
    # SessionProfile measures duration from the first to the last sample.
    # Every interval is at least one second and one interval equals max_gap.
    intervals, max_gap = total - 1, p['max_sample_gap_s']
    slack = 1e-6 * max(1., duration)
    if not max_gap + intervals - 1 - slack <= duration <= max_gap * intervals + slack:
        raise ValueError('sampling duration contradicts interval count or maximum gap')
    if (type(p.get('video_intervals')) is not int or p['video_intervals'] != total-1
            or type(p.get('video_interruptions')) is not int or p['video_interruptions'] != 0
            or not total-1 <= delta[0] <= 240*duration
            or type(p['process_peak_rss_bytes']) is not int):
        raise ValueError('missing or inconsistent video intervals')
    for key in ('paired_fresh_samples', 'fresh_gimbal_samples'):
        if type(p.get(key)) is not int or not .95*total <= p[key] <= total:
            raise ValueError('insufficient fresh samples for ' + key)
    return dict(structure=True, attestation=False, provenance_reviewed=False,
                performance=(counts[3] == 0 and delta[0] >= .95*delta[2]),
                window_id=p['window_id'], video_counts=delta, seconds=duration, samples=total, hot_samples=sum(counts[2:]),
                peak_rss_bytes=p['process_peak_rss_bytes'], mean_cpu_cores=p['mean_cpu_cores'])


def check_response(path, *, tolerance_deg, deadline_s):
    """Conservative isolated-step review. Two distinct post-command measurements required."""
    if not number(tolerance_deg, .01, 5) or not number(deadline_s, .05, 10):
        raise ValueError('invalid review limits')
    session, last_time, latest, pending, ended = None, -1, None, None, False
    completed, max_age, max_error = 0, 0., 0.
    armed, head, used, ack, settled = False, None, set(), None, 0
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
        if pending and last_time - pending[0] > deadline_s:
            raise ValueError('missed confirmation deadline')
        if event.kind == 'arm':
            if armed or event.source != 'app':
                raise ValueError('ambiguous authorization')
            armed = True
        elif event.kind == 'head':
            stamp = values.get('sensor_uptime')
            if (event.source != 'airpods' or not number(stamp, max(0, last_time-.4), last_time)
                    or (head is not None and stamp <= head)
                    or not all(number(values.get(k), -360, 360) for k in ('yaw','pitch','roll'))):
                raise ValueError('invalid independent motion sample')
            head = stamp
        elif event.kind == 'gimbal_command':
            target, issued = values.get('target_pitch'), values.get('command_uptime')
            identity = values.get('generation'), values.get('ticket')
            if (not armed or pending or not number(target, -85, 0)
                    or not all(number(n, 0, 2**53-1) and int(n) == n for n in identity)
                    or identity in used or not number(issued, last_time-.05, last_time)
                    or latest is None or not 0 <= issued-latest[0] <= .5
                    or abs(latest[1]-target) <= 2*tolerance_deg
                    or head is None or head != values.get('head_timestamp') or not 0 <= issued-head <= .4):
                raise ValueError('authorized isolated step and fresh head and baseline required')
            used.add(identity)
            pending, ack, settled = (issued, target, identity), None, 0
        elif event.kind == 'gimbal_ack':
            if (not pending or ack is not None or values.get('target_pitch') != pending[1]
                    or values.get('command_uptime') != pending[0]
                    or (values.get('generation'), values.get('ticket')) != pending[2]):
                raise ValueError('unpaired callback')
            ack = last_time
        elif event.kind == 'telemetry' and 'gimbal_pitch' in values:
            stamp, pitch = values.get('gimbal_uptime'), values['gimbal_pitch']
            if not number(stamp, max(0, last_time-.5), last_time) or not number(pitch, -180, 180):
                raise ValueError('invalid gimbal observation')
            if latest and stamp <= latest[0]:
                if latest == (stamp, pitch):
                    continue
                raise ValueError('inconsistent gimbal clock')
            latest = stamp, pitch
            if pending and stamp > pending[0]:
                error = abs(pitch-pending[1])
                settled = settled+1 if error <= tolerance_deg else 0
        elif event.kind in ('disarm', 'session_end'):
            if pending:
                raise ValueError('missing callback or sustained pitch readback')
            latest, head, armed = None, None, False
            ended = event.kind == 'session_end'
        if pending and ack is not None and settled >= 2:
            completed += 1
            max_age = max(max_age, last_time - pending[0])
            max_error = max(max_error, error)
            pending = None
    if not ended or not completed:
        raise ValueError('no complete measured pitch steps')
    return dict(attestation=False, confirmed_steps=completed, max_confirmation_s=max_age, max_final_error_deg=max_error)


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
