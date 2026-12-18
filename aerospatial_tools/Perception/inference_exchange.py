"""Bounded numerical data exchange inside a private inference job directory.

The worker protocol carries no paths or pickled Python objects. Filenames
are fixed, payload length and digest are checked before numerical use, and
the caller owns the directory's lifetime.
"""

from dataclasses import fields
from hashlib import sha256
import json
from math import prod
import os
from pathlib import Path
import re
import stat

import numpy as np

_DIGEST=re.compile(r'[a-f0-9]{64}\Z')
_INPUT=('input.bin','u8',np.dtype('u1'))
_OUTPUT=('result.bin','f32le',np.dtype('<f4'))
_MAX_OUTPUT_ELEMENTS=20_000_000


def _checked_count(layout,shape,maximum=None):
    if not isinstance(shape,(list,tuple)) or any(type(size) is not int or size<1 for size in shape):
        raise ValueError('invalid numerical exchange shape')
    if layout is _INPUT:
        if (len(shape) not in (2,3) or max(shape[:2])>4096
                or len(shape)==3 and shape[2]!=3):
            raise ValueError('invalid inference image dimensions')
    else:
        if (type(maximum) is not int or not 1<=maximum<=_MAX_OUTPUT_ELEMENTS
                or len(shape)>64 or prod(shape)>maximum):
            raise ValueError('inference result exceeds declared element bound')
    return prod(shape)


def _write(folder,layout,array,maximum=None):
    name,kind,dtype=layout
    if type(array) is not np.ndarray or array.dtype!=dtype:
        # A big-endian native float32 output is normalized to the protocol's
        # byte order, with no loss of precision or format widening.
        if not (layout is _OUTPUT and type(array) is np.ndarray and array.dtype==np.dtype('f4')):
            raise ValueError('invalid inference numerical type')
    _checked_count(layout,array.shape,maximum)
    if layout is _OUTPUT and not np.isfinite(array).all():
        raise ValueError('non-finite inference result')
    view=memoryview(np.ascontiguousarray(array,dtype=dtype).reshape(-1)).cast('B')
    with (Path(folder)/name).open('xb') as stream:
        if stream.write(view)!=view.nbytes:
            raise OSError('short write to private inference exchange')
    return dict(dtype=kind,shape=list(array.shape),sha256=sha256(view).hexdigest())


def _read(folder,layout,description,maximum=None):
    name,kind,dtype=layout
    if (type(description) is not dict or set(description)!={'dtype','shape','sha256'}
            or description['dtype']!=kind or type(description['sha256']) is not str
            or _DIGEST.fullmatch(description['sha256']) is None):
        raise ValueError('invalid inference numerical receipt')
    shape=description['shape']
    count=_checked_count(layout,shape,maximum)
    size=count*dtype.itemsize
    path=Path(folder)/name
    if path.is_symlink():
        raise ValueError('linked file in private inference exchange')
    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_BINARY',0)
    with os.fdopen(os.open(path,flags),'rb') as stream:
        details=os.fstat(stream.fileno())
        if not stat.S_ISREG(details.st_mode) or details.st_size!=size:
            raise ValueError('wrong inference numerical file length')
        payload=bytearray(size)
        read=stream.readinto(payload)
        if read!=size or stream.read(1):
            raise ValueError('inference numerical file changed during read')
    if sha256(payload).hexdigest()!=description['sha256']:
        raise ValueError('inference numerical file differs from its pinned receipt')
    result=np.frombuffer(payload,dtype=dtype,count=count).reshape(shape)
    if layout is _OUTPUT and not np.isfinite(result).all():
        raise ValueError('non-finite worker response')
    return result if layout is _INPUT else result.astype(np.float32,copy=False)


def write_input(folder,image):
    return _write(folder,_INPUT,image)


def open_input(folder,description):
    return _read(folder,_INPUT,description)


def write_output(folder,tensor,*,max_elements):
    return _write(folder,_OUTPUT,tensor,max_elements)


def open_output(folder,description,*,max_elements):
    return _read(folder,_OUTPUT,description,max_elements)


def open_result(folder,record,*,generation,max_elements,preference,artifact):
    """Authenticate a current response against the originally admitted request."""
    from aerospatial_tools.accelerator_scheduler import DispatchReceipt
    from aerospatial_tools.onnx_inference import InferenceSummary

    r=json.loads(record)
    if (type(r) is dict and set(r)=={'schema','generation','code','message'}
            and r['schema']=='aerospatial.inference-error/1' and r['generation']==generation):
        from aerospatial_tools.process_memory import HardResourceLimitUnavailable, ResourceBudgetExceeded
        outcomes={'authority':HardResourceLimitUnavailable,'shared_budget':ResourceBudgetExceeded,
                  'permission':PermissionError,'deadline':TimeoutError,'memory':MemoryError,
                  'contract':ValueError,'runtime':RuntimeError}
        if type(r['code']) is not str or r['code'] not in outcomes or type(r['message']) is not str or len(r['message'])>512:
            raise ValueError('invalid inference worker error receipt')
        raise outcomes[r['code']](r['message'])
    if (type(r) is not dict or set(r)!={'schema','generation','tensor','summary','dispatch'}
            or r['schema']!='aerospatial.inference-result/1' or r['generation']!=generation):
        raise ValueError('foreign or stale inference worker result')
    d,s=r['dispatch'],r['summary']
    if (type(d) is not dict or set(d)!={field.name for field in fields(DispatchReceipt)}
            or type(s) is not dict or set(s)!={field.name for field in fields(InferenceSummary)}):
        raise ValueError('invalid inference worker receipts')
    backend=d['backend']
    if type(backend) is not str or backend not in preference:
        raise ValueError('worker used an unrequested backend')
    provider,runtime={
        'cpu':('OpenCV CPU','opencv-dnn-cpu'),
        'gpu':('CUDAExecutionProvider','onnxruntime-CUDAExecutionProvider'),
        'npu':('QNNExecutionProvider','onnxruntime-QNNExecutionProvider'),
    }[backend]
    if (d['provider']!=provider or s['runtime']!=runtime or d['physical_qualification'] is not False
            or not isinstance(d['unavailable'],list)
            or tuple(d['unavailable'])!=tuple(preference[:preference.index(backend)])
            or type(d['execution_events']) is not int
            or (d['execution_events']!=0 if backend=='cpu' else d['execution_events']<1)
            or type(d['elapsed_ns']) is not int or type(s['elapsed_ns']) is not int
            or not 0<=d['elapsed_ns']==s['elapsed_ns']<2**63
            or s['model_id']!=artifact.identifier or s['revision']!=artifact.revision):
        raise ValueError('inference worker result contradicts its admitted request')
    result=open_output(folder,r['tensor'],max_elements=max_elements)
    if (result.nbytes>artifact.memory_bytes or s['output_shape']!=list(result.shape)
            or s['output_sha256']!=r['tensor']['sha256']
            or type(s['output_minimum']) not in (int,float) or type(s['output_maximum']) not in (int,float)
            or s['output_minimum']!=float(result.min()) or s['output_maximum']!=float(result.max())):
        raise ValueError('inference tensor differs from its verified summary')
    d['unavailable']=tuple(d['unavailable'])
    s['output_shape']=tuple(s['output_shape'])
    return result,InferenceSummary(**s),DispatchReceipt(**d)
