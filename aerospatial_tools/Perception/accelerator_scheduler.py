"""Ordered CPU/GPU/NPU scheduling for local, trusted ONNX vision work."""
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from time import monotonic_ns, perf_counter_ns, sleep
from uuid import uuid4

from aerospatial_tools.onnx_inference import VerifiedONNXRunner
from aerospatial_tools.process_memory import (
    HardResourceLimitUnavailable, ResourceBudgetExceeded, budget_allocation, check_host_budgets,
)

_PROVIDERS={
    'gpu':('CUDAExecutionProvider',{}),
    'npu':('QNNExecutionProvider',{'backend_type':'htp','offload_graph_io_quantization':'0',
                                   'enable_htp_fp16_precision':'0'}),
}
_BACKENDS=frozenset(('cpu',*_PROVIDERS))
_MAX_MODEL_BYTES=64*1024**2
_MAX_PROFILE_BYTES=16*1024**2
_PROCESS_WAIT_POLL_NS=50_000_000


class _Unavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class DispatchReceipt:
    backend: str
    provider: str
    unavailable: tuple[str,...]
    execution_events: int
    elapsed_ns: int
    physical_qualification: bool = False


def _retain_worker_resources(worker,resources):
    """Keep the private capsule and reservations alive until verified teardown."""
    finished=Event()
    def reap():
        while not worker.cleanup():
            sleep(.1)
        try:
            resources.close()
        finally:
            finished.set()
    Thread(target=reap,name='inference-worker-cleanup',daemon=True).start()
    return finished


def require_provider_profile(events,provider):
    """Require profiler-attributed execution for every recorded node kernel."""
    if type(events) is not list:
        raise RuntimeError('invalid execution placement profile')
    observed=[]
    for event in events:
        if (not isinstance(event,dict) or event.get('cat')!='Node' or event.get('ph')!='X' or
                not isinstance(event.get('name'),str) or not event['name'].endswith('_kernel_time')):
            continue
        args=event.get('args')
        observed.append(args.get('provider') if isinstance(args,dict) else None)
    if not observed or any(used!=provider for used in observed):
        raise RuntimeError('execution placement is missing, mixed, or contradicts the requested provider')
    return len(observed)


class _Submission:
    """One admission lane; only its caller may publish the terminal result."""

    def __init__(self):
        self.done=Event()
        self.abandoned=False
        self.value=None
        self.error=None


