"""Trusted ONNX contained-worker entry; parent owns the deadline and job directory."""

from dataclasses import asdict
import json
from pathlib import Path
import re
from time import perf_counter_ns

from aerospatial_tools.accelerator_scheduler import ScheduledONNXRunner
from aerospatial_tools.model_catalog import ModelArtifact, ModelCatalog
from aerospatial_tools.process_memory import HardResourceLimitUnavailable, ResourceBudget, ResourceBudgetExceeded

_GENERATION=re.compile(r'[0-9a-f]{32}\Z')
_REQUEST_FIELDS={'schema','generation','image','decoded','model','runner','authority'}
_RUNNER_FIELDS={'channels','height','width','preference','host_workspace_bytes',
                'device_workspace_bytes','max_output_elements','deadline_ms'}


def handle_request(payload):
    started=perf_counter_ns()
    request=json.loads(payload)
    if (type(request) is not dict or set(request)!=_REQUEST_FIELDS
            or request['schema']!='aerospatial.inference-request/1'
            or type(request['generation']) is not str or _GENERATION.fullmatch(request['generation']) is None
            or type(request['decoded']) is not bool or type(request['model']) is not dict
            or type(request['runner']) is not dict or set(request['runner'])!=_RUNNER_FIELDS):
        raise ValueError('invalid trusted inference job')
    try:
        return _execute(request,started)
    except (ValueError,TimeoutError,MemoryError,ResourceBudgetExceeded,HardResourceLimitUnavailable,
            PermissionError,RuntimeError) as exc:
        classifications=(
            (HardResourceLimitUnavailable,'authority'),(ResourceBudgetExceeded,'shared_budget'),
            (PermissionError,'permission'),(TimeoutError,'deadline'),(MemoryError,'memory'),
            (ValueError,'contract'),(RuntimeError,'runtime'),
        )
        code=next(name for kind,name in classifications if isinstance(exc,kind))
        return json.dumps(dict(schema='aerospatial.inference-error/1',generation=request['generation'],
                               code=code,message=str(exc)[:512]),
                          allow_nan=False,separators=(',',':')).encode('utf-8')


def _execute(request,started):
    budget=None if request['authority'] is None else ResourceBudget.from_worker_scope(request['authority'])
    from .inference_exchange import open_input, write_output
    folder=Path.cwd()
    artifact=ModelArtifact(**request['model'])
    if artifact.relative_path!='model.onnx' or artifact.backend!='onnx':
        raise ValueError('inference worker can only open the staged ONNX artifact')
    catalog=ModelCatalog(folder,maximum_models=1)
    if not 0<catalog._file(artifact).stat().st_size<=64*1024**2:
        raise ValueError('inference worker model exceeds the retained byte ceiling')
    catalog.add(artifact)
    runner=ScheduledONNXRunner(catalog,artifact,resource_budget=budget,**request['runner'])
    image=open_input(folder,request['image'])
    tensor,summary=runner._prepare(image,request['decoded'],started)
    if budget is not None:
        ResourceBudget.from_worker_scope(request['authority'])
    description=write_output(folder,tensor,max_elements=request['runner']['max_output_elements'])
    if description['sha256']!=summary.output_sha256:
        raise ValueError('worker result does not match the verified inference receipt')
    return json.dumps(dict(schema='aerospatial.inference-result/1',generation=request['generation'],
                           tensor=description,summary=asdict(summary),dispatch=asdict(runner.last_dispatch)),
                      allow_nan=False,separators=(',',':')).encode('utf-8')
