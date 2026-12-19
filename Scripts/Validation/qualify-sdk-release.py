#!/usr/bin/env python3
"""Prepare release assets and verify exact local or public release downloads."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
from urllib.error import HTTPError
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
SCHEMA='aerospatial.sdk-release-asset/1'
ARCHIVE_LIMIT=256*1024**2
API_LIMIT=2*1024**2
MANIFEST_LIMIT=16*1024
LINUX_RUNTIME={'glibc':'2.35','glibcxx':'3.4.29','cxxabi':'1.3.13'}
PROJECT_LICENSE='share/licenses/aerospatial/LICENSE'
PROJECT_LICENSE_LIMIT=64*1024
RUNTIME_NOTICES=('GCC_RUNTIME_EXCEPTION.txt','GCC_RUNTIME_GPL.txt','TOOLCHAIN_COPYRIGHT.txt')
ALLOWED_REDIRECT_HOSTS={'api.github.com','github.com','release-assets.githubusercontent.com',
                        'objects.githubusercontent.com'}


def module(name):
    path=ROOT/'Scripts'/f'{name}.py'
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def validate_tag(value):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',value) and '..' not in value
            and not value.endswith(('.', '.lock')), 'invalid release tag')


def expectation(tag,revision,manifest_sha,minor):
    validate_tag(tag)
    require(re.fullmatch(r'[0-9a-f]{40}',revision),'invalid release revision')
    require(re.fullmatch(r'[0-9a-f]{64}',manifest_sha),'invalid expected manifest SHA-256')
    require(re.fullmatch(r'[0-9]{1,3}',str(minor)) and 0<=int(minor)<=999,'invalid SDK minor')
    return tag,revision,manifest_sha,int(minor)


def host():
    system=platform.system()
    cpu=platform.machine().lower()
    cpu={'amd64':'x86_64','aarch64':'arm64'}.get(cpu,cpu)
    require(system in ('Windows','Darwin','Linux') and cpu in ('x86_64','arm64'),
            'unsupported SDK verification host')
    return system,cpu


def names():
    system,cpu=host()
    return f'sdk-{system.lower()}-{cpu}.tar.gz',f'sdk-{system.lower()}-{cpu}.json'


def file_sha(path,limit):
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=limit,
            'unexpected SDK asset type or size')
    with path.open('rb') as stream:
        digest=hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024*1024),b''):
            digest.update(chunk)
        return digest.hexdigest()


def source_project_license(revision):
    """Read canonical Git blob bytes, not checkout bytes affected by line endings."""
    require(isinstance(revision,str) and re.fullmatch(r'[0-9a-f]{40}',revision),
            'invalid project LICENSE source revision')
    obj=f'{revision}:LICENSE'
    for checkout in (ROOT,ROOT/'legacy-source'):
        if not checkout.is_dir():
            continue
        size=subprocess.run(['git','-C',str(checkout),'cat-file','-s',obj],
                            capture_output=True,timeout=15)
        if size.returncode!=0:
            continue
        require(size.stdout.strip().isdigit() and 0<int(size.stdout)<=PROJECT_LICENSE_LIMIT,
                'unexpected project LICENSE source size')
        blob=subprocess.run(['git','-C',str(checkout),'cat-file','blob',obj],check=True,
                            capture_output=True,timeout=15).stdout
        require(len(blob)==int(size.stdout) and blob.startswith(b'MIT License\n'),
                'pinned project LICENSE is not the original MIT notice')
        return blob
    raise ValueError('project LICENSE unavailable at pinned source revision')


def check_project_license(prefix,revision,metadata):
    """Require exact source notice in the extracted tree and the pinned manifest."""
    source=source_project_license(revision)
    expected=dict(path=PROJECT_LICENSE,sha256=hashlib.sha256(source).hexdigest())
    require(metadata==expected,'release manifest project LICENSE differs from pinned source revision')
    root=Path(prefix).resolve(strict=True)
    path=root/PROJECT_LICENSE
    require(path.is_file() and path.resolve(strict=True)==path and not path.is_symlink()
            and path.stat().st_size==len(source) and path.read_bytes()==source,
            'SDK archive requires the exact project LICENSE from the pinned source revision')
    return expected


def expected_export_names(minor):
    require(type(minor) is int and minor in (4,6),'no approved export surface for SDK ABI')
    surface = {4: 'legacy', 6: 'current'}[minor]
    entry=ROOT/'Scripts'/'Distribution'/f'sdk-public-{surface}.symbols'
    symbols=entry.read_text(encoding='ascii').splitlines()
    require(symbols==sorted(set(symbols)) and len(symbols)>=100
            and all(re.fullmatch(r'as_[a-z0-9_]+',value) for value in symbols),
            'invalid pinned SDK export allowlist')
    return set(symbols)


def require_exact_exports(observed,minor):
    observed=list(observed)
    expected=expected_export_names(minor)
    extra=sorted(set(observed)-expected)
    missing=sorted(expected-set(observed))
    require(len(observed)==len(set(observed)) and not extra and not missing,
            'SDK export boundary mismatch; extra='+','.join(extra[:12])+'; missing='+','.join(missing[:12]))
    return len(observed)


def pe_policy():
    path=ROOT/'Scripts'/'Distribution'/'sdk-pe-contract.py'
    loader=importlib.util.spec_from_file_location('sdk_pe_contract',path)
    model=importlib.util.module_from_spec(loader)
    loader.loader.exec_module(model)
    return model


def check_windows_runtime(library):
    if host()[0]!='Windows':
        return None
    policy=pe_policy()
    return dict(crt='static',system_imports=policy.require_system_dependencies(policy.Image(library).imports()))


def check_export_boundary(library,minor):
    system,_=host()
    if system=='Windows':
        symbols=pe_policy().Image(library).exports()
    else:
        tool=shutil.which('nm')
        require(tool is not None,'SDK export qualification requires a native nm')
        flags=['-gUj'] if system=='Darwin' else ['-D','--defined-only','--format=posix']
        report=subprocess.run([tool,*flags,str(library)],capture_output=True,text=True,check=True,timeout=30)
        if system=='Darwin':
            symbols=[line.strip()[1:] if line.strip().startswith('_') else line.strip()
                     for line in report.stdout.splitlines() if line.strip()]
        else:
            symbols=[line.split()[0] for line in report.stdout.splitlines() if line.strip()]
    count=require_exact_exports(symbols,minor)
    digest=hashlib.sha256(('\n'.join(sorted(symbols))+'\n').encode('ascii')).hexdigest()
    return dict(count=count,sha256=digest)


def check_linux_runtime(library):
    """Inspect the ELF's actual version needs before running it on any host."""
    if host()[0]!='Linux':
        return None
    analyzer=shutil.which('readelf')
    require(analyzer is not None,'Linux SDK qualification requires binutils readelf')
    output=subprocess.run([analyzer,'--dynamic','--version-info','--wide',str(library)],check=True,
                          capture_output=True,text=True,timeout=15,env=dict(os.environ,LC_ALL='C'))
    heading=re.search(r'^Version needs section ',output.stdout,re.M)
    require(heading is not None,'Linux SDK has no inspectable ELF version needs')
    needs=output.stdout[heading.start():]
    needs=re.split(r'\nVersion (?:symbols|definition) section ',needs,maxsplit=1)[0]
    requested=re.findall(r'\bName:\s+((?:GLIBCXX|GLIBC|CXXABI)_[^\s]+)',needs)
    require(any(name.startswith('GLIBC_') for name in requested),'Linux SDK has no declared glibc version needs')
    def numbers(value):
        fields=tuple(map(int,value.split('.')))
        return fields+(0,)*(3-len(fields))
    ceiling={'GLIBC':LINUX_RUNTIME['glibc'],'GLIBCXX':LINUX_RUNTIME['glibcxx'],
             'CXXABI':LINUX_RUNTIME['cxxabi']}
    excess=[]
    for name in requested:
        family,version=name.split('_',1)
        if (re.fullmatch(r'[0-9]{1,4}(?:\.[0-9]{1,4}){1,2}',version) is None
                or numbers(version)>numbers(ceiling[family])):
            excess.append(name)
    require(not excess,'Linux SDK requires symbols above the supported runtime baseline: '+', '.join(sorted(set(excess))))
    needed=re.findall(r'\(NEEDED\)[^\n]*\[(.*?)\]',output.stdout)
    require(needed and not any(lib.startswith('libstdc++.so') for lib in needed),
            'Linux SDK must not require an external libstdc++ shared library')
    symbol_tool=shutil.which('nm')
    require(symbol_tool is not None,'Linux SDK qualification requires binutils nm')
    exported=subprocess.run([symbol_tool,'-D','--defined-only','--format=posix',str(library)],check=True,
                            capture_output=True,text=True,timeout=15,env=dict(os.environ,LC_ALL='C'))
    symbols=[line.split()[0] for line in exported.stdout.splitlines() if line.strip()]
    require(symbols and all(re.fullmatch(r'as_[A-Za-z0-9_]+',name) for name in symbols),
            'Linux SDK exports a non-C ABI symbol')
    return dict(LINUX_RUNTIME)


