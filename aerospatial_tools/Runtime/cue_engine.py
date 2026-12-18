"""Explicit local shared-library binding. Each cue uses host monotonic nanoseconds."""
import ctypes as c
from aerospatial_tools.native_abi import load_sdk
from threading import Lock


class CueEngine:
    def __init__(self, library):
        self._lock = Lock()
        self._lib = load_sdk(library, features=1 << 4)
        self._lib.as_cue_engine_create.restype = c.c_void_p
        self._lib.as_cue_engine_create.argtypes = []
        self._lib.as_cue_engine_destroy.argtypes = [c.c_void_p]
        self._lib.as_cue_engine_destroy.restype = None
        self._lib.as_cue_engine_step.argtypes = [c.c_void_p] + [c.c_uint64]*4 + [c.POINTER(c.c_double)]*3
        self._lib.as_cue_engine_step.restype = c.c_int
        self._engine = self._lib.as_cue_engine_create()
        if not self._engine:
            raise RuntimeError('native engine creation failed')

    def step(self, sequence, mapped, received, uncertainty, head_ypr, target_enu):
        times = (sequence, mapped, received, uncertainty)
        if any(type(t) is not int or not 0 <= t < 2**64 for t in times):
            raise ValueError('invalid timestamp or sequence')
        if len(head_ypr) != 3 or len(target_enu) != 3:
            raise ValueError('expected two triples')
        vector = c.c_double * 3
        output = vector()
        with self._lock:
            if not self._engine:
                raise RuntimeError('engine closed')
            if not self._lib.as_cue_engine_step(self._engine, *times, vector(*head_ypr),
                                                vector(*target_enu), output):
                raise ValueError('invalid, stale or out-of-order observation')
        return tuple(output)

    def close(self):
        with self._lock:
            if self._engine:
                self._lib.as_cue_engine_destroy(self._engine)
                self._engine = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __del__(self):
        if getattr(self, '_engine', None):
            self.close()
