"""Python access to the installed, versioned AeroSpatial graph SDK."""
import ctypes as c
from dataclasses import dataclass, fields
from threading import Lock
from aerospatial_tools.native_abi import load_sdk


SDK_TYPED_GRAPH = 1 << 5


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


class _Port(c.Structure):
    _fields_ = [(f.name,c.c_uint32) for f in fields(Port)]


class _Stamp(c.Structure):
    _fields_ = [(f.name,c.c_uint32 if i<2 else c.c_uint64) for i,f in enumerate(fields(Stamp))]


class _Binding(c.Structure):
    _fields_ = [('key',c.c_char_p),('key_size',c.c_size_t),('version',c.c_uint32),
                ('operation',c.c_uint32),('port',_Port)]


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
        if not isinstance(manifest,str):
            raise TypeError('manifest must be ASCII text')
        if not 1 <= len(manifest) <= 256*1024:
            raise ValueError('manifest length outside limits')
        raw=manifest.encode('ascii')
        if not 1 <= len(bindings) <= 256:
            raise ValueError('invalid registry size')
        entries=(_Binding*len(bindings))(*(
            _Binding(k,len(k),_uint(v,32),_uint(op,32),_pack(port,_Port))
            for name,v,op,port in bindings for k in (_name(name),)))
        self._lock=Lock()
        self._handle=c.c_void_p()
        self._lib=load_sdk(library,features=SDK_TYPED_GRAPH)
        lp=c.POINTER
        self._lib.as_graph_open_v1.argtypes=[c.c_char_p,c.c_size_t,lp(_Binding),c.c_size_t,c.c_uint64,lp(c.c_void_p)]
        self._lib.as_graph_push_v1.argtypes=[c.c_void_p,lp(_Stamp),lp(_Port),lp(c.c_double),c.c_size_t]
        self._lib.as_graph_read_v1.argtypes=[c.c_void_p,c.c_char_p,c.c_size_t,c.c_int,lp(_Stamp),lp(_Port),
                                            lp(c.c_double),c.c_size_t,lp(c.c_uint64)]
        self._lib.as_graph_close_v1.argtypes=[c.c_void_p]
        for item in ('open','push','read'):
            getattr(self._lib,f'as_graph_{item}_v1').restype=c.c_int
        self._lib.as_graph_close_v1.restype=None
        status=self._lib.as_graph_open_v1(raw,len(raw),entries,len(entries),_uint(deadline_ns,64),c.byref(self._handle))
        if status:
            raise GraphError(status)

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()

    def __del__(self):
        if hasattr(self,'_lib') and self._handle:
            self.close()

    def close(self):
        with self._lock:
            if self._handle:
                self._lib.as_graph_close_v1(self._handle)
                self._handle=c.c_void_p()

    def push(self,stamp,port,values):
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
