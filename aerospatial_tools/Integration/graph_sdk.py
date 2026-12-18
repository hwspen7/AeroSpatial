"""Python access to the installed, versioned AeroSpatial graph SDK."""
import ctypes as c
from dataclasses import dataclass, fields
from math import isfinite
from threading import Lock, local
from typing import Callable
from aerospatial_tools.native_abi import load_sdk, require_features


SDK_TYPED_GRAPH = 1 << 5
SDK_HOST_GRAPH_MODULES = 1 << 6
SDK_GRAPH_PROFILE = 1 << 8


@dataclass(frozen=True)
class Port:
    kind: int
    components: int
    unit: int
    frame_id: int
    version: int


@dataclass(frozen=True)
class Stamp:
    stream: int
    domain: int
    sequence: int
    source_ns: int
    mapped_ns: int
    arrival_ns: int
    uncertainty_ns: int


@dataclass(frozen=True)
class HostModule:
    key: str
    version: int
    input_mode: str
    inputs: tuple[Port, ...]
    output: Port
    process: Callable


class _Port(c.Structure):
    _fields_ = [(f.name,c.c_uint32) for f in fields(Port)]


class _Stamp(c.Structure):
    _fields_ = [(f.name,c.c_uint32 if i<2 else c.c_uint64) for i,f in enumerate(fields(Stamp))]


class _RuntimeProfile(c.Structure):
    _fields_=[(name,c.c_uint64) for name in ('samples','breaches','maximum_ns','p95_upper_ns','p99_upper_ns')]


class _Binding(c.Structure):
    _fields_ = [('key',c.c_char_p),('key_size',c.c_size_t),('version',c.c_uint32),
                ('operation',c.c_uint32),('port',_Port)]


_Lifetime=c.CFUNCTYPE(None,c.c_void_p)
_Process=c.CFUNCTYPE(c.c_int,c.c_void_p,c.POINTER(c.POINTER(c.c_double)),
                     c.POINTER(c.c_size_t),c.c_size_t,c.POINTER(c.c_double),c.c_size_t)


class _HostBinding(c.Structure):
    _fields_ = [('key',c.c_char_p),('key_size',c.c_size_t),('version',c.c_uint32),
                ('input_mode',c.c_uint32),('inputs',c.POINTER(_Port)),('input_count',c.c_size_t),
                ('output',_Port),('context',c.c_void_p),('retain',_Lifetime),
                ('release',_Lifetime),('process',_Process)]


# Native contexts can outlive the public handle on a timed-out worker.
# Keep both the callable and its library pinned until native ownership retires.
_CONTEXTS={}
_CONTEXT_LOCK=Lock()
_HOOK=local()


def _forbid_reentry():
    if getattr(_HOOK,'active',False):
        raise RuntimeError('native graph hooks cannot reenter the graph API')


@_Lifetime
def _retain(key):
    with _CONTEXT_LOCK:
        _CONTEXTS[key][2]+=1


@_Lifetime
def _release(key):
    old=getattr(_HOOK,'active',False)
    _HOOK.active=True
    try:
        with _CONTEXT_LOCK:
            record=_CONTEXTS[key]
            record[2]-=1
            if not record[2]:
                del _CONTEXTS[key]
        del record  # release user objects outside the registry lock
    finally:
        _HOOK.active=old


@_Process
def _dispatch(key,inputs,lengths,count,output,capacity):
    old=getattr(_HOOK,'active',False)
    _HOOK.active=True
    try:
        with _CONTEXT_LOCK:
            process=_CONTEXTS[key][0]
        if not (1<=count<=63 and 1<=capacity<=16 and all(1<=lengths[i]<=16 for i in range(count))):
            return 0
        result=process(*(tuple(inputs[i][:lengths[i]]) for i in range(count)))
        if len(result)!=capacity:
            return 0
        values=tuple(float(result[i]) for i in range(capacity))
        if not all(isfinite(v) for v in values):
            return 0
        for i,value in enumerate(values):
            output[i]=value
        return 1
    except BaseException:
        # Nothing from a foreign worker can unwind through the C ABI.
        return 0
    finally:
        _HOOK.active=old


