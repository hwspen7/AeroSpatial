#!/usr/bin/env python3
"""Probe exact installed shared libraries with independent consumers; no downloads."""
import argparse
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory

from aerospatial_tools.graph_sdk import Graph, HostModule, IMUBracket, IMUEndpoint, Port, Stamp
from aerospatial_tools.native_abi import _Info, load_sdk


def check(condition,message):
    if not condition:
        raise ValueError(message)


def missing_feature(build,path):
    try:
        build(path)
    except RuntimeError as exc:
        check('required features' in str(exc),'failed for a reason other than feature negotiation')
    else:
        raise ValueError('unsupported feature opened on older binary')


def installed_artifact(prefix,*,system=None):
    names={'Linux':'lib/libaerospatial_sdk.so',
           'Darwin':'lib/libaerospatial_sdk.dylib',
           'Windows':'bin/aerospatial_sdk.dll'}
    system=platform.system() if system is None else system
    if system not in names:
        raise ValueError('unsupported installed SDK platform')
    root=Path(prefix).resolve(strict=True)
    try:
        library=(root/names[system]).resolve(strict=True)
    except (OSError,RuntimeError) as exc:
        raise ValueError('canonical installed SDK library is missing') from exc
    if not library.is_relative_to(root):
        raise ValueError('installed SDK library alias points outside the SDK root')
    check(library.is_file(),'canonical installed SDK library is not a regular file')
    return library


def legacy_client(directory,path,expected_minor):
    name='legacy_sdk_runtime.exe' if platform.system()=='Windows' else 'legacy_sdk_runtime'
    executable=(Path(directory)/name).resolve(strict=True)
    proc=subprocess.run([str(executable),str(path),str(expected_minor)],capture_output=True,text=True,timeout=30)
    check(proc.returncode==0 and proc.stdout.strip()==f'legacy-sdk-client: ABI 1.{expected_minor} passed',
          f'legacy SDK runtime client failed: {proc.stderr.strip()[:512]}')
    return proc.stdout.strip()


def qualify(path,expected_minor):
    lib=load_sdk(path)
    info=_Info()
    check(lib.as_native_abi_info(c.byref(info),c.sizeof(info))==1,'unable to read ABI')
    check(info.minor==expected_minor,'library ABI minor does not match declared artifact')
    result=[]
    cue=lib.as_cue_engine_create
    cue.argtypes=[]
    cue.restype=c.c_void_p
    destroy=lib.as_cue_engine_destroy
    destroy.argtypes=[c.c_void_p]
    destroy.restype=None
    handle=cue()
    check(handle,'legacy cue engine creation failed')
    destroy(handle)
    result.append('legacy-cue-create/destroy')

    manifest='AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode a input 1 0 0\n'
    port=Port(6,3,6,17,1)
    stamp=Stamp(1,2,1,101,102,103,0)
    relay=lambda p:Graph(p,manifest,[('input',1,1,port)],deadline_ns=1_000_000_000)
    host=lambda p:Graph.from_host(p,manifest,[HostModule('input',1,'source',(port,),port,
                                                        lambda args:tuple(x*2 for x in args))],
                                  deadline_ns=1_000_000_000)
    for needed,build,expected in ((3,relay,(1.,2.,3.)),(4,host,(2.,4.,6.))):
        if expected_minor<needed:
            missing_feature(build,path)
            result.append(f'ABI-1.{needed}-feature-refused')
        else:
            with build(path) as graph:
                graph.push(stamp,port,(1,2,3))
                check(graph.read('a')==(stamp,port,expected,stamp.mapped_ns),'graph output mismatch')
            result.append(f'ABI-1.{needed}-graph-executed')
    if expected_minor<5:
        missing_feature(IMUBracket,path)
        result.append('ABI-1.5-feature-refused')
    else:
        imu=Port(1,6,2,17,1)
        lo=IMUEndpoint(Stamp(2,2,7,100,101,104,1),imu,9,(2,4,6,8,10,12))
        hi=IMUEndpoint(Stamp(2,2,8,112,113,115,1),imu,9,(14,16,18,20,22,24))
        derived=IMUBracket(path).evaluate(lo,hi,mapped_ns=105,uncertainty_ns=1,
                                          watermark_ns=125,window_ns=20,reference_clock=9)
        check(all(abs(x-y)<1e-12 for x,y in zip(derived,(6,8,10,12,14,16))),'IMU output mismatch')
        result.append('ABI-1.5-IMU-bracket-executed')
    if expected_minor>=3:
        with relay(path) as graph:
            graph.push(stamp,port,(1,2,3))
            if expected_minor>=6:
                check(graph.profile('a')['samples']==1,'actual graph worker profile did not record one attempt')
                result.append('ABI-1.6-graph-profile-executed')
            else:
                try:
                    graph.profile('a')
                except RuntimeError as error:
                    check('required features' in str(error),'graph profile missing for an unrelated reason')
                else:
                    raise ValueError('graph profiling unexpectedly satisfied on an older ABI')
                result.append('ABI-1.6-graph-profile-refused')
    return dict(abi=f'{info.major}.{info.minor}',feature_bits=info.features,
                platform=platform.system(),machine=platform.machine(),artifact=path.name,checks=result)


