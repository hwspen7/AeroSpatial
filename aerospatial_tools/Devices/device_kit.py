"""Portable host commands for passive device evidence and approved local collectors."""
import argparse
import importlib.util
from math import isfinite
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from aerospatial_tools.Devices import device_workspace as workspace

PROFILES=Path(__file__).resolve().with_name('device_profiles.json')
PACKAGE_ROOT=Path(__file__).resolve().parents[2]
GATE='aerospatial_tools.PhysicalEvidence.device_evidence_gate'


def profiles():
    values=workspace.document(PROFILES)
    workspace.require(len(values)==6 and all(v['inputs'] and v['thresholds'] and v['collector'] for v in values.values()),
                      'installed device profiles are incomplete')
    return values


def environment():
    env=os.environ.copy()
    env['PYTHONPATH']=os.pathsep.join(filter(None,(str(PACKAGE_ROOT),env.get('PYTHONPATH'))))
    return env


def neutral_runtime():
    return dict(platform=platform.system(),architecture=platform.machine(),
                host_os_release=platform.release(),python_version=platform.python_version(),
                review_dependencies=importlib.util.find_spec('cryptography') is not None,
                review_verifier=importlib.util.find_spec('aerospatial_tools.Devices.physical_attestation') is not None,
                nvidia_driver=shutil.which('nvidia-smi') is not None,
                apple_foundation=platform.system()=='Darwin' and platform.machine()=='arm64'
                and Path('/usr/bin/xcrun').is_file(),
                apple_sampler=Path(__file__).resolve().with_name('apple-thermal-sampler.swift').is_file(),
                hardware_attested=False)


def output(value):
    print(workspace.json_bytes(value).decode(),end='')


def prerequisites(profile,meta,config,trust_store,host_collector=None):
    runtime=neutral_runtime()
    missing=[]
    details=None
    if config is not None:
        details,_=workspace.config_plan(profile,meta,config)
        if details['source']!='fixture':
            if not runtime['review_dependencies'] or not runtime['review_verifier']:
                missing.append('independent review: install the privacy (cryptography) extra')
            if trust_store is None or not trust_store.is_file():
                missing.append('owner-pinned independent witness public-key registry')
            else:
                if workspace.document(trust_store).get('schema')!='aerospatial.physical-trust/1':
                    missing.append('valid owner-pinned independent witness registry')
            if 'attestation' not in details:
                missing.append('independent signed physical review bound to the capture')
    if host_collector=='nvidia' and not runtime['nvidia_driver']:
        missing.append('NVIDIA driver and nvidia-smi')
    elif host_collector=='apple' and not (runtime['apple_foundation'] and runtime['apple_sampler']):
        missing.append('Apple silicon macOS, Xcode xcrun/swiftc and Apple thermal sampler')
    elif host_collector=='iphone' and (platform.system()!='Darwin' or not shutil.which('xcrun')):
        missing.append('macOS Xcode devicectl and an authorized paired physical iPhone')
    if not runtime['review_dependencies'] and config is None and profile is not None:
        missing.append('cryptography for independent physical review')
    return dict(runtime=runtime,configuration=details,missing=missing,profile=profile)