class ScheduledONNXRunner:
    """Run the first admitted provider; reject invalid work rather than silently retrying.

    Uses OpenCV for CPU and optional ONNX Runtime CUDA/Qualcomm HTP for
    accelerator execution. A receipt reflects runtime-attributed placement;
    external device timing, power and thermal evidence is a separate check.
    Native work runs in a contained process. The caller's deadline covers
    admission, preparation, native work, validation and cleanup. Timed-out
    requests never publish or retry on another provider. If I/O is stalled,
    the single admission lane stays occupied until it returns and is cleaned
    up; a native worker is actively terminated on expiry.
    A supplied shared budget holds host admission through preprocessing,
    model load, execution and publication. Shared accelerator admission
    requires an enforceable, selected-device authority; an ONNX Runtime
    arena preference alone is not a device-wide limit.
    """

    def __init__(self,catalog,artifact,*,channels,height,width,
                 preference=('gpu','npu','cpu'),host_workspace_bytes=256*1024**2,
                 device_workspace_bytes=256*1024**2,max_output_elements=1_000_000,
                 deadline_ms=1000.0,resource_budget=None):
        if (not isinstance(preference,(tuple,list)) or not preference or
                any(type(kind) is not str or kind not in _BACKENDS for kind in preference) or
                len(set(preference))!=len(preference) or
                any(type(value) is not int or not 0<value<=8*1024**3
                    for value in (host_workspace_bytes,device_workspace_bytes)) or
                not isinstance(deadline_ms,(int,float)) or isinstance(deadline_ms,bool) or
                not isfinite(deadline_ms) or not .001<=deadline_ms<=60000):
            raise ValueError('invalid accelerator dispatch policy')
        if (artifact.backend!='onnx' or type(channels) is not int or channels not in (1,3)
                or type(width) is not int or type(height) is not int
                or not 1<=min(height,width)<=max(height,width)<=4096
                or height*width>4096*2160 or type(max_output_elements) is not int
                or not 1<=max_output_elements<=20_000_000):
            raise ValueError('invalid ONNX layout or output bound')
        self._catalog=catalog
        self._artifact=artifact
        self._shape=(channels,height,width)
        self._host_workspace=host_workspace_bytes
        self._device_workspace=device_workspace_bytes
        self._preference=tuple(preference)
        self._deadline=int(deadline_ms*1_000_000)
        self._output_limit=max_output_elements
        self._lock=Lock()
        self._last=None
        self._active=None
        self._resources=resource_budget
        self._cleanup_debt=None
        budget_allocation(self._resources,'scheduled inference',
                          self._host_workspace if self._resources is not None else None)

    @property
    def last_dispatch(self):
        return self._last

    @property
    def resource_budget(self):
        return self._resources

    def infer_video_frame(self,image):
        return self._submit(image,decoded=True)

    def _remaining(self,started):
        ns=self._deadline-(perf_counter_ns()-started)
        if ns<=0:
            raise TimeoutError('scheduled ONNX work exceeded its observed deadline')
        return ns

    def _cpu(self,image,started):
        channels,height,width=self._shape
        runner=VerifiedONNXRunner(self._catalog,self._artifact,channels=channels,height=height,width=width,
                                  max_output_elements=self._output_limit,
                                  maximum_inference_ms=max(1,self._remaining(started)/1_000_000))
        self._remaining(started)
        return runner.infer(image)

    def _require_npu_authority(self):
        from aerospatial_tools.npu_memory_authority import require_npu_memory_authority
        try:
            require_npu_memory_authority(self._device_workspace)
        except HardResourceLimitUnavailable as exc:
            raise _Unavailable(str(exc)) from exc

    @contextmanager
    def _device_admission(self,kind):
        if kind=='npu':
            self._require_npu_authority()
        if self._resources is None:
            yield None
            return
        if kind!='gpu' or self._resources.hard_device_uuid is None:
            raise _Unavailable('no enforceable shared memory authority for the provider')
        from aerospatial_tools.geometry_dispatch import (
            AcceleratorUnavailable, AcceleratorBudgetViolation, CUDAResidencyBudget,
            _CUDA, _physical_cuda, _pinned_cuda_context,
        )
        expected=self._resources.hard_device_uuid
        observed=self._resources.maximum_device_observed_bytes
        policy=None if observed is None else CUDAResidencyBudget(observed)
        with _CUDA, ExitStack() as lease:
            try:
                lease.enter_context(self._resources.reserve(
                    'scheduled CUDA inference',host_bytes=0,device_bytes=self._device_workspace))
                cap=self._resources.check_device()
                device=lease.enter_context(_pinned_cuda_context(expected))
                reason,before=_physical_cuda()
                if (type(device) is not int or device<0 or reason!='physical-cuda'
                        or not before.accounting_valid or before.uuid.casefold()!=expected.casefold()
                        or before.total_bytes>cap.limit_bytes or before.free_bytes<self._device_workspace
                        or policy is not None and policy.preflight(before,self._device_workspace)):
                    raise _Unavailable('CUDA provider device identity or memory could not be admitted')
            except (AcceleratorUnavailable,HardResourceLimitUnavailable,ResourceBudgetExceeded) as exc:
                raise _Unavailable('CUDA kernel memory authority or headroom is unavailable') from exc
            yield device
            # A lost authority rejects executed work, rather than silently
            # rerunning it on the CPU or publishing an unaccounted result.
            try:
                final=self._resources.check_device()
                reason,after=_physical_cuda()
                if (reason!='physical-cuda' or not after.accounting_valid
                        or after.uuid.casefold()!=expected.casefold()
                        or after.total_bytes!=before.total_bytes or after.total_bytes>final.limit_bytes):
                    raise HardResourceLimitUnavailable('provider device accounting changed')
                if policy is not None:
                    policy.confirm(before,after)
            except HardResourceLimitUnavailable as exc:
                raise AcceleratorBudgetViolation('CUDA memory authority lost after scheduled inference') from exc

    def _accelerated(self,kind,image,model,started,device=None):
        if kind=='npu':
            self._require_npu_authority()
        import numpy as np
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise _Unavailable('ONNX Runtime acceleration is unavailable') from exc
        provider,provider_config=_PROVIDERS[kind]
        if provider not in ort.get_available_providers():
            raise _Unavailable(f'{provider} is unavailable')
        options=dict(provider_config)
        if kind=='gpu':
            options['gpu_mem_limit']=str(self._device_workspace)
            if device is not None:
                options['device_id']=str(device)
        channels,height,width=self._shape
        with TemporaryDirectory(prefix='aerospatial-provider-') as directory:
            session_options=ort.SessionOptions()
            session_options.enable_profiling=True
            session_options.profile_file_prefix=str(Path(directory)/'execution')
            session_options.add_session_config_entry('session.disable_cpu_ep_fallback','1')
            try:
                session=ort.InferenceSession(model,sess_options=session_options,providers=[(provider,options)])
            except (RuntimeError,ValueError,ort.capi.onnxruntime_pybind11_state.Fail,
                    ort.capi.onnxruntime_pybind11_state.EPFail,
                    ort.capi.onnxruntime_pybind11_state.NotImplemented) as exc:
                raise _Unavailable(f'{provider} rejected the model before execution') from exc
            session.disable_fallback()
            if tuple(session.get_providers()) not in ((provider,),(provider,'CPUExecutionProvider')):
                raise _Unavailable(f'{provider} was not selected during initialization')
            if device is not None:
                actual=session.get_provider_options().get(provider,{})
                if (actual.get('device_id')!=str(device)
                        or actual.get('gpu_mem_limit')!=str(self._device_workspace)):
                    raise _Unavailable('CUDA provider did not honor the pinned device and arena policy')
            inputs=session.get_inputs()
            if (len(inputs)!=1 or inputs[0].type!='tensor(float)' or
                    tuple(inputs[0].shape)!=(1,channels,height,width) or len(session.get_outputs())!=1):
                raise ValueError('accelerated model does not advertise the fixed float32 input/output contract')
            tensor=image.astype(np.float32)/255.0
            tensor=tensor.reshape(1,1,height,width) if channels==1 else np.ascontiguousarray(tensor.transpose(2,0,1)[None])
            self._remaining(started)
            # From here execution failures, bad placement, and bad outputs never trigger fallback.
            output,=session.run(None,{inputs[0].name:tensor})
            profile=Path(session.end_profiling())
            if profile.parent.resolve()!=Path(directory).resolve() or profile.is_symlink():
                raise RuntimeError('provider profile was not produced in the private directory')
            with profile.open('rb') as handle:
                contents=handle.read(_MAX_PROFILE_BYTES+1)
            if len(contents)>_MAX_PROFILE_BYTES:
                raise RuntimeError('provider profile exceeds validation budget')
            count=require_provider_profile(json.loads(contents),provider)
        self._remaining(started)
        if (not isinstance(output,np.ndarray) or output.dtype!=np.float32 or not output.size or
                output.size>self._output_limit or output.nbytes>self._artifact.memory_bytes or
                not np.all(np.isfinite(output))):
            raise ValueError('accelerator output exceeds budget or violates float32 contract')
        reference,summary=self._cpu(image,started)
        if output.shape!=reference.shape or not np.allclose(output,reference,rtol=1e-3,atol=1e-5):
            raise ValueError('accelerator output violates CPU numerical parity')
        values=np.ascontiguousarray(output)
        return values,replace(summary,runtime=f'onnxruntime-{provider}',
                              output_sha256=sha256(values.tobytes()).hexdigest(),
                              output_minimum=float(values.min()),output_maximum=float(values.max())),provider,count

    def infer(self,image):
        return self._submit(image,decoded=False)

    def _submit(self,image,*,decoded):
        started=perf_counter_ns()
        submission=_Submission()
        with self._lock:
            if self._active is not None:
                if self._active.abandoned:
                    raise TimeoutError('previous inference observed deadline; cleanup is pending')
                raise RuntimeError('scheduled ONNX worker is busy')
            self._last=None
            self._remaining(started)
            self._active=submission

        def work():
            try:
                submission.value=self._execute_submission(image,decoded,started)
            except BaseException as exc:
                submission.error=exc
            finally:
                with self._lock:
                    if submission.abandoned:
                        self._active=None
                    submission.done.set()

        launched=False
        try:
            self._remaining(started)
            Thread(target=work,name='inference-admission',daemon=True).start()
            launched=True
            if not submission.done.wait(self._remaining(started)/1e9):
                raise TimeoutError('scheduled ONNX work exceeded its observed deadline')
            with self._lock:
                self._remaining(started)
                if submission.error is not None:
                    raise submission.error
                result,summary,receipt=submission.value
                elapsed=perf_counter_ns()-started
                report=replace(summary,elapsed_ns=elapsed)
                dispatch=replace(receipt,elapsed_ns=elapsed)
                self._remaining(started)
                self._last=dispatch
                return result,report
        finally:
            with self._lock:
                if not launched or submission.done.is_set():
                    self._active=None
                else:
                    submission.abandoned=True

    def _execute_submission(self,image,decoded,started):
        self._remaining(started)
        gate=ExitStack()
        try:
            if self._cleanup_debt is not None:
                if not self._cleanup_debt.is_set():
                    raise TimeoutError('previous inference worker termination is pending')
                self._cleanup_debt=None
            # A strict NPU-only request does not stage a worker, model or
            # device reservation when there is no enforceable authority.
            if self._preference==('npu',):
                try:
                    self._require_npu_authority()
                except _Unavailable as exc:
                    raise RuntimeError(f'no compatible admitted backend: npu; {exc}') from exc
            self._remaining(started)
            scope=self._host_workspace if self._resources is not None else None
            gate.enter_context(budget_allocation(self._resources,'scheduled inference',scope))
            self._remaining(started)
            return self._run_isolated(image,decoded,started,gate)
        finally:
            gate.close()

    def _run_isolated(self,image,decoded,started,gate):
        import numpy as np
        from aerospatial_tools.Perception.contained_inference_worker import (
            ContainedWorker, WorkerCleanupPending, WORKER_CLEANUP_GRACE_SECONDS,
        )
        from aerospatial_tools.Perception.inference_exchange import open_result, write_input

        self._remaining(started)

        channels,height,width=self._shape
        expected=(height,width) if channels==1 else (height,width,channels)
        if decoded:
            if (type(image) is not np.ndarray or image.dtype!=np.uint8 or image.ndim!=3
                    or image.shape[2]!=3 or not 1<=min(image.shape[:2])<=max(image.shape[:2])<=4096):
                raise ValueError('invalid decoded BGR frame')
            working=image.nbytes+(3+channels)*height*width
        else:
            if type(image) is not np.ndarray or image.dtype!=np.uint8 or image.shape!=expected:
                raise ValueError('input image must match the declared uint8 layout')
            working=5*image.size
        allocated=self._artifact.memory_bytes
        remaining=self._host_workspace-allocated-working
        if remaining<1:
            raise MemoryError('input and model exceed the declared host workspace')
        limit=min(remaining,_MAX_MODEL_BYTES)
        model_path=self._catalog._file(self._artifact)
        self._remaining(started)
        with model_path.open('rb') as source:
            self._remaining(started)
            model=source.read(limit+1)
        self._remaining(started)
        if len(model)>limit:
            raise MemoryError('trusted model bytes exceed the host workspace')
        if sha256(model).hexdigest()!=self._artifact.sha256:
            raise ValueError('ONNX artifact changed after deployment')
        self._remaining(started)
        preference=self._preference
        if self._resources is not None and 'gpu' in preference:
            has_preferred_gpu='cpu' not in preference or preference.index('gpu')<preference.index('cpu')
            if has_preferred_gpu and self._resources.hard_device_uuid is not None:
                from aerospatial_tools.geometry_dispatch import _CUDA
                if not _CUDA.acquire(timeout=self._remaining(started)/1e9):
                    raise TimeoutError('accelerator admission exceeded its deadline')
                gate.callback(_CUDA.release)
                try:
                    gate.enter_context(self._resources.reserve(
                        'contained CUDA inference',host_bytes=0,device_bytes=self._device_workspace))
                except (HardResourceLimitUnavailable,ResourceBudgetExceeded):
                    preference=tuple(backend for backend in preference if backend!='gpu')
                    if not preference:
                        raise RuntimeError('no compatible admitted backend: gpu')
        self._remaining(started)
        root=Path(gate.enter_context(TemporaryDirectory(prefix='aerospatial-inference-')))
        self._remaining(started)
        with (root/'model.onnx').open('xb') as target:
            self._remaining(started)
            if target.write(model)!=len(model):
                raise OSError('short write to private inference model')
        del model
        self._remaining(started)
        artifact=asdict(self._artifact)
        artifact['relative_path']='model.onnx'
        generation=uuid4().hex
        authority=None if self._resources is None else self._resources.worker_scope()
        self._remaining(started)
        request=dict(schema='aerospatial.inference-request/1',generation=generation,
                     image=write_input(root,image),decoded=decoded,model=artifact,
                     runner=dict(channels=channels,height=height,width=width,preference=preference,
                                 host_workspace_bytes=self._host_workspace,
                                 device_workspace_bytes=self._device_workspace,
                                 max_output_elements=self._output_limit,
                                 deadline_ms=self._deadline/1e6),
                     authority=authority)
        self._remaining(started)
        payload=json.dumps(request,separators=(',',':'),allow_nan=False).encode()
        # WorkerCleanupPending retains ownership when verification itself
        # cannot finish. For ordinary native cancellation give the reaper its
        # own budget *within* the wall deadline, including one process poll.
        reap_ns=int(WORKER_CLEANUP_GRACE_SECONDS*1e9)+_PROCESS_WAIT_POLL_NS
        remaining=self._remaining(started)-min(self._deadline//5,reap_ns)
        if remaining<=0:
            raise TimeoutError('scheduled ONNX work exceeded its observed deadline')
        deadline=monotonic_ns()+remaining
        try:
            with ContainedWorker('onnx',root) as worker:
                response=worker.request(payload,deadline)
        except WorkerCleanupPending as exc:
            self._cleanup_debt=_retain_worker_resources(exc.worker,gate.pop_all())
            raise
        self._remaining(started)
        result,summary,receipt=open_result(root,response,generation=generation,max_elements=self._output_limit,
                                          preference=preference,artifact=self._artifact)
        self._remaining(started)
        if self._resources is not None and self._resources.worker_scope()!=authority:
            raise HardResourceLimitUnavailable('parent inference resource authority changed')
        self._remaining(started)
        self._verify_pinned_model(limit,started)
        self._remaining(started)
        unavailable=self._preference[:self._preference.index(receipt.backend)]
        return result,summary,replace(receipt,unavailable=unavailable)

    def _verify_pinned_model(self,limit,started):
        # Recheck the original bytes after execution without accepting
        # an unbounded replacement or losing the cancellation checkpoint.
        path=self._catalog._file(self._artifact)
        self._remaining(started)
        digest=sha256()
        unread=limit+1
        with path.open('rb') as stream:
            while unread:
                self._remaining(started)
                chunk=stream.read(min(unread,1<<20))
                self._remaining(started)
                if not chunk:
                    break
                unread-=len(chunk)
                digest.update(chunk)
        if not unread or digest.hexdigest()!=self._artifact.sha256:
            raise ValueError('ONNX artifact changed during execution')

    def _prepare(self,image,decoded,started):
        import numpy as np
        self._remaining(started)
        channels,height,width=self._shape
        if decoded:
            import cv2
            if (type(image) is not np.ndarray or image.dtype!=np.uint8 or image.ndim!=3 or
                    image.shape[2]!=3 or not 1<=min(image.shape[:2])<=max(image.shape[:2])<=4096):
                raise ValueError('invalid decoded BGR frame')
            # Include the BGR image and deterministic preprocessing work within
            # host admission before using the native resize/conversion paths.
            if image.nbytes+(3+channels)*height*width+self._artifact.memory_bytes>self._host_workspace:
                raise MemoryError('decoded input and model exceed the declared host workspace')
            resized=cv2.resize(image,(width,height))
            image=cv2.cvtColor(resized,cv2.COLOR_BGR2GRAY if channels==1 else cv2.COLOR_BGR2RGB)
            del resized
        if (type(image) is not np.ndarray or image.dtype!=np.uint8 or
                image.shape!=((height,width) if channels==1 else (height,width,channels))):
            raise ValueError('input image must match the declared uint8 layout')
        return self._run_admitted(image,started)

    def _run_admitted(self,image,started):
        size=self._artifact.memory_bytes
        # Reserve declared model workspace, a float32 input and the source frame.
        if self._host_workspace<size+5*image.size or size<4*image.size:
            raise MemoryError('input and model exceed the declared host workspace')
        with self._catalog._file(self._artifact).open('rb') as handle:
            model=handle.read(min(_MAX_MODEL_BYTES,self._host_workspace-size-5*image.size)+1)
        if len(model)>min(_MAX_MODEL_BYTES,self._host_workspace-size-5*image.size):
            raise MemoryError('trusted model bytes exceed the host workspace')
        if sha256(model).hexdigest()!=self._artifact.sha256:
            raise ValueError('ONNX artifact changed after deployment')
        unavailable=[]
        for kind in self._preference:
            self._remaining(started)
            if kind=='cpu':
                result,summary=self._cpu(image,started)
                provider='OpenCV CPU'
                count=0
            else:
                if self._device_workspace<size:
                    unavailable.append(kind)
                    continue
                try:
                    with self._device_admission(kind) as device:
                        result,summary,provider,count=self._accelerated(kind,image,model,started,device)
                except _Unavailable:
                    unavailable.append(kind)
                    continue
            self._remaining(started)
            if not self._catalog.verify(self._artifact):
                raise ValueError('ONNX artifact changed during execution')
            self._remaining(started)
            check_host_budgets(None,self._resources)
            self._remaining(started)
            elapsed=perf_counter_ns()-started
            self._last=DispatchReceipt(kind,provider,tuple(unavailable),count,elapsed)
            return result,replace(summary,elapsed_ns=elapsed)
        raise RuntimeError(f'no compatible admitted backend: {", ".join(unavailable)}')