def installed_language_contracts(prefix, library, minor, digest):
    root=Path(prefix).resolve(strict=True)
    include=(root/'include').resolve(strict=True)
    header=(include/'aerospatial_runtime.h').resolve(strict=True)
    check(include.is_relative_to(root) and header.is_relative_to(include) and header.is_file(),
          'SDK installed headers escape the package or are missing')
    system=platform.system()
    cmake=shutil.which('cmake')
    check(cmake,'CMake is required for an independent installed C SDK consumer')
    swift=shutil.which('swiftc') if system in ('Darwin','Linux') else None
    check(swift or system=='Windows','Swift compiler is required on this SDK platform')
    source=Path(__file__).resolve().parents[1]/'Examples'/'SDKLanguage'

    def run(command,timeout=60):
        report=subprocess.run([str(x) for x in command],capture_output=True,text=True,timeout=timeout)
        check(report.returncode==0,
              f'installed SDK command failed ({Path(command[0]).name}): {(report.stderr+report.stdout)[-4096:]}')
        return report.stdout.strip()

    def probe(path,language):
        verdict=run([path,library,minor],30)
        check(verdict==f'installed-{language}-sdk: ABI 1.{minor} passed',
              f'unexpected installed {language} SDK verdict')
        return dict(status='passed',verdict=verdict)

    with TemporaryDirectory(prefix='as-sdk-consumers-') as tmp:
        work=Path(tmp)
        build=work/'build'
        run([cmake,'-S',source,'-B',build,'-DCMAKE_BUILD_TYPE=Release',
             f'-DAEROSPATIAL_INSTALLED_INCLUDE={include}'])
        run([cmake,'--build',build,'--config','Release','--target','sdk_current_c'])
        c_client=build/'probe-bin'/('sdk_current_c.exe' if system=='Windows' else 'sdk_current_c')
        c_result=probe(c_client,'c')
        swift_result=dict(status='not-supported',scope='Swift FFI distribution targets Linux and macOS')
        if swift:
            module=work/'module'
            module.mkdir()
            (module/'module.modulemap').write_text('module AeroInstalledC { header "installed.h" export * }',encoding='utf-8')
            (module/'installed.h').write_text(
                '#include <aerospatial_runtime.h>\n#include "sdk_loader_identity.h"\n',encoding='utf-8')
            executable=work/'sdk-swift'
            flags=['-Xcc','-D_GNU_SOURCE'] if system=='Linux' else []
            run([swift,'-module-cache-path',work/'cache','-I',module,'-Xcc','-I','-Xcc',include,'-Xcc','-I','-Xcc',source,
                 *flags,source/'current_client.swift','-o',executable],120)
            swift_result=probe(executable,'swift')
            swift_result['compiler']=run([swift,'--version'])
    return dict(library_path=str(library),sdk_sha256=digest,c=c_result,swift=swift_result,
                python=dict(status='passed',verdict='Python ABI negotiation, graph, and calibrated IMU bracket'))