def _uint(x,bits):
    if type(x) is not int or not 0 <= x < 1<<bits:
        raise ValueError('graph integer out of range')
    return x


def _pack(value, layout):
    return layout(*[_uint(getattr(value,name),c.sizeof(kind)*8) for name,kind in layout._fields_])


def _unpack(value, cls):
    return cls(*(getattr(value,f.name) for f in fields(cls)))


def _name(x):
    if not isinstance(x,str):
        raise TypeError('expected a graph identifier')
    raw=x.encode('ascii')
    if not 1 <= len(raw) <= 96 or not all(chr(i).isalnum() or i in b'_.-' for i in raw):
        raise ValueError('invalid graph identifier')
    return raw


def export_host_contract(modules):
    """Export inert typed metadata for Studio; never serialize executable callbacks."""
    if not 1<=len(modules)<=256:
        raise ValueError('invalid host registry size')
    def describe(port):
        if not isinstance(port,Port):
            raise TypeError('expected Port')
        values=[_uint(getattr(port,field.name),32) for field in fields(Port)]
        kind,components,unit,frame,version=values
        permitted={(1,6,2),(2,4,0),(3,7,1),(4,3,3),(4,3,4),(5,3,5)}
        if (not frame or not version or not (
                (kind,components,unit) in permitted or kind==6 and 1<=components<=16 and unit==6)):
            raise ValueError('invalid host port')
        return values
    result=[]
    seen=set()
    for entry in modules:
        if not isinstance(entry,HostModule) or not callable(entry.process):
            raise TypeError('expected a callable HostModule')
        key=_name(entry.key).decode('ascii')
        version=_uint(entry.version,32)
        identifier=(key,version)
        if (not version or identifier in seen or entry.input_mode not in ('source','parents')
                or not 1<=len(entry.inputs)<=63 or entry.input_mode=='source' and len(entry.inputs)!=1):
            raise ValueError('invalid or duplicate host contract')
        seen.add(identifier)
        result.append(dict(key=key,version=version,mode=entry.input_mode,
                           inputs=[describe(port) for port in entry.inputs],output=describe(entry.output)))
    return dict(schema='aerospatial.host-graph-contract/1',
                modules=sorted(result,key=lambda r:(r['key'],r['version'])))


class GraphError(ValueError):
    def __init__(self, code):
        self.code=code
        super().__init__(f'native graph rejected request (status {code})')