def macho_macos_minimum(stream, architecture):
    """Read the pinned dylib's declared macOS minimum without loading it."""
    header=stream.read(32)
    require(len(header)==32 and architecture=='arm64','invalid macOS SDK header or architecture; Apple silicon is required')
    magic,cpu,_,kind,count,length,_,_=struct.unpack('<8I',header)
    require(magic==0xfeedfacf and cpu==0x0100000c and kind==6,
            'expected a thin Mach-O dylib matching the SDK architecture')
    require(0<count<=65536 and 8*count<=length<=8*1024**2,'invalid Mach-O load-command table')
    commands=stream.read(length)
    require(len(commands)==length,'truncated Mach-O load-command table')
    minima=[]
    offset=0
    for _ in range(count):
        require(offset+8<=length,'truncated Mach-O load command')
        command,size=struct.unpack_from('<II',commands,offset)
        require(8<=size<=length-offset and size%8==0,'invalid Mach-O load-command size')
        if command==0x32:  # LC_BUILD_VERSION
            require(size>=24,'invalid Mach-O build-version command')
            platform,version,_,tools=struct.unpack_from('<4I',commands,offset+8)
            require(platform==1 and size==24+8*tools,'invalid macOS build-version provenance')
            minima.append(version)
        elif command==0x24:  # LC_VERSION_MIN_MACOSX
            require(size==16,'invalid macOS minimum-version command')
            minima.append(struct.unpack_from('<I',commands,offset+8)[0])
        offset+=size
    require(offset==length and len(minima)==1 and minima[0]>0,
            'expected one unambiguous Mach-O macOS deployment target')
    minimum=minima[0]
    version=f'{minimum>>16}.{(minimum>>8)&255}.{minimum&255}'
    require(minimum==(27<<16),f'macOS SDK deployment target {version} must equal 27.0.0')
    return version


