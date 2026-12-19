"""Clean, hash-only dependency and wheel receipt."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import venv

ROOT=Path(__file__).resolve().parents[2]
FILES=Path(__file__).resolve().parent
PIN=re.compile(r'([a-z0-9][a-z0-9_.-]*)==([a-z0-9.+!_-]+)(?:\s*;\s*[^\\]+?)?\s+((?:--hash=sha256:[a-f0-9]{64}\s*)+)',re.I)


def normalize(value):
    return re.sub(r'[-_.]+','-',value).lower()


def locked_rows(text):
    rows={}
    for line in text.replace('\\\n',' ').splitlines():
        line=line.strip()
        if not line or line.startswith('#'):
            continue
        match=PIN.fullmatch(line)
        if not match:
            raise ValueError('lock contains an unhashed or non-exact requirement')
        name,version,hashes=match.groups()
        rows.setdefault((normalize(name),version),set()).update(re.findall('[a-f0-9]{64}',hashes))
    if not rows:
        raise ValueError('empty dependency lock')
    return rows


def verify_build_backend(text, pins):
    section = re.search(r'(?m)^\[build-system\]\s*\n([\s\S]*?)(?=^\[|\Z)', text)
    configured = re.search(r'(?m)^requires ?= ?(\[[^\n]*\])$', section[1]) if section else None
    if not configured:
        raise ValueError('build backend requires an exact reviewed dependency list')
    entries = json.loads(configured[1])
    reviewed = {}
    for entry in entries:
        name, operator, version = entry.partition('==')
        if not operator or (normalize(name), version) not in pins or normalize(name) in reviewed:
            raise ValueError('isolated build backend is not included in the profile lock')
        reviewed[normalize(name)] = version
    if not reviewed:
        raise ValueError('missing build backend requirements')
    return reviewed


def verify_actions(workflows, reviewed, *, all_workflows=False):
    seen={}
    for path,content in workflows.items():
        unquoted=content.replace(chr(34),'').replace(chr(39),'')
        if not all_workflows and not re.search(r'(?m)^\s*(?:[a-z-]+:\s*write|permissions:\s*write-all)\s*(?:#.*)?$',unquoted):
            continue
        for line in content.splitlines():
            value=re.search(r'(?:^|\s)uses:\s*([^\s#]+)',line)
            if value is None:
                if re.search(r'\buses:',line):
                    raise ValueError(f'unsupported workflow reference syntax in {path}')
                continue
            name,separator,ref=value.group(1).strip('\'"').partition('@')
            if (not separator or not re.fullmatch('[a-f0-9]{40}',ref)
                    or reviewed.get(name,{}).get('commit')!=ref):
                raise ValueError(f'unreviewed action in {path}: {name}@{ref}')
            seen[name]=ref
    if not seen:
        raise ValueError('no reviewed write-capable workflow references')
    return seen


def verify_hosted_toolchains(workflows, toolchains, actions):
    images = {}
    for path, contents in workflows.items():
        for container in re.findall(r'(?m)^\s*container:\s*(\S+)\s*$', contents):
            image, separator, digest = container.partition('@')
            if (not separator or not re.fullmatch(r'sha256:[a-f0-9]{64}', digest)
                    or toolchains['images'].get(image) != digest):
                raise ValueError(f'CI image is not pinned to a reviewed digest: {path} {container}')
            images[image] = digest
    if images != toolchains['images'] or not images:
        raise ValueError('CI image lock coverage changed')
    checked_actions = verify_actions(workflows, actions, all_workflows=True)
    return dict(images=images, actions_count=len(checked_actions))


def run(command,cwd=ROOT):
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=420)
    if result.returncode:
        raise ValueError(f'command failed ({result.returncode}): {command[:4]!r}\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}')
    return result.stdout


def verify_installed_inventory(rows, components):
    actual = {}
    for raw_name, version in rows:
        name = normalize(raw_name)
        if name in actual:
            raise ValueError(f'duplicate installed distribution: {name}')
        actual[name] = version
    expected = {name: item['version'] for name, item in components.items()}
    actual_lock = {name: version for name, version in actual.items() if name != 'pip'}
    mismatched = sorted(name for name in set(actual_lock) | set(expected)
                        if actual_lock.get(name) != expected.get(name))
    if mismatched or 'pip' not in actual:
        names = mismatched if 'pip' in actual else mismatched + ['pip']
        raise ValueError(f'environment has extra, missing or substituted distributions: {", ".join(names)}')
    return actual


def receipt(profile):
    if profile=='cuda' and (platform.system(),platform.machine().lower())!=('Linux','x86_64'):
        raise ValueError('CUDA simulator lock requires Linux x86_64')
    lock=FILES/(profile+'.lock')
    pins=locked_rows(lock.read_text(encoding='utf-8'))
    build_backend=verify_build_backend((ROOT/'pyproject.toml').read_text(encoding='utf-8'),pins)
    workflows={p.name:p.read_text(encoding='utf-8') for p in (ROOT/'.github/workflows').glob('*.yml')}
    actions_manifest=json.loads((FILES/'actions.json').read_text(encoding='utf-8'))
    toolchain_path=FILES/'toolchains.json'
    checked_toolchains=verify_hosted_toolchains(workflows,json.loads(toolchain_path.read_text(encoding='utf-8')),
                                               actions_manifest)
    actions=verify_actions(workflows,actions_manifest)
    with tempfile.TemporaryDirectory(prefix='as-dependencies-') as temp:
        root=Path(temp)
        venv.EnvBuilder(with_pip=True).create(root/'env')
        python=root/'env'/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
        pip=[str(python),'-I','-m','pip','--isolated','--disable-pip-version-check']
        report=root/'report.json'
        # Python 3.10 and 3.11 ensurepip can seed setuptools. Remove that
        # copy explicitly so the hash-only install leaves exactly one record.
        run([*pip, 'uninstall', '--yes', 'setuptools'], cwd=root)
        run([*pip,'install','--no-cache-dir','--require-hashes',
             '--only-binary=:all:','--index-url','https://pypi.org/simple','-r',str(lock),'--report',str(report)])
        resolved=json.loads(report.read_text(encoding='utf-8'))['install']
        components={}
        for item in resolved:
            metadata=item['metadata']
            name,version=normalize(metadata['name']),metadata['version']
            artifact=item['download_info']
            digest=artifact['archive_info']['hashes']['sha256']
            if name in components or digest not in pins.get((name,version),set()):
                raise ValueError(f'unlocked installed component: {name}')
            components[name]={'version':version,'sha256':digest,'wheel':artifact['url'].rsplit('/',1)[-1]}
        required={'setuptools','wheel','numpy','scipy','onnxruntime','playwright','cryptography'}
        if profile=='cuda':
            required.update(('numba-cuda','cuda-bindings','nvidia-cuda-runtime-cu12'))
        if not required<=components.keys():
            raise ValueError('resolved component receipt incomplete')
        installed=json.loads(run([str(python), '-I', '-c',
            'import importlib.metadata as m, json; '
            'print(json.dumps([(d.metadata["Name"], d.version) for d in m.distributions()]))'],
            cwd=root))
        actual=verify_installed_inventory(installed, components)
        run([*pip,'check'])
        wheel_dir=root/'wheel'
        isolated=root/'source'
        isolated.mkdir()
        for name in run(['git','ls-files','-z','--','pyproject.toml','aerospatial_tools','LICENSE']).split('\x00'):
            if not name:
                continue
            source=ROOT/name
            if not source.is_file() or source.is_symlink():
                raise ValueError(f'invalid tracked build source: {name}')
            target=isolated/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
        run([*pip,'wheel','--no-deps','--no-build-isolation','--no-index','-w',str(wheel_dir),str(isolated)])
        wheel,=wheel_dir.glob('*.whl')
        run([*pip,'install','--no-deps','--no-build-isolation','--no-index',str(wheel)])
        run([str(python),'-I','-c','import aerospatial_tools.cli, cv2, scipy, onnxruntime, playwright'],cwd=root)
        browser_manifest=run([str(python),'-I','-c',
            'from hashlib import sha256; from pathlib import Path; import playwright; '
            'print(sha256((Path(playwright.__file__).parent/"driver/package/browsers.json").read_bytes()).hexdigest())'],cwd=root).strip()
        if not re.fullmatch('[a-f0-9]{64}',browser_manifest):
            raise ValueError('Playwright browser manifest missing')
        return dict(passed=True,browser_manifest_sha256=browser_manifest,profile=profile,platform=platform.system(),machine=platform.machine(),
                    python=platform.python_version(),installer=actual['pip'],lock_sha256=sha256(lock.read_bytes()).hexdigest(),
                    project_wheel=dict(name=wheel.name,sha256=sha256(wheel.read_bytes()).hexdigest()),
                    resolved=components,build_backend=build_backend,reviewed_write_workflow_actions=actions,
                    hosted_toolchains=checked_toolchains, toolchain_sha256=sha256(toolchain_path.read_bytes()).hexdigest())


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=('runtime','cuda'),default='runtime')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    try:
        result=receipt(args.profile)
        text=json.dumps(result,sort_keys=True,allow_nan=False)
        if args.output is not None:
            with args.output.open('x',encoding='utf-8') as out:
                out.write(text+'\n')
        print(text)
        return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        parser.exit(1,f'dependency qualification failed: {error}\n')


if __name__=='__main__':
    raise SystemExit(main())
