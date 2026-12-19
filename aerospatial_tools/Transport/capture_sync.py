"""Measured-exposure admission for trusted local passive camera producers."""

from hashlib import sha256
import json
import os
from numbers import Integral
from pathlib import Path
import stat
import re

from aerospatial_tools.camera_replay import _validate_capture_clock

MAX_CLOCK_BYTES = 1024 * 1024
_ARCHIVE_SCHEMA = 'aerospatial.camera-archive-clock/1'


def _bounded_file(path, limit, label):
    if Path(path).is_symlink():
        raise ValueError(f'{label} must be a regular nonsymlink file')
    flags = os.O_RDONLY | getattr(os,'O_NONBLOCK',0) | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_BINARY',0)
    fd = os.open(path,flags)
    with os.fdopen(fd,'rb') as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError(f'{label} exceeds capacity or is not a regular nonempty file')
        data = file.read(info.st_size+1)
        final = os.fstat(file.fileno())
        if (len(data) != info.st_size or info.st_mtime_ns != final.st_mtime_ns
                or info.st_ctime_ns != final.st_ctime_ns):
            raise ValueError(f'{label} changed during read')
    return data


def _strict_pairs(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate exposure proof field')
        result[key] = value
    return result


def _reject_nonfinite(_):
    raise ValueError('nonfinite exposure proof field')


def load_live_source(directory, inbox):
    inbox=Path(inbox).resolve(strict=True)
    directory=Path(directory)
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError('expected a host-controlled live proof directory')
    directory=directory.resolve(strict=True)
    if directory.is_relative_to(inbox) or inbox.is_relative_to(directory):
        raise ValueError('live proof directory must be separate from the camera inbox')
    document=json.loads(_bounded_file(directory/'source.json',8192,'live source enrollment'),
                        object_pairs_hook=_strict_pairs,parse_constant=_reject_nonfinite)
    if not isinstance(document,dict) or set(document)!={
            'schema','capture_id','calibration','left_clock','right_clock','imu'}:
        raise ValueError('invalid live source enrollment')
    identifier=lambda value: isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,96}',value)
    if (document['schema']!='aerospatial.live-camera-source/1'
            or any(not identifier(document[key]) for key in ('capture_id','calibration','left_clock'))
            or document['left_clock']=='host-monotonic'
            or document['right_clock'] is not None and (
                not identifier(document['right_clock'])
                or document['right_clock'] in (document['left_clock'],'host-monotonic'))):
        raise ValueError('invalid live source enrollment')
    from aerospatial_tools.Transport.inertial_clock import prepare_inertial_clock
    prepare_inertial_clock(document['imu'],(document['left_clock'],document['right_clock']))
    return directory,document


def check_enrolled_capture(enrolled, measurement, calibration):
    left=measurement.get('left',{})
    right=measurement.get('right',{})
    if (left.get('capture_id')!=enrolled['capture_id']
            or left.get('source_clock')!=enrolled['left_clock']
            or right.get('source_clock')!=enrolled['right_clock']
            or calibration!=enrolled['calibration']):
        raise ValueError('camera proof does not match the enrolled exposure source')


def read_proven_archive(path, archive_limit, *, proof_directory=None):
    """Bundle exact archive bytes and its independent clock record before parsing."""
    path = Path(path)
    proof_path=path.with_suffix('.clock.json')
    if proof_directory is not None:
        proof_path=proof_directory/proof_path.name
    raw = _bounded_file(proof_path,MAX_CLOCK_BYTES,'camera exposure proof')
    try:
        proof = json.loads(raw,object_pairs_hook=_strict_pairs,parse_constant=_reject_nonfinite)
    except RecursionError as exc:
        raise ValueError('exposure proof exceeds nesting limit') from exc
    contents = _bounded_file(path,archive_limit,'camera archive')
    return contents,(proof,sha256(contents).hexdigest())


def proof_for_frames(evidence, frames, calibration):
    proof,digest = evidence
    if not isinstance(proof,dict):
        raise ValueError('expected an exposure proof object')
    right = proof.get('stereo_right')
    if (frames[0].stereo is not None) != isinstance(right,dict):
        raise ValueError('stereo capture requires a separate right-clock proof')
    if right is not None and frames[0].stereo is None:
        raise ValueError('unexpected right-clock proof for single-camera capture')
    def integer_ns(value):
        if isinstance(value,bool) or not isinstance(value,Integral):
            raise ValueError('proven camera clocks require integer nanoseconds')
        return int(value)

    receipts = [integer_ns(frame.receipt_ns) for frame in frames]

    def one(record, observations):
        times = [integer_ns(frame.exposure_ns) for frame in observations]
        uncertainties = [integer_ns(frame.uncertainty_ns) for frame in observations]
        checked,raw = _validate_capture_clock(record,clip_digest=digest,receipts=receipts,
            exposures=times,errors=uncertainties,calibration=calibration,
            schema=_ARCHIVE_SCHEMA,digest_field='archive_sha256')
        return {key:checked[key] for key in ('capture_id','generation','source_clock','maximum_holdout_error_ns')} | dict(
            maximum_uncertainty_ns=max(uncertainties),first_sequence=record['frames'][0]['sequence'],last_sequence=record['frames'][-1]['sequence'],
            source_exposure_ns=list(map(str,raw)),receipt_ns=list(map(str,receipts)),
            first_lower_ns=str(times[0]-uncertainties[0]),last_upper_ns=str(times[-1]+uncertainties[-1]))

    result = dict(hardware_attested=False,archive_sha256=digest,left=one(proof,frames))
    if right is not None:
        before,after = result['left'],one(right,[f.stereo for f in frames])
        if (before['source_clock']==after['source_clock'] or any(before[k]!=after[k]
                for k in ('capture_id','generation','first_sequence','last_sequence'))):
            raise ValueError('left and right exposure proofs require distinct clocks for the same capture')
        result['right'] = after
    return result


def check_continuity(previous, incoming, *, reset=False, recovering=False):
    """Allow a forward hole only for an explicitly lost-state reacquisition."""
    if reset and recovering:
        raise ValueError('recovery across reconnect requires an explicit reset')
    if previous is None:
        if reset:
            raise ValueError('reconnect requires a previous proven capture')
        return
    for side in ('left','right'):
        old,new = previous.get(side),incoming.get(side)
        if old is None and new is None:
            continue
        if (old is None or new is None or new['capture_id']!=old['capture_id']
                or new['source_clock']!=old['source_clock']):
            raise ValueError('capture source changed; start a separate capture session')
        if (new['generation']!=old['generation']+int(reset)
                or (new['first_sequence']<=old['last_sequence'] if recovering else
                    new['first_sequence']!=(1 if reset else old['last_sequence']+1))):
            raise ValueError('capture continuity requires ordered batches and an explicit fresh reconnect')
        if (int(new['receipt_ns'][0])<=int(old['receipt_ns'][-1])
                or int(new['first_lower_ns'])<=int(old['last_upper_ns'])
                or (not reset and int(new['source_exposure_ns'][0])<=int(old['source_exposure_ns'][-1]))):
            raise ValueError('capture exposure, receipt or uncertainty regressed across batches')