def fingerprint(path):
    # These comparisons detect observable changes in a trusted qualification
    # directory. They do not make loading arbitrary libraries safe.
    def identity(info):
        check(stat.S_ISREG(info.st_mode),'SDK artifact is not a regular file')
        return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

    expected=identity(path.stat())
    digest=hashlib.sha256()
    with path.open('rb') as library:
        check(identity(os.fstat(library.fileno()))==expected,'SDK artifact changed during qualification')
        for chunk in iter(lambda:library.read(1024*1024),b''):
            digest.update(chunk)
        check(identity(os.fstat(library.fileno()))==expected,'SDK artifact changed during qualification')
    check(identity(path.stat())==expected,'SDK artifact changed during qualification')
    return expected,digest.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact',nargs=2,metavar=('EXPECTED_MINOR','INSTALLED_LIBRARY'),
                        action='append',default=[])
    parser.add_argument('--install-tree',nargs=2,metavar=('EXPECTED_MINOR','INSTALL_PREFIX'),
                        action='append',default=[])
    parser.add_argument('--pinned-artifact',nargs=3,metavar=('EXPECTED_MINOR','EXPECTED_SHA256','INSTALLED_LIBRARY'),
                        action='append',default=[])
    parser.add_argument('--pinned-install-tree',nargs=3,metavar=('EXPECTED_MINOR','EXPECTED_SHA256','INSTALL_PREFIX'),
                        action='append',default=[])
    parser.add_argument('--legacy-probe-dir',type=Path)
    parser.add_argument('--installed-languages',action='store_true')
    args=parser.parse_args()
    locations=([(False,minor,None,name) for minor,name in args.artifact]
              +[(True,minor,None,name) for minor,name in args.install_tree]
              +[(False,*entry) for entry in args.pinned_artifact]
              +[(True,*entry) for entry in args.pinned_install_tree])
    if not locations:
        parser.error('provide at least one installed or digest-pinned artifact')
    if args.installed_languages and (not args.pinned_install_tree or len(locations)!=len(args.pinned_install_tree)):
        parser.error('--installed-languages requires a digest-pinned install tree')
    results=[]
    for tree,minor,expected_digest,name in locations:
        try:
            minor_number=int(minor)
            if expected_digest is not None:
                check(re.fullmatch(r'[0-9a-f]{64}',expected_digest) is not None,'invalid expected SDK SHA-256')
            path=installed_artifact(name) if tree else Path(name).resolve(strict=True)
            before=fingerprint(path)
            if expected_digest is not None:
                check(before[1]==expected_digest,'SDK artifact digest mismatch before loading')
            if args.installed_languages:
                check(minor_number>=6,'installed language contract requires the current SDK ABI')
            result=qualify(path,minor_number)
            if args.installed_languages:
                result['installed_language_contracts']=installed_language_contracts(name,path,minor_number,before[1])
            if args.legacy_probe_dir is not None:
                result['legacy_runtime_client']=legacy_client(args.legacy_probe_dir,path,minor_number)
            check(fingerprint(path)==before,'SDK artifact changed during qualification')
            result['sha256']=before[1]
            if expected_digest is not None:
                result['expected_sha256']=expected_digest
            results.append(dict(status='passed',**result))
        except (ValueError,RuntimeError,OSError,AttributeError,subprocess.SubprocessError) as exc:
            results.append(dict(status='failed',artifact=Path(name).name,expected_minor=minor,error=str(exc)))
    print(json.dumps(results,sort_keys=True))
    return int(any(result['status']!='passed' for result in results))


if __name__=='__main__':
    raise SystemExit(main())
