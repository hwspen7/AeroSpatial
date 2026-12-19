"""Bridge an opt-in iPhone capture-clock clip with independent external calibration."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import numpy as np

from aerospatial_tools.camera_replay import _clock_point, _read_capture_clock, _validate_capture_clock

_RECORD=struct.Struct('<8sQQQQQ')
_RECEIPT=struct.Struct('<8sQQQ')
_MAX_BYTES=256*1024**2
_MAX_FRAMES=4096
_FILES=('clip.asluma','timing.npz','clock.json','provenance.json')


def _translate(path,out):
    previous_capture=previous_receipt=total=0
    shape=None
    receipts,captures=[],[]
    native,clip=sha256(),sha256()
    with path.open('rb') as source,out.open('xb') as target:
        while header:=source.read(_RECORD.size):
            if len(header)!=_RECORD.size:
                raise ValueError('truncated native phone capture header')
            magic,receipt,capture,sequence,w,h=_RECORD.unpack(header)
            total+=len(header)+w*h
            if (magic!=b'ASLCLOCK' or not previous_capture<capture<2**63 or not previous_receipt<receipt<2**63
                    or sequence!=len(captures)+1 or sequence>_MAX_FRAMES
                    or not 16<=w<=4096 or not 16<=h<=2160 or shape not in (None,(w,h)) or total>_MAX_BYTES):
                raise ValueError('invalid phone capture clock continuity, format, size or shape')
            pixels=source.read(w*h)
            if len(pixels)!=w*h:
                raise ValueError('truncated phone luma plane')
            legacy=_RECEIPT.pack(b'ASLUMA01',receipt,w,h)
            native.update(header)
            native.update(pixels)
            clip.update(legacy)
            clip.update(pixels)
            target.write(legacy)
            target.write(pixels)
            previous_capture,previous_receipt,shape=capture,receipt,(w,h)
            captures.append(capture)
            receipts.append(receipt)
    if len(captures)<2:
        raise ValueError('at least two native phone captures are required')
    return native.hexdigest(),clip.hexdigest(),receipts,captures


def _proof(cal,native,clip,receipts,captures):
    if (cal.get('schema')!='aerospatial.phone-capture-calibration/1'
            or cal.get('source_clock')!='arkit-frame-clock'):
        raise ValueError('expected independent iPhone ARKit clock calibration')
    if native!=cal.get('native_sha256'):
        raise ValueError('native capture digest mismatch')
    identity,generation,clock=(cal.get(k) for k in ('capture_id','generation','source_clock'))
    anchors=cal.get('timing_anchors')
    if not isinstance(anchors,list) or len(anchors)!=2:
        raise ValueError('two independent timing anchors are required')
    low,high=map(_clock_point,anchors)
    span,host_span=high[0]-low[0],high[1]-low[1]
    drift=cal.get('drift_bound_ppm')
    if not 0<span or type(drift) is not int or not 0<=drift<=500:
        raise ValueError('invalid camera clock span or drift')
    times,errors=[],[]
    for capture in captures:
        x=capture-low[0]
        if not 0<=x<=span:
            raise ValueError('phone capture clock extrapolation is not allowed')
        q,r=divmod(x*host_span,span)
        times.append(low[1]+q+int(2*r>=span))
        errors.append(max(low[2],high[2])+(min(x,span-x)*drift+999_999)//1_000_000+1)
    proof=dict(schema='aerospatial.camera-capture-clock/1',clip_sha256=clip,clock_domain='host-monotonic',
        source_kind='measured-exposure',source_clock=clock,capture_id=identity,generation=generation,
        calibration=cal.get('calibration'),drift_bound_ppm=drift,timing_anchors=anchors,holdout=cal.get('holdout'),
        frames=[dict(receipt_ns=str(r),source_ns=str(t),sequence=i,capture_id=identity,
                     generation=generation,source_clock=clock) for i,(r,t) in enumerate(zip(receipts,captures),1)])
    if type(proof['calibration']) is not str or not 1<=len(proof['calibration'])<=128:
        raise ValueError('invalid optics calibration identity')
    _validate_capture_clock(proof,clip_digest=clip,receipts=receipts,exposures=times,errors=errors,
                            calibration=proof['calibration'])
    return proof,times,errors


def bridge(native_path,calibration_path,destination):
    calibration=_read_capture_clock(calibration_path)
    # Stage on the target filesystem, then publish only our own files into
    # a new private directory. Never overwrite a destination or source.
    with TemporaryDirectory(prefix='.phone-clock-',dir=destination.parent) as folder:
        staging=Path(folder)
        native,clip,receipts,captures=_translate(native_path,staging/'clip.asluma')
        proof,times,errors=_proof(calibration,native,clip,receipts,captures)
        np.savez(staging/'timing.npz',receipt_ns=np.array(receipts,dtype=np.int64),
                 exposure_ns=np.array(times,dtype=np.int64),uncertainty_ns=np.array(errors,dtype=np.int64))
        (staging/'clock.json').write_text(json.dumps(proof,allow_nan=False),encoding='utf-8')
        (staging/'provenance.json').write_text(json.dumps(dict(hardware_attested=False,raw_native_sha256=native,
              receipt_clock='host-monotonic',documented_source='ARFrame.timestamp')),encoding='utf-8')
        destination.mkdir(mode=0o700)
        completed=[]
        try:
            for name in _FILES:
                source=staging/name
                source.chmod(0o600)
                target=destination/name
                os.link(source,target)
                completed.append(target)
        except OSError:
            for target in completed:
                target.unlink()
            destination.rmdir()
            raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('capture','external_calibration','output'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    try:
        bridge(args.capture,args.external_calibration,args.output)
    except (OSError,ValueError,RecursionError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
