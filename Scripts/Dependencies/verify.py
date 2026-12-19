"""Clean, hash-only dependency and wheel receipt."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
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


def verify_actions(workflows, reviewed):
    seen={}
    for path,content in workflows.items():
        if not re.search(r'(?m)^\s*[a-z-]+:\s*write\s*(?:#.*)?$',content):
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
                raise ValueError(f'unreviewed action in write-capable workflow {path}: {name}@{ref}')
            seen[name]=ref
    if not seen:
        raise ValueError('no reviewed write-capable workflow references')
    return seen


def run(command,cwd=ROOT):
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=420)
    if result.returncode:
        raise ValueError(f'command failed ({result.returncode}): {command[:4]!r}\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}')
    return result.stdout


def receipt(profile):
    lock=FILES/(profile+'.lock')
    pins=locked_rows(lock.read_text(encoding='utf-8'))
    actions=verify_actions({p.name:p.read_text(encoding='utf-8') for p in (ROOT/'.github/workflows').glob('*.yml')},
                           json.loads((FILES/'actions.json').read_text(encoding='utf-8')))
    with tempfile.TemporaryDirectory(prefix='as-dependencies-') as temp:
        root=Path(temp)
        venv.EnvBuilder(with_pip=True).create(root/'env')
        python=root/'env'/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
        pip=[str(python),'-I','-m','pip','--isolated','--disable-pip-version-check']
        report=root/'report.json'
        run([*pip,'install','--no-cache-dir','--ignore-installed','--require-hashes',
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
        if not {'setuptools','wheel','numpy','scipy','onnxruntime','playwright','cryptography'}<=components.keys():
            raise ValueError('resolved component receipt incomplete')
        installed=json.loads(run([*pip,'list','--format=json']))
        actual={normalize(item['name']):item['version'] for item in installed}
        if {k:v for k,v in actual.items() if k!='pip'}!={k:v['version'] for k,v in components.items()}:
            raise ValueError('environment has extra, missing or substituted distributions')
        run([*pip,'check'])
        wheel_dir=root/'wheel'
        run([*pip,'wheel','--no-deps','--no-build-isolation','--no-index','-w',str(wheel_dir),str(ROOT)])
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
                    resolved=components,reviewed_write_workflow_actions=actions)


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