def check_macos_runtime(library):
    system,architecture=host()
    if system!='Darwin':
        return None
    with library.open('rb') as stream:
        return macho_macos_minimum(stream,architecture)


def bundle(prefix,output,tag,revision,minor):
    expectation(tag,revision,'0'*64,minor)
    require(not output.exists(),'output directory already exists')
    abi=module('qualify-sdk-abi')
    library=abi.installed_artifact(prefix)
    project_license=dict(path=PROJECT_LICENSE,
                         sha256=hashlib.sha256(source_project_license(revision)).hexdigest())
    check_project_license(prefix,revision,project_license)
    _,digest=abi.fingerprint(library)
    runtime_floor=check_linux_runtime(library)
    macos_floor=check_macos_runtime(library)
    windows_runtime=check_windows_runtime(library)
    exports=check_export_boundary(library,minor)
    abi.qualify(library,minor)
    require(abi.fingerprint(library)[1]==digest,'SDK changed while probing source')
    archive_name,manifest_name=names()
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.sdk-bundle-') as tmp:
        staging=Path(tmp)/'candidate'
        module('stage-sdk-candidate').stage(prefix,staging,revision)
        archive=staging/'sdk.tar.gz'
        signed_digest=file_sha(archive,ARCHIVE_LIMIT)
        check_root=Path(tmp)/'extracted'
        extract(archive,check_root)
        require(abi.fingerprint(abi.installed_artifact(check_root))[1]==digest,
                'archived SDK differs from tested install')
        check_project_license(check_root,revision,project_license)
        manifest=dict(project_license=project_license,sdk_public_exports=exports,schema=SCHEMA,release_tag=tag,revision=revision,abi_minor=minor,
                      platform=host()[0],architecture=host()[1],archive=archive_name,
                      archive_sha256=signed_digest,library_sha256=digest)
        if runtime_floor is not None:
            check_runtime_notices(check_root)
            manifest['linux_runtime_baseline']=runtime_floor
        if macos_floor is not None:
            manifest['macos_runtime_baseline']=macos_floor
        if windows_runtime is not None:
            manifest['windows_runtime']=windows_runtime
        output.mkdir(exist_ok=False)
        with archive.open('rb') as src,(output/archive_name).open('xb') as dest:
            shutil.copyfileobj(src,dest)
        manifest_path=output/manifest_name
        with manifest_path.open('x',encoding='utf-8') as stream:
            json.dump(manifest,stream,sort_keys=True)
            stream.write('\n')
        return dict(status='release-input-staged',archive=archive_name,manifest=manifest_name,
                    manifest_sha256=file_sha(manifest_path,MANIFEST_LIMIT),
                    archive_sha256=signed_digest,revision=revision,project_license=project_license,published=False)


