"""Immutable, digest-pinned workspace for trusted physical evidence files."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import zipfile

CONFIG_SCHEMA='aerospatial.device-kit-input/1'
WORKSPACE_SCHEMA='aerospatial.device-kit-workspace/1'
MANIFEST='evidence-manifest.json'
REVIEW='physical-review.json'
CONTROL_LIMIT=64*1024
JSON_LIMIT=64*1024**2
SHA=re.compile(r'[0-9a-f]{64}')
COMMIT=re.compile(r'[0-9a-f]{40}')
CAPTURE=re.compile(r'[0-9a-f]{32}')


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def unique(fields):
    output={}
    for key,value in fields:
        require(key not in output,'duplicate JSON field')
        output[key]=value
    return output


def invalid_constant(_):
    raise ValueError('nonfinite JSON constant')


def identity(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


@contextmanager
def windows_evidence_handle(path, limit, *, include_identity=False):
    # Prior Windows CPython path stat can return zero IDs/link counts while
    # fstat queries the actual handle. Compare native handle identities only.
    import ctypes
    from ctypes import wintypes
    import msvcrt

    class FileInformation(ctypes.Structure):
        _fields_ = [('attributes', wintypes.DWORD),
                    ('creation', wintypes.FILETIME), ('access', wintypes.FILETIME),
                    ('write', wintypes.FILETIME),
                    *[(name, wintypes.DWORD) for name in (
                        'volume', 'size_high', 'size_low', 'links', 'index_high', 'index_low')]]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    information = kernel.GetFileInformationByHandle
    information.argtypes = [wintypes.HANDLE, ctypes.POINTER(FileInformation)]
    information.restype = wintypes.BOOL
    file_type = kernel.GetFileType
    file_type.argtypes = [wintypes.HANDLE]
    file_type.restype = wintypes.DWORD
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    invalid = ctypes.c_void_p(-1).value

    def acquire():
        # GENERIC_READ, FILE_SHARE_READ only, OPEN_EXISTING, OPEN_REPARSE_POINT.
        # Read sharing denies competing write/delete handles until verification.
        result = create(str(path.absolute()), 0x80000000, 1, None, 3, 0x00200000, None)
        if result == invalid:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    def fingerprint(handle):
        row = FileInformation()
        if not information(handle, ctypes.byref(row)):
            raise ctypes.WinError(ctypes.get_last_error())
        size = (row.size_high << 32) | row.size_low
        file_id = (row.index_high << 32) | row.index_low
        require(file_type(handle) == 1 and not row.attributes & (0x10 | 0x400)
                and row.links == 1 and file_id != 0 and 0 < size <= limit,
                f'{path.name}: expected a bounded, nonempty regular evidence file')
        # FILETIME is a count of 100 ns ticks since 1601, not Unix time.
        def unix_ns(value):
            return (((value.dwHighDateTime << 32) | value.dwLowDateTime) - 116_444_736_000_000_000) * 100

        return (row.volume, file_id, size, unix_ns(row.write), unix_ns(row.creation))

    handle = acquire()
    try:
        original = fingerprint(handle)
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close(handle)
        raise
    with os.fdopen(fd, 'rb') as file:
        yield (file, original) if include_identity else file
        observed = fingerprint(msvcrt.get_osfhandle(file.fileno()))
        reopened = acquire()
        try:
            require(observed == original and fingerprint(reopened) == original,
                    f'{path.name}: evidence changed during read')
        finally:
            close(reopened)


@contextmanager
def open_exact(path,limit):
    """Refuse empty, oversized, linked, special and changing inputs."""
    if os.name == 'nt':
        with windows_evidence_handle(path, limit) as stream:
            yield stream
        return
    prior=path.lstat()
    require(stat.S_ISREG(prior.st_mode) and prior.st_nlink==1 and 0<prior.st_size<=limit,
            f'{path.name}: expected a bounded, nonempty regular evidence file')
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)
    fd=os.open(path,flags)
    with os.fdopen(fd,'rb') as file:
        observed=os.fstat(file.fileno())
        require(stat.S_ISREG(observed.st_mode) and identity(observed)==identity(prior),
                f'{path.name}: evidence changed before opening')
        yield file
        require(identity(os.fstat(file.fileno()))==identity(prior)
                and identity(path.lstat())==identity(prior),f'{path.name}: evidence changed during read')


def document(path,limit=CONTROL_LIMIT):
    with open_exact(path,limit) as stream:
        raw=stream.read(limit+1)
    require(len(raw)<=limit,'evidence JSON exceeds limit')
    value=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
    require(isinstance(value,dict),'expected an evidence JSON object')
    return value


def measure(path,limit,output=None):
    sha=hashlib.sha256()
    size=0
    with open_exact(path,limit) as handle:
        for block in iter(lambda:handle.read(1024*1024),b''):
            size+=len(block)
            require(size<=limit,f'{path.name}: evidence exceeded limit')
            sha.update(block)
            if output is not None:
                output.write(block)
    return dict(sha256=sha.hexdigest(),bytes=size)


def safe_relative(base,name):
    require(isinstance(name,str) and 0<len(name)<=1024 and '\x00' not in name,'invalid relative evidence path')
    path=Path(name)
    require(not path.is_absolute() and not path.anchor and path.parts
            and '..' not in path.parts and ':' not in name,'expected a config-relative evidence path')
    resolved_parent=(base/path).parent.resolve(strict=True)
    require(resolved_parent.is_relative_to(base),'evidence path leaves its configuration directory')
    return resolved_parent/path.name


def common(doc,profile,meta,expected_schema):
    require(doc.get('schema')==expected_schema and doc.get('profile')==profile,'unexpected device profile or schema')
    require(doc.get('source') in ('fixture',meta['physical_source']),'unrecognized collection source for profile')
    for key,regex in (('commit',COMMIT),('capture_id',CAPTURE)):
        require(isinstance(doc.get(key),str) and regex.fullmatch(doc[key]),f'invalid {key}')
    expected=set(meta['inputs'])
    optional={'pressure','npu_authority'} if profile=='accelerator' else set()
    require(isinstance(doc.get('inputs'),dict) and expected<=set(doc['inputs'])<=expected|optional,
            'missing or unexpected evidence roles')


def input_limit(profile,role):
    return (8*1024**3 if profile=='accelerator' else 256*1024**2) if role=='trace' else JSON_LIMIT


def config_plan(profile,meta,path):
    path=Path(path)
    config=document(path)
    common(config,profile,meta,CONFIG_SCHEMA)
    require(config.keys()<={'schema','profile','source','commit','capture_id','inputs','attestation'},
            'unknown configuration field')
    variables={key:config[key] for key in ('profile','source','commit','capture_id')}
    manifest=dict(schema=WORKSPACE_SCHEMA,**variables,inputs={})
    sources={}
    root=path.parent.resolve(strict=True)
    for role,item in config['inputs'].items():
        require(isinstance(item,dict) and set(item)=={'path','sha256'} and
                isinstance(item['sha256'],str) and SHA.fullmatch(item['sha256']),f'{role}: invalid input specification')
        target=safe_relative(root,item['path'])
        limit=input_limit(profile,role)
        observed=measure(target,limit)
        require(observed['sha256']==item['sha256'],f'{role}: digest mismatch')
        manifest['inputs'][role]=observed
        sources[role]=(target,limit,observed)
    require(len({entry[0] for entry in sources.values()})==len(sources),'one evidence file cannot occupy multiple roles')
    if 'attestation' in config:
        target=safe_relative(root,config['attestation'])
        observed=measure(target,CONTROL_LIMIT)
        require(target not in {entry[0] for entry in sources.values()},'signed review aliases an evidence role')
        manifest['attestation']=observed
        sources[REVIEW]=(target,CONTROL_LIMIT,observed)
    return manifest,sources


def json_bytes(value):
    return (json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode('utf-8')


@contextmanager
def create_private(path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
    with os.fdopen(fd,'wb') as output:
        yield output


def capture(profile,meta,config_path,output):
    manifest,sources=config_plan(profile,meta,config_path)
    output=Path(output)
    output.mkdir(mode=0o700,exist_ok=False)
    for name,(source,limit,wanted) in sources.items():
        with create_private(output/name) as stream:
            observed=measure(source,limit,stream)
            require(observed==wanted,f'{name}: evidence changed during staging')
            stream.flush()
            os.fsync(stream.fileno())
    with create_private(output/MANIFEST) as stream:
        stream.write(json_bytes(manifest))
        stream.flush()
        os.fsync(stream.fileno())
    return manifest


def load_stage(profile,meta,folder):
    folder=Path(folder)
    require(stat.S_ISDIR(folder.lstat().st_mode),'expected a nonsymlink evidence directory')
    manifest=document(folder/MANIFEST)
    common(manifest,profile,meta,WORKSPACE_SCHEMA)
    require(manifest.keys()<={'schema','profile','source','commit','capture_id','inputs','attestation'},
            'unknown staged manifest field')
    files={}
    for role in manifest['inputs']:
        limit=input_limit(profile,role)
        wanted=manifest['inputs'][role]
        path=folder/role
        require(measure(path,limit)==wanted,f'{role}: staged digest mismatch')
        files[role]=path
    if 'attestation' in manifest:
        path=folder/REVIEW
        require(measure(path,CONTROL_LIMIT)==manifest['attestation'],'staged signed review digest mismatch')
        files[REVIEW]=path
    return manifest,files


def bundle(profile,meta,folder,output,*,include_raw=False,device_info=None):
    manifest,files=load_stage(profile,meta,folder)
    attachments={}
    if device_info is not None:
        require(include_raw,'a full device bundle requires explicit --include-raw')
        device=document(Path(device_info))
        require(set(device)=={'model','os_version','driver_version'}
                and all(type(value) is str and 1<=len(value.strip())<=200 for value in device.values()),
                'device info requires model, os_version and driver_version (record unavailable explicitly)')
        attachments['device-info.json']=device
        for name in ('environment-check.json','acceptance-output.json'):
            attachments[name]=document(Path(folder)/name,JSON_LIMIT)
        verdict=attachments['acceptance-output.json']
        require(verdict.get('capture_id')==manifest['capture_id'] and verdict.get('commit')==manifest['commit']
                and verdict.get('profile')==profile and type(verdict.get('verdict')) is int
                and verdict['verdict'] in (0,1),'run the verdict on the same staged evidence before bundling')
    with create_private(Path(output)) as output_file, zipfile.ZipFile(output_file,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST,json_bytes(manifest))
        if include_raw:
            for role,path in files.items():
                limit=CONTROL_LIMIT if role==REVIEW else input_limit(profile,role)
                wanted=manifest['attestation'] if role==REVIEW else manifest['inputs'][role]
                with archive.open(role,'w',force_zip64=True) as target:
                    require(measure(path,limit,target)==wanted,f'{role}: digest mismatch while bundling')
        archive.writestr('bundle-scope.json',json_bytes(dict(
            evidence_included=include_raw,physical_acceptance=None,requires_independent_review=True)))
        for name,report in attachments.items():
            archive.writestr(name,json_bytes(report))
    return dict(profile=profile,evidence_included=include_raw,physical_acceptance=None)