def gate(profile,meta,folder,trust_store,timeout,diagnostics):
    manifest,files=workspace.load_stage(profile,meta,folder)
    command=[sys.executable,'-m',GATE,'--timeout-seconds',str(timeout),profile,
             *[str(files[role]) for role in meta['inputs']]]
    result=subprocess.run(command,env=environment(),stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          text=True,errors='replace',timeout=timeout+5)
    diagnostics.append(result.stderr)
    workspace.require(workspace.load_stage(profile,meta,folder)[0]==manifest,'staged evidence changed during checking')
    if manifest['source']=='fixture':
        diagnostics.append('Fixture evidence is for the software gate only; physical result is 0.')
        return False
    if result.returncode!=0 or result.stdout!='1\n':
        return False
    workspace.require(trust_store is not None and workspace.REVIEW in files,
                      'independent signed physical review and an externally pinned trust store are required')
    if profile in ('airpods','passive-camera','iphone-endurance'):
        from aerospatial_tools.PhysicalEvidence.passive_device_evidence import IPHONE_APP_TRACE
        review=workspace.document(files['observations'],workspace.JSON_LIMIT)
        workspace.require(review.get('app_commit')==manifest['commit'],
                          'device report app commit differs from the signed capture revision')
        if profile=='iphone-endurance':
            workspace.require(review.get('raw_log_format') in (IPHONE_APP_TRACE,'aerospatial.iphone-resource-trace-set/1'),
                              'physical iPhone run requires the exact app resource trace format')
    if profile=='accelerator':
        review=workspace.document(files['profile'],workspace.JSON_LIMIT)
        if review.get('target')=='nvidia-cuda':
            from aerospatial_tools.Devices.nvidia_memory_pressure import validate_pressure
            workspace.require('pressure' in files and isinstance(review.get('device_uuid'),str),
                              'verified NVIDIA VRAM pressure and exact device UUID are required')
            workspace.require(validate_pressure(workspace.document(files['pressure']),device_uuid=review['device_uuid']),
                              'NVIDIA VRAM pressure did not establish actual enforced allocation denial')
    from aerospatial_tools.Devices.physical_attestation import verify_review
    witness=verify_review(files[workspace.REVIEW],trust_store,profile=profile,commit=manifest['commit'],
                          capture_id=manifest['capture_id'],source=manifest['source'],
                          digests={role:value['sha256'] for role,value in manifest['inputs'].items()})
    workspace.require(workspace.load_stage(profile,meta,folder)[0]==manifest,'staged evidence changed during review')
    diagnostics.append(f'Independent physical review verified: {witness}')
    return True


def review_capture(profile,meta,folder,trust_store,timeout,*,save=False,show_measurements=False):
    from aerospatial_tools.Devices.device_diagnostics import diagnostic_values
    diagnostics=[]
    manifest,files=workspace.load_stage(profile,meta,folder)
    if save:
        for name in ('environment-check.json','acceptance-output.json'):
            workspace.require(not (folder/name).exists() and not (folder/name).is_symlink(),
                              'will not overwrite saved verification artifacts')
    try:
        accepted=gate(profile,meta,folder,trust_store,timeout,diagnostics)
    except (OSError,ValueError,TypeError,KeyError,ImportError,RecursionError,subprocess.SubprocessError) as exc:
        diagnostics.append(f'Device kit unavailable: {exc}')
        accepted=False
    remarks='\n'.join(filter(None,diagnostics)).strip()
    if remarks:
        print(remarks,file=sys.stderr)
    thresholds=diagnostic_values(profile,meta,files,remarks)
    report=dict(profile=profile,commit=manifest['commit'],capture_id=manifest['capture_id'],
                verdict=int(accepted),software_fixture=manifest['source']=='fixture',
                diagnostics=remarks,actual_and_required=thresholds)
    if save:
        env=prerequisites(profile,meta,None,trust_store)
        env['source']=manifest['source']
        for name,value in (('environment-check.json',env),('acceptance-output.json',report)):
            with workspace.create_private(folder/name) as stream:
                stream.write(workspace.json_bytes(value))
    if show_measurements:
        output(report)
    return accepted


class GateParser(argparse.ArgumentParser):
    def print_help(self,file=None):
        super().print_help(file=file or sys.stderr)