def check_runtime_notices(prefix):
    directory=prefix/'share'/'licenses'/'aerospatial'
    for name in RUNTIME_NOTICES:
        require((directory/name).is_file() and not (directory/name).is_symlink()
                and (directory/name).stat().st_size>0,'Linux SDK is missing its GCC runtime license notices')


def extract(archive,output):
    with tarfile.open(archive,'r:gz') as packed:
        total=0
        entries=[]
        seen=set()
        aliases=set()
        for member in packed:
            name=PurePosixPath(member.name)
            require('\\' not in member.name and ':' not in member.name and not name.is_absolute()
                    and name.parts and '..' not in name.parts and name not in seen,
                    'unsafe or duplicate SDK archive path')
            require(len(entries)<2048 and (member.isfile() or member.isdir() or member.issym()),
                    'unsupported SDK archive entry')
            if member.isfile():
                total+=member.size
            if member.issym():
                target=PurePosixPath(member.linkname)
                require(target.parts and not target.is_absolute() and '..' not in target.parts
                        and '\\' not in member.linkname and ':' not in member.linkname,'unsafe SDK library alias')
                aliases.add(name)
            require(total<=ARCHIVE_LIMIT,'unpacked SDK archive exceeds limit')
            entries.append(member)
            seen.add(name)
        require(0<total<=ARCHIVE_LIMIT,'empty SDK archive')
        require(not any(ancestor in aliases for name in seen for ancestor in name.parents),
                'SDK archive has an entry under a library alias')
        output.mkdir(exist_ok=False)
        packed.extractall(output,members=entries,filter='data')


def verify(origin,expected,output,probe_dir):
    tag,revision,manifest_sha,minor=expected
    archive_name,manifest_name=names()
    manifest_path=origin/manifest_name
    require(file_sha(manifest_path,MANIFEST_LIMIT)==manifest_sha,'release manifest digest mismatch')
    document=json.loads(manifest_path.read_text(encoding='utf-8'))
    require(isinstance(document,dict) and document.get('schema')==SCHEMA
            and document.get('release_tag')==tag and document.get('revision')==revision
            and type(document.get('abi_minor')) is int and document['abi_minor']==minor
            and document.get('platform')==host()[0] and document.get('architecture')==host()[1]
            and document.get('archive')==archive_name,'release manifest identity mismatch')
    for key in ('archive_sha256','library_sha256'):
        require(isinstance(document.get(key),str) and re.fullmatch(r'[0-9a-f]{64}',document[key]),
                f'invalid {key}')
    archive=origin/archive_name
    require(file_sha(archive,ARCHIVE_LIMIT)==document['archive_sha256'],'release archive digest mismatch')
    extract(archive,output)
    project_license=check_project_license(output,revision,document.get('project_license'))
    abi=module('qualify-sdk-abi')
    library=abi.installed_artifact(output)
    require(abi.fingerprint(library)[1]==document['library_sha256'],'extracted library digest mismatch')
    exports=check_export_boundary(library,minor)
    require(exports==document.get('sdk_public_exports'),'release manifest export boundary differs from binary')
    if host()[0]=='Linux':
        runtime_floor=check_linux_runtime(library)
        require(document.get('linux_runtime_baseline')==runtime_floor,'Linux SDK runtime baseline metadata mismatch')
        check_runtime_notices(output)
    elif host()[0]=='Darwin':
        require(document.get('macos_runtime_baseline')==check_macos_runtime(library),
                'macOS SDK runtime baseline metadata mismatch')
    elif host()[0]=='Windows':
        require(document.get('windows_runtime')==check_windows_runtime(library),
                'Windows SDK runtime dependency manifest differs from binary')
    invoke=[sys.executable,ROOT/'Scripts'/'qualify-sdk-abi.py','--pinned-install-tree',
            str(minor),document['library_sha256'],output,'--legacy-probe-dir',probe_dir]
    if minor>=6:
        invoke.append('--installed-languages')
    env=dict(os.environ)
    env['PYTHONPATH']=os.pathsep.join(filter(None,(str(ROOT),env.get('PYTHONPATH'))))
    result=subprocess.run(invoke,capture_output=True,text=True,timeout=360,env=env)
    require(result.returncode==0,'native release asset probe failed: '+(result.stderr+result.stdout)[:4096])
    reports=json.loads(result.stdout)
    require(len(reports)==1 and reports[0].get('legacy_runtime_client'),
            'legacy client evidence missing for release asset')
    if minor>=6:
        languages=reports[0].get('installed_language_contracts',{})
        check_states={'c':'passed','python':'passed',
                      'swift':'not-supported' if host()[0]=='Windows' else 'passed'}
        require(languages.get('sdk_sha256')==document['library_sha256'] and
                all(languages.get(lang,{}).get('status')==state for lang,state in check_states.items()),
                'current release language matrix is missing or points to a different SDK artifact')
    return dict(tag=tag,revision=revision,manifest_sha256=manifest_sha,
                archive_sha256=document['archive_sha256'],project_license=project_license,
                sdk_public_exports=exports,native=reports[0])


class FixedGitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parsed=urlsplit(newurl)
        require(parsed.scheme=='https' and parsed.hostname in ALLOWED_REDIRECT_HOSTS
                and parsed.port in (None,443) and not parsed.username and not parsed.password,
                'unexpected GitHub redirect origin')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def download(url,dest,limit):
    request=Request(url,headers={'User-Agent':'AeroSpatial-release-verification','Accept':'application/json'
                                 if url.startswith('https://api.github.com/') else '*/*'})
    with build_opener(FixedGitHubRedirect()).open(request,timeout=30) as source:
        if dest is None:
            blob=source.read(limit+1)
            require(len(blob)<=limit,'GitHub metadata exceeds limit')
            return json.loads(blob)
        count=0
        with dest.open('xb') as output:
            for block in iter(lambda:source.read(1024**2),b''):
                count+=len(block)
                require(count<=limit,'downloaded SDK asset exceeds limit')
                output.write(block)


def fetched_release(repo,expected,folder,*,require_prerelease=False):
    tag,revision,_,_=expected
    api=f'https://api.github.com/repos/{repo}'
    try:
        info=download(f'{api}/releases/tags/{tag}',None,API_LIMIT)
    except HTTPError as error:
        if error.code==404:
            raise ValueError(f'public release is absent for {repo}/{tag} (HTTP 404)') from None
        raise
    require(info.get('draft') is False and info.get('tag_name')==tag and info.get('published_at'),
            'expected a published GitHub release or prerelease')
    require(not require_prerelease or info.get('prerelease') is True, 'expected prerelease visibility')
    target=download(f'{api}/git/ref/tags/{tag}',None,API_LIMIT)['object']
    # Annotated and lightweight tags are both supported, with a finite walk.
    for _ in range(4):
        if target.get('type')!='tag':
            break
        sha=target.get('sha','')
        require(re.fullmatch(r'[0-9a-f]{40}',sha),'invalid annotated GitHub tag digest')
        target=download(f'{api}/git/tags/{sha}',None,API_LIMIT)['object']
    require(target.get('type')=='commit' and target.get('sha')==revision,
            'published release tag does not resolve to the pinned SDK revision')
    assets=info.get('assets',[])
    archive_name,manifest_name=names()
    folder.mkdir(exist_ok=False)
    signature_name = manifest_name.removesuffix('.json') + '.sigstore.json'
    from aerospatial_tools.Distribution.sdk_release_signatures import SIGNATURE_LIMIT
    for name,limit in ((manifest_name,MANIFEST_LIMIT),(archive_name,ARCHIVE_LIMIT),
                       (signature_name,SIGNATURE_LIMIT)):
        candidates=[asset for asset in assets if asset.get('name')==name]
        url=f'https://github.com/{repo}/releases/download/{tag}/{name}'
        require(len(candidates)==1 and candidates[0].get('state')=='uploaded'
                and candidates[0].get('browser_download_url')==url
                and type(candidates[0].get('size')) is int and 0<candidates[0]['size']<=limit,
                f'published release asset is missing or invalid: {name}')
        download(url,folder/name,limit)
        require((folder/name).stat().st_size==candidates[0]['size'],'GitHub asset size mismatch')


