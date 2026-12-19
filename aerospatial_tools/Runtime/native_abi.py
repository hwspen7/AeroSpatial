"""C ABI negotiation before any SDK object is created."""
import ctypes as c
from pathlib import Path


class _Info(c.Structure):
    _fields_ = [(name, c.c_uint32) for name in ('size', 'major', 'minor', 'reserved')] + [
        ('features', c.c_uint64)]


def load_sdk(path, *, features=0):
    lib = c.CDLL(str(Path(path).resolve(strict=True)))
    require_features(lib,features)
    return lib


def require_features(lib,features):
    try:
        query = lib.as_native_abi_info
    except AttributeError as error:
        raise RuntimeError('missing AeroSpatial ABI descriptor') from error
    query.argtypes = [c.POINTER(_Info), c.c_size_t]
    query.restype = c.c_int
    info = _Info()
    if (not query(c.byref(info), c.sizeof(info)) or info.size != c.sizeof(info)
            or info.major != 1 or info.minor < 2 or (info.features & features) != features):
        raise RuntimeError('incompatible AeroSpatial SDK, expected ABI 1.2 and required features')
    return info