def main():
    args=None
    binary=sys.argv[1:2] in (['run'],['gate'],['session'])
    try:
        profile_map=profiles()
        parser=GateParser(prog="aerospatial-device-kit",description=__doc__,
                          epilog='Direct local collectors: observe-nvidia and observe-apple (use --help).')
        sub=parser.add_subparsers(dest='command',required=True)
        for command in ('selfcheck','diagnose','capture','gate','run','bundle'):
            item=sub.add_parser(command)
            item.add_argument('profile',choices=profile_map,nargs='?' if command=='selfcheck' else None)
            if command in ('selfcheck','diagnose','capture','run'):
                item.add_argument('--config',type=Path,required=command in ('capture','run'))
                if command=='selfcheck':
                    item.add_argument('--host-collector',choices=('nvidia','apple','iphone'))
            if command in ('gate','bundle'):
                item.add_argument('--input',type=Path,required=True)
            if command in ('capture','run','bundle'):
                item.add_argument('--output',type=Path,required=True)
            if command=='diagnose':
                item.add_argument('--input',type=Path)
            if command in ('run','gate','diagnose','selfcheck'):
                item.add_argument('--trust-store',type=Path)
            if command in ('run','gate','diagnose'):
                item.add_argument('--timeout-seconds',type=float,default=120)
            if command in ('run','gate'):
                item.add_argument('--save-report',action='store_true')
            if command=='bundle':
                item.add_argument('--include-raw',action='store_true')
                item.add_argument('--device-info',type=Path)
        session=sub.add_parser('session',help='capture passive exports, validate and save evidence in one command')
        session.add_argument('profile',choices=profile_map)
        session.add_argument('--config',type=Path,required=True)
        session.add_argument('--output',type=Path,required=True)
        session.add_argument('--commit',required=True)
        session.add_argument('--source',choices=('fixture','device-export','instrument-export'),required=True)
        session.add_argument('--trust-store',type=Path)
        session.add_argument('--input',action='append',default=[])
        session.add_argument('--wait-seconds',type=int,default=0)
        session.add_argument('--review-wait-seconds',type=int,default=600)
        session.add_argument('--timeout-seconds',type=float,default=120)
        session.add_argument('--iphone-resource')
        session.add_argument('--bundle-id')
        session.add_argument('--resource-file')
        # Dedicated collectors have their original full command-line options.
        if sys.argv[1:2] in (['observe-nvidia'],['observe-apple']):
            script='nvidia_telemetry' if sys.argv[1]=='observe-nvidia' else 'apple_accelerator'
            return subprocess.run([sys.executable,'-m',f'aerospatial_tools.Devices.{script}',*sys.argv[2:]],
                                  env=environment(),stdin=subprocess.DEVNULL).returncode
        if sys.argv[1:2]==['observe-npu']:
            from aerospatial_tools.npu_memory_authority import inspect_npu_memory_authority
            operator=argparse.ArgumentParser(description='Read NPU allocation authority without allocating.')
            operator.add_argument('--maximum-bytes',type=int,required=True)
            operator.add_argument('--output',type=Path,required=True)
            params=operator.parse_args(sys.argv[2:])
            data=inspect_npu_memory_authority(params.maximum_bytes)
            with workspace.create_private(params.output) as file:
                file.write(workspace.json_bytes(data))
            print(f"NPU allocation refused: actual effective limit {data['effective_device_limit_bytes']}; "
                  f"required verified hard allocation at most {data['requested_maximum_bytes']} B",
                  file=sys.stderr)
            return 0 if data['allocation_authority'] else 2
        if sys.argv[1:2]==['observe-nvidia-pressure']:
            os.execve(sys.executable,[sys.executable,'-m','aerospatial_tools.Devices.nvidia_memory_pressure',
                                      *sys.argv[2:]],environment())
        args=parser.parse_args()
        if args.command=='selfcheck':
            workspace.require(args.profile or not args.config,'select a profile when checking a configuration')
            checked=prerequisites(args.profile,profile_map.get(args.profile),args.config,args.trust_store,args.host_collector)
            output(dict(profiles={args.profile:profile_map[args.profile]} if args.profile else profile_map,**checked))
            return 1 if checked['missing'] else 0
        meta=profile_map[args.profile]
        if args.command=='session':
            import time
            workspace.require(0<=args.wait_seconds<=7200 and 0<=args.review_wait_seconds<=3600
                              and isfinite(args.timeout_seconds) and 0<args.timeout_seconds<=3600,
                              'invalid collection, review, or gate time limit')
            checked=prerequisites(args.profile,meta,None,args.trust_store,'iphone' if args.iphone_resource else None)
            missing=checked['missing'] if args.source!='fixture' else []
            if args.source!='fixture':
                if args.trust_store is None or not args.trust_store.is_file():
                    missing.append('owner-pinned independent witness public-key registry')
                elif workspace.document(args.trust_store).get('schema')!='aerospatial.physical-trust/1':
                    missing.append('valid owner-pinned independent witness registry')
            workspace.require(not missing,'; '.join(missing))
            command=[sys.executable,'-m','aerospatial_tools.Devices.capture_intake',args.profile,
                     '--output',str(args.config),'--commit',args.commit,'--source',args.source,
                     '--wait-seconds',str(args.wait_seconds)]
            for role in args.input:
                command.extend(('--input',role))
            for name in ('iphone_resource','bundle_id','resource_file'):
                value=getattr(args,name)
                if value is not None:
                    command.extend(('--'+name.replace('_','-'),value))
            review=args.config.with_name(args.config.stem+'-independent-review.json')
            if args.source!='fixture':
                workspace.require(not review.exists() and not review.is_symlink(),'refusing to reuse an old review')
                command.extend(('--attestation',review.name))
            intake=subprocess.run(command,env=environment(),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                  timeout=args.wait_seconds+125)
            workspace.require(intake.returncode==0,'capture intake did not produce a valid configuration')
            if args.source!='fixture':
                print(f'Waiting for independent signed review: {review}',file=sys.stderr)
                deadline=time.monotonic()+args.review_wait_seconds
                while True:
                    try:
                        workspace.document(review)
                        break
                    except (OSError,ValueError,RecursionError):
                        workspace.require(time.monotonic()<deadline,
                                          'a complete independent signed physical review did not arrive')
                        time.sleep(min(.25,max(0,deadline-time.monotonic())))
            workspace.capture(args.profile,meta,args.config,args.output)
            accepted=review_capture(args.profile,meta,args.output,args.trust_store,args.timeout_seconds,save=True)
            print(int(accepted))
            return 0 if accepted else 1
        if args.command=='diagnose':
            if args.input is not None:
                workspace.require(args.config is None,'diagnose a configuration or a staged run, not both')
                workspace.require(isfinite(args.timeout_seconds) and 0<args.timeout_seconds<=3600,'invalid gate timeout')
                return 0 if review_capture(args.profile,meta,args.input,args.trust_store,
                                           args.timeout_seconds,show_measurements=True) else 1
            details=dict(profile=args.profile,collector=meta['collector'],thresholds=meta['thresholds'],
                         required_inputs=meta['inputs'],runtime=neutral_runtime(),physical_acceptance=None)
            if args.config is not None:
                details['configuration'],_=workspace.config_plan(args.profile,meta,args.config)
            output(details)
            return 0
        if args.command=='bundle':
            output(workspace.bundle(args.profile,meta,args.input,args.output,include_raw=args.include_raw,
                                    device_info=args.device_info))
            return 0
        if args.command in ('capture','run'):
            if args.command=='run':
                workspace.require(isfinite(args.timeout_seconds) and 0<args.timeout_seconds<=3600,'invalid gate timeout')
            manifest=workspace.capture(args.profile,meta,args.config,args.output)
            if args.command=='capture':
                output(manifest)
                return 0
        workspace.require(isfinite(args.timeout_seconds) and 0<args.timeout_seconds<=3600,'invalid gate timeout')
        accepted=review_capture(args.profile,meta,args.output if args.command=='run' else args.input,
                                args.trust_store,args.timeout_seconds,save=args.save_report)
        print(int(accepted))
        return 0 if accepted else 1
    except (OSError,ValueError,TypeError,KeyError,ImportError,RecursionError,subprocess.SubprocessError) as exc:
        print(f'Device kit unavailable: {exc}',file=sys.stderr)
    except KeyboardInterrupt:
        print('Device kit interrupted.',file=sys.stderr)
    except SystemExit as error:
        if not binary:
            return int(error.code)
    if binary:
        print('0')
    return 1


if __name__=='__main__':
    raise SystemExit(main())