def verify_notice_matrix(root, legacy_revision, current_revision):
    """Independently verify all six archived project license notices without native loading."""
    expected_systems = (("darwin", "arm64"), ("linux", "x86_64"), ("windows", "x86_64"))
    names = {f"sdk-{system}-{arch}{extension}"
             for system, arch in expected_systems for extension in (".tar.gz", ".json")}
    receipts = []
    with tempfile.TemporaryDirectory(prefix="sdk-notice-review-") as tmp:
        for role, revision in (("old", legacy_revision), ("new", current_revision)):
            folder = Path(root) / role
            require(folder.is_dir() and not folder.is_symlink()
                    and {path.name for path in folder.iterdir()} == names,
                    "expected exact three platform packages for each generation")
            for system, arch in expected_systems:
                stem = f"sdk-{system}-{arch}"
                manifest_path, archive = folder / f"{stem}.json", folder / f"{stem}.tar.gz"
                manifest_pin = file_sha(manifest_path, MANIFEST_LIMIT)
                document = json.loads(manifest_path.read_bytes())
                archive_pin = file_sha(archive, ARCHIVE_LIMIT)
                require(document.get("schema") == SCHEMA and document.get("revision") == revision
                        and document.get("platform", "").lower() == system
                        and document.get("architecture") == arch and document.get("archive") == archive.name
                        and document.get("archive_sha256") == archive_pin, "SDK package identity mismatch")
                unpacked = Path(tmp) / f"{role}-{stem}"
                extract(archive, unpacked)
                license = check_project_license(unpacked, revision, document.get("project_license"))
                receipts.append(dict(role=role, target=stem, revision=revision, archive_sha256=archive_pin,
                                     manifest_sha256=manifest_pin, license_sha256=license["sha256"]))
    return dict(status="passed", verified=len(receipts), receipts=receipts)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(required=True,dest='operation')
    pack=cmds.add_parser('bundle')
    pack.add_argument('install_tree',type=Path)
    pack.add_argument('output',type=Path)
    pack.add_argument('tag')
    pack.add_argument('revision')
    pack.add_argument('minor',type=int)
    for name in ('published','local'):
        command=cmds.add_parser(name)
        if name=='published':
            command.add_argument('repo')
            command.add_argument('--require-prerelease',action='store_true')
        else:
            command.add_argument('old_assets',type=Path)
            command.add_argument('new_assets',type=Path)
        command.add_argument('legacy_probe_dir',type=Path)
        for role in ('old','new'):
            command.add_argument(f'--{role}',required=True,nargs=4,
                metavar=('TAG','REVISION','MANIFEST_SHA256','EXPECTED_MINOR'))
    args=parser.parse_args()
    try:
        if args.operation=='bundle':
            report=bundle(args.install_tree,args.output,args.tag,args.revision,args.minor)
        else:
            if args.operation=='published':
                require(re.fullmatch(r'[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}',args.repo)
                        and args.repo.split('/')[1] not in ('.','..'),'invalid GitHub repository')
            old,new=expectation(*args.old),expectation(*args.new)
            require(old[0]!=new[0] and old[1]!=new[1] and old[3]<new[3],'invalid old/new release matrix')
            with tempfile.TemporaryDirectory(prefix='sdk-release-review-') as tmp:
                space=Path(tmp)
                if args.operation=='published':
                    folders=(space/'old-download',space/'new-download')
                    for expected,folder in zip((old,new),folders):
                        fetched_release(args.repo,expected,folder,require_prerelease=args.require_prerelease)
                    # The new source revision pins the signer for both generations,
                    # while each attested manifest separately pins its own source.
                    from aerospatial_tools.Distribution.sdk_release_signatures import verify_pair
                    archive_name, manifest_name = names()
                    bundle_name = manifest_name.removesuffix('.json') + '.sigstore.json'
                    for folder in folders:
                        verify_pair(folder/archive_name, folder/manifest_name, folder/bundle_name, new[1])
                else:
                    folders=(args.old_assets,args.new_assets)
                rows=[verify(folder,expected,space/role,args.legacy_probe_dir)
                      for folder,expected,role in zip(folders,(old,new),('old','new'))]
            report=dict(status='passed',source=('published-github-release' if args.operation=='published'
                                                else 'local-unpublished-assets'),platform=host()[0],
                        architecture=host()[1],results=rows)
        print(json.dumps(report,sort_keys=True))
        return 0
    except (ValueError,RuntimeError,OSError,AttributeError,KeyError,TypeError,tarfile.TarError,
            subprocess.SubprocessError) as error:
        parser.exit(1,f'SDK release gate: {error}\n')


if __name__=='__main__':
    if sys.version_info < (3,10) or not hasattr(tarfile,'data_filter'):
        print("SDK release verification requires Python 3.10+ with tarfile extraction filters (CPython 3.10.12 or newer patch release).",file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main())