class Graph:
    """Context-managed graph from a V1 manifest and trusted relay bindings.

    Bindings: (key, version, operation, Port) tuples; operation is 1 for
    source copy, or 2 for copying the sole parent. Rejects silent narrowing.
    Python callers serialize on a lock so close never races another call.
    """

    def __init__(self, library, manifest, bindings, *, deadline_ns=0):
        _forbid_reentry()
        raw=self._manifest(manifest)
        if not 1 <= len(bindings) <= 256:
            raise ValueError('invalid registry size')
        entries=(_Binding*len(bindings))(*(
            _Binding(k,len(k),_uint(v,32),_uint(op,32),_pack(port,_Port))
            for name,v,op,port in bindings for k in (_name(name),)))
        self._configure(library,SDK_TYPED_GRAPH)
        open_graph=self._lib.as_graph_open_v1
        open_graph.argtypes=[c.c_char_p,c.c_size_t,c.POINTER(_Binding),c.c_size_t,c.c_uint64,
                             c.POINTER(c.c_void_p)]
        open_graph.restype=c.c_int
        status=open_graph(raw,len(raw),entries,len(entries),_uint(deadline_ns,64),c.byref(self._handle))
        if status:
            raise GraphError(status)

    @classmethod
    def from_host(cls,library,manifest,modules,*,deadline_ns=0):
        """Register trusted synchronous, stateless Python callables.

        Each callable receives immutable tuples in declared parent order and
        returns a sequence of all finite output components. Use an explicit
        context manager; no callback may reenter any graph or await its caller.
        A deadline rejects the result, not the already-running Python code.
        """
        _forbid_reentry()
        raw=cls._manifest(manifest)
        deadline=_uint(deadline_ns,64)
        if not 1<=len(modules)<=256:
            raise ValueError('invalid host registry size')
        graph=cls.__new__(cls)
        graph._configure(library,SDK_TYPED_GRAPH|SDK_HOST_GRAPH_MODULES)
        open_graph=graph._lib.as_graph_open_host_v1
        open_graph.argtypes=[c.c_char_p,c.c_size_t,c.POINTER(_HostBinding),c.c_size_t,c.c_uint64,
                             c.POINTER(c.c_void_p)]
        open_graph.restype=c.c_int
        entries=[]
        keys=[]
        try:
            for entry in modules:
                if not isinstance(entry,HostModule) or not callable(entry.process):
                    raise TypeError('expected a callable HostModule')
                if entry.input_mode not in ('source','parents') or not 1<=len(entry.inputs)<=63:
                    raise ValueError('invalid host input declaration')
                if entry.input_mode=='source' and len(entry.inputs)!=1:
                    raise ValueError('a host source requires exactly one input port')
                key=_name(entry.key)
                inputs=(_Port*len(entry.inputs))(*(_pack(p,_Port) for p in entry.inputs))
                holder=[entry.process,graph._lib,1]
                marker=id(holder)
                with _CONTEXT_LOCK:
                    _CONTEXTS[marker]=holder
                keys.append(marker)
                entries.append(_HostBinding(key,len(key),_uint(entry.version,32),
                                            int(entry.input_mode=='parents'),inputs,len(inputs),
                                            _pack(entry.output,_Port),marker,_retain,_release,_dispatch))
            batch=(_HostBinding*len(entries))(*entries)
            status=open_graph(raw,len(raw),batch,len(batch),deadline,c.byref(graph._handle))
            if status:
                raise GraphError(status)
            return graph
        finally:
            for marker in keys:
                _release(marker)

    @staticmethod
    def _manifest(manifest):
        if not isinstance(manifest,str):
            raise TypeError('manifest must be ASCII text')
        if not 1<=len(manifest)<=256*1024:
            raise ValueError('manifest length outside limits')
        return manifest.encode('ascii')

    def _configure(self,library,features):
        self._lock=Lock()
        self._handle=c.c_void_p()
        self._lib=load_sdk(library,features=features)
        lp=c.POINTER
        self._lib.as_graph_push_v1.argtypes=[c.c_void_p,lp(_Stamp),lp(_Port),lp(c.c_double),c.c_size_t]
        self._lib.as_graph_read_v1.argtypes=[c.c_void_p,c.c_char_p,c.c_size_t,c.c_int,lp(_Stamp),lp(_Port),
                                            lp(c.c_double),c.c_size_t,lp(c.c_uint64)]
        self._lib.as_graph_close_v1.argtypes=[c.c_void_p]
        self._lib.as_graph_push_v1.restype=c.c_int
        self._lib.as_graph_read_v1.restype=c.c_int
        self._lib.as_graph_close_v1.restype=None

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()

    def __del__(self):
        if hasattr(self,'_lib') and self._handle:
            self.close()

    def close(self):
        _forbid_reentry()
        with self._lock:
            if self._handle:
                self._lib.as_graph_close_v1(self._handle)
                self._handle=c.c_void_p()

    def push(self,stamp,port,values):
        _forbid_reentry()
        size=len(values)
        if not 1 <= size <= 16:
            raise ValueError('invalid graph value count')
        tp,sp=_pack(port,_Port),_pack(stamp,_Stamp)
        arr=(c.c_double*size)(*values)
        with self._lock:
            status=self._lib.as_graph_push_v1(self._require(),c.byref(sp),c.byref(tp),arr,size)
        if status:
            raise GraphError(status)

    def _require(self):
        if not self._handle:
            raise RuntimeError('graph is closed')
        return self._handle

    def read(self,node,*,historical=False):
        _forbid_reentry()
        raw=_name(node)
        stamp,port,state=_Stamp(),_Port(),c.c_uint64()
        values=(c.c_double*16)()
        with self._lock:
            status=self._lib.as_graph_read_v1(self._require(),raw,len(raw),int(historical),c.byref(stamp),
                                              c.byref(port),values,16,c.byref(state))
        if status==5:
            return None
        if status:
            raise GraphError(status)
        return _unpack(stamp,Stamp),_unpack(port,Port),tuple(values[:port.components]),state.value


    def _profile(self,name):
        handle=self._require()
        raw=_name(name)
        require_features(self._lib,SDK_GRAPH_PROFILE)
        call=self._lib.as_graph_profile_v1
        call.argtypes=[c.c_void_p,c.c_char_p,c.c_size_t,c.POINTER(_RuntimeProfile)]
        call.restype=c.c_int
        observed=_RuntimeProfile()
        status=call(handle,raw,len(raw),c.byref(observed))
        if status:
            raise GraphError(status)
        return {field:getattr(observed,field) for field,_ in _RuntimeProfile._fields_}

    def profile(self,node):
        """Actual native attempt latency; not a count of published outputs."""
        _forbid_reentry()
        with self._lock:
            return self._profile(node)

    def profile_report(self,nodes):
        """A bounded, inert report for the optional loopback Studio profiler."""
        _forbid_reentry()
        if not isinstance(nodes,(list,tuple)) or not 1<=len(nodes)<=64:
            raise ValueError('expected 1–64 distinct graph node identifiers')
        if len({_name(name) for name in nodes})!=len(nodes):
            raise ValueError('expected distinct graph node identifiers')
        with self._lock:
            rows=[dict(name=node,**{key:str(v) for key,v in self._profile(node).items()}) for node in nodes]
        return dict(schema='aerospatial.graph-profile/1',nodes=rows)


SDK_IMU_BRACKET = 1 << 7


@dataclass(frozen=True)
class IMUEndpoint:
    stamp: Stamp
    port: Port
    reference_clock: int
    values: tuple[float, ...]


class _IMUEndpoint(c.Structure):
    _fields_ = [('stamp',_Stamp),('port',_Port),('reference_clock',c.c_uint32),('values',c.c_double*6)]


class _IMUTarget(c.Structure):
    _fields_ = [('mapped_ns',c.c_uint64),('uncertainty_ns',c.c_uint64),('watermark_ns',c.c_uint64),
                ('window_ns',c.c_uint64),('reference_clock',c.c_uint32)]


class IMUBracket:
    """Evaluate only adjacent calibrated IMU observations around an interior epoch.

    The output contains six derived values; it is not a source observation.
    """
    def __init__(self,library):
        self._lib=load_sdk(library,features=SDK_IMU_BRACKET)
        self._evaluate=self._lib.as_imu_bracket_v1
        self._evaluate.argtypes=[c.POINTER(_IMUEndpoint),c.POINTER(_IMUEndpoint),c.POINTER(_IMUTarget),
                                 c.POINTER(c.c_double),c.c_size_t]
        self._evaluate.restype=c.c_int

    @staticmethod
    def _endpoint(endpoint):
        if not isinstance(endpoint,IMUEndpoint) or len(endpoint.values)!=6:
            raise ValueError('expected six IMU values and their original stamp')
        return _IMUEndpoint(_pack(endpoint.stamp,_Stamp),_pack(endpoint.port,_Port),
                            _uint(endpoint.reference_clock,32),(c.c_double*6)(*endpoint.values))

    def evaluate(self,lower,upper,*,mapped_ns,uncertainty_ns,watermark_ns,window_ns,reference_clock):
        lo,hi=self._endpoint(lower),self._endpoint(upper)
        target=_IMUTarget(*(_uint(t,64) for t in (mapped_ns,uncertainty_ns,watermark_ns,window_ns)),
                          _uint(reference_clock,32))
        out=(c.c_double*6)()
        status=self._evaluate(c.byref(lo),c.byref(hi),c.byref(target),out,6)
        if status:
            raise GraphError(status)
        return tuple(out)
