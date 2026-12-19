#!/usr/bin/env python3
"""Check declared software/data origins and optionally measure SDK binary imports."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from urllib.parse import urlparse

try:
    import tomllib
except ModuleNotFoundError:  # The package still supports Python 3.10.
    tomllib = None

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = 'Docs/Legal/software-and-data-manifest.json'
SCHEMA = 'aerospatial.software-and-data-manifest/1'
PLATFORMS = {'linux-x86_64', 'windows-x86_64', 'darwin-arm64', 'ios-arm64'}
EXTERNAL = {'euroc-asl', 'scene-detector', 'host-supplied-onnx',
            'host-supplied-models', 'device-field-evidence'}
DISTRIBUTION = {'sdk-bundled', 'platform-supplied', 'separate-install', 'build-only', 'not-distributed'}
NOTICE_ROOT = 'share/licenses/aerospatial'
GCC_NOTICES = ('GCC_RUNTIME_GPL.txt', 'GCC_RUNTIME_EXCEPTION.txt', 'TOOLCHAIN_COPYRIGHT.txt')
ASSET_EXTENSIONS = re.compile(r'\.(np[yz]|onnx|pt|safetensors|mlmodel|tflite|pb|264|h264|hevc|mp4|wav|bag|mcap|parquet|ply|glb|h5|jsonl|zip|tar|tgz|gz)$', re.I)
WORKFLOW_SELECTOR = re.compile(r'(?:^|\s)(?:uses:|container:|runs-on:|pip (?:--[\w-]+\s+)*install |swift Scripts/Dependencies/fetch-runtime\.swift|playwright install |brew install |apt-get install |choco install |pod install |bash Scripts/Dependencies/install-xcodegen\.sh|python Scripts/Distribution/(?:build|qualify)-visual-sdk\.py |export CC=|MACOSX_DEPLOYMENT_TARGET=)|-static-libstdc\+\+')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result


def load_manifest(root):
    return json.loads((root/MANIFEST).read_text(encoding='utf-8'), object_pairs_hook=unique_json)


def tracked(root):
    result = subprocess.run(['git', '-C', str(root), 'ls-files', '-z'], stdout=subprocess.PIPE,
                            check=True, timeout=15).stdout
    return sorted(result.decode('utf-8').rstrip('\0').split('\0'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else stream_digest(stream)


def stream_digest(stream):
    state = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b''):
        state.update(chunk)
    return state.hexdigest()


def committed_asset_digest(root, relative):
    path = root/relative
    require(path.is_file() and not path.is_symlink(), 'invalid repository asset: ' + relative)
    direct = digest(path)
    if os.name != 'nt':
        return direct
    # Git for Windows can materialize a text blob as CRLF. Accept that conversion
    # only if Git's clean filter proves the working tree still equals the index.
    parts = subprocess.run(['git', '-C', str(root), 'ls-files', '--stage', '--', relative],
                           check=True, capture_output=True, text=True, timeout=15).stdout.split()
    if len(parts) != 4 or parts[2] != '0':
        return direct
    actual = subprocess.run(['git', '-C', str(root), 'hash-object', '--path', relative, '--', relative],
                            check=True, capture_output=True, text=True, timeout=15).stdout.strip()
    if actual != parts[1]:
        return direct
    blob = subprocess.run(['git', '-C', str(root), 'cat-file', 'blob', actual],
                          check=True, capture_output=True, timeout=15).stdout
    return hashlib.sha256(blob).hexdigest()


def sources(root, paths):
    result = []
    for relative in paths:
        if not (relative.startswith('.github/workflows/') and relative.endswith(('.yml', '.yaml'))):
            continue
        with (root/relative).open(encoding='utf-8') as lines:
            result.extend([relative, line.strip()] for line in lines
                          if not line.lstrip().startswith('#') and WORKFLOW_SELECTOR.search(line))
    return sorted(result)


def python_inputs(root):
    text = (root/'pyproject.toml').read_text(encoding='utf-8')
    if tomllib:
        config = tomllib.loads(text)
        return {'build-system': config['build-system']['requires'],
                'base': config['project']['dependencies'],
                **config['project']['optional-dependencies']}
    def lists(section, dependency_keys=None):
        # This fallback only reads dependency arrays, never project metadata
        # such as contributor inline tables. Fail closed for unsupported
        # dependency syntax, duplicates and invalid requirement values.
        result = {}
        for item in section.splitlines():
            line = item.strip()
            if not line or line.startswith('#'):
                continue
            match = re.fullmatch(r'([A-Za-z_-]+)\s*=\s*(.*)', line)
            require(match is not None, 'unsupported Python input syntax; use Python 3.11+ for this gate')
            key, value = match.groups()
            if dependency_keys is not None and key not in dependency_keys:
                continue
            require(key not in result, 'duplicate Python input group')
            parsed = json.loads(value)
            require(isinstance(parsed, list) and all(isinstance(rule, str) for rule in parsed),
                    'unsupported Python input syntax; expected one-line requirement lists')
            result[key] = parsed
        return result

    sections = dict(re.findall(r'^\[([^\]]+)\]\s*\n(.*?)(?=^\s*\[|\Z)', text, re.M | re.S))
    return {'build-system': lists(sections['build-system'], {'requires'})['requires'],
            'base': lists(sections['project'], {'dependencies'})['dependencies'],
            **lists(sections['project.optional-dependencies'])}


def evidence_ref(root, value):
    if value.startswith('https://'):
        url = urlparse(value)
        return bool(url.hostname and not url.username and not url.password)
    p = Path(value)
    return not p.is_absolute() and '..' not in p.parts and (root/p).is_file()


def verify(root, inventory):
    require(inventory['schema'] == SCHEMA, 'manifest schema')
    platforms = inventory['platforms']
    components = inventory['components']
    require(set(platforms) == PLATFORMS, 'platform contract coverage mismatch')
    used = set()
    for target, row in platforms.items():
        entries = row['build'] + row['runtime'] + row['optional']
        require(entries and len(set(entries)) == len(entries) and set(entries) <= components.keys(),
                'platform contract contains a duplicate or unknown component: ' + target)
        require(set(row['import_rules']) <= set(row['runtime']), 'import rules must identify a runtime component')
        for patterns in row['import_rules'].values():
            require(patterns and all(re.compile(pattern) for pattern in patterns), 'invalid import rules')
        used.update(entries)
    require(used | set(inventory['build_and_test_tools']) == components.keys(), 'component registry coverage mismatch')
    for identity, row in components.items():
        require(row['version'] and row['distribution'] in DISTRIBUTION
                and evidence_ref(root, row['source']) and evidence_ref(root, row['license_source'])
                and row['license'] and row['license_status'] in {'source-notice', 'vendor-terms', 'not-established'},
                'invalid software component: ' + identity)
        if row['license_status'] == 'not-established':
            require(row['distribution'] != 'sdk-bundled', 'unreviewed software distributed in SDK: ' + identity)
    paths = tracked(root)
    require(inventory['python_inputs'] == python_inputs(root), 'Python input declarations differ')
    for values in inventory['python_inputs'].values():
        for value in values:
            package = re.split(r'[\s<>=!~\[;]', value, 1)[0]
            require(package in components, 'unregistered Python input: ' + package)
    require(inventory['workflow_inputs'] == sources(root, paths), 'workflow input declarations differ')
    pod = re.findall(r"^\s*pod\s+'([^']+)'\s*,\s*'([^']+)'", (root/'Podfile').read_text(), re.M)
    require(pod == [('DJI-SDK-iOS', components['DJI-SDK-iOS']['version'])], 'unregistered vendor SDK input')
    assets = inventory['repository_assets']
    expected = {p for p in paths if p.startswith('Fixtures/') or ASSET_EXTENSIONS.search(p)
                or re.search(r'\.mlmodel[cd]/', p)}
    require(set(assets) == expected, 'repository asset coverage differs: ' + ', '.join(sorted(set(assets)^expected)))
    for path, row in assets.items():
        require(committed_asset_digest(root, path) == row['sha256'], 'asset digest differs: ' + path)
        require(row['redistribution'] == 'repository-only' and row['license'] == 'MIT' and
                evidence_ref(root, row['source']), 'repository asset provenance differs: ' + path)
    external = inventory['external_assets']
    require(set(external) == EXTERNAL, 'external asset coverage differs')
    for identity, row in external.items():
        require(row['license'] == 'not-established' and row['redistribution'] == 'not-distributed'
                and evidence_ref(root, row['source']) and row['version'] and row['authorization'],
                'external asset rights not established: ' + identity)
    models = json.loads((root/'Fixtures/models.json').read_text())
    require(len(models) == 1 and all(models[0][key] == external['scene-detector'][key]
            for key in ('identifier', 'revision', 'sha256', 'relativePath')), 'model catalog provenance drift')


def run(args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=30,
                          env={**os.environ, 'LC_ALL': 'C'}).stdout


def dependencies(library, target):
    if target == 'linux-x86_64':
        output = run(['readelf', '-dW', str(library)])
        values = re.findall(r'\(NEEDED\)[^\n]*\[(.*?)\]', output)
    elif target == 'windows-x86_64':
        pe = runpy.run_path(str(ROOT/'Scripts/Distribution/sdk-pe-contract.py'))
        values = [name.lower() for name in pe['Image'](library).imports()]
    elif target == 'darwin-arm64':
        output = run(['otool', '-L', str(library)])
        # For a dylib, otool's first indented line is its own install name.
        values = re.findall(r'^\s+(.+?)\s+\(compatibility version ', output, re.M)[1:]
    else:
        raise ValueError('only desktop SDK binary evidence is accepted')
    require(values, 'binary has no inspectable imports')
    return sorted(set(values))


def classify(inventory, target, imports):
    rules = inventory['platforms'][target]['import_rules']
    result = {}
    for spelling in imports:
        name = spelling.lower() if target == 'windows-x86_64' else spelling
        require(name not in result, 'duplicate dynamic dependency: ' + spelling)
        matches = [identity for identity, patterns in rules.items()
                   if any(re.fullmatch(pattern, name) for pattern in patterns)]
        require(len(matches) == 1, 'unregistered dynamic dependency: ' + name)
        result[name] = matches[0]
    return result


def install_members(prefix, build, notice_names):
    prefix = prefix.resolve(strict=True)
    receipt = (build/'install_manifest.txt').read_text(encoding='utf-8').splitlines()
    listed = set()
    for name in receipt:
        # CMake records absolute paths using forward slashes on Windows.
        raw = Path(name)
        require(raw.is_absolute() and '..' not in raw.parts, 'CMake install ledger must name an absolute member')
        # Resolve aliases above each member without replacing its final SDK link name.
        path = raw.parent.resolve(strict=True) / raw.name
        require(path.is_relative_to(prefix), 'CMake install ledger escapes SDK prefix')
        relative = path.relative_to(prefix).as_posix()
        require(relative not in listed, 'duplicate CMake SDK install member')
        allowed = (relative == NOTICE_ROOT+'/LICENSE'
                   or re.fullmatch(r'include/[A-Za-z0-9_/.-]+\.(?:h|hpp)', relative)
                   or re.fullmatch(r'lib/cmake/AeroSpatial/AeroSpatial[A-Za-z0-9_-]+\.cmake', relative)
                   or re.fullmatch(r'lib/(?:lib)?aerospatial_(?:sdk|native)[A-Za-z0-9.]*\.(?:so(?:\.[0-9.]+)?|dylib|a|lib)', relative)
                   or relative == 'bin/aerospatial_sdk.dll')
        require(allowed, 'unapproved CMake SDK install member: ' + relative)
        listed.add(relative)
    expected = listed | {f'{NOTICE_ROOT}/{name}' for name in notice_names}
    actual = {}
    for path in prefix.rglob('*'):
        relative = path.relative_to(prefix).as_posix()
        if path.is_symlink():
            require(path.resolve(strict=True).parent == path.parent and path.resolve(strict=True).is_file(),
                    'unapproved SDK payload link: ' + relative)
        if path.is_file():
            actual[relative] = digest(path)
        else:
            require(path.is_dir(), 'unapproved SDK payload member: ' + relative)
    require(actual.keys() == expected, 'unexpected or absent SDK install payload: ' +
            ', '.join(sorted(actual.keys() ^ expected)))
    return actual


def inspect(root, inventory, target, prefix, build, license_source=None):
    paths = {
        'linux-x86_64': 'lib/libaerospatial_sdk.so',
        'windows-x86_64': 'bin/aerospatial_sdk.dll',
        'darwin-arm64': 'lib/libaerospatial_sdk.dylib',
    }
    require(target in paths, 'invalid desktop SDK target')
    library = prefix/paths[target]
    require(library.is_file(), 'SDK library missing: ' + str(library))
    compilers = {'linux-x86_64': 'GNU', 'windows-x86_64': 'MSVC', 'darwin-arm64': 'AppleClang'}
    files = list(build.glob('CMakeFiles/*/CMakeCXXCompiler.cmake'))
    require(len(files) == 1, 'one recorded CMake toolchain configuration is required')
    text = files[0].read_text(encoding='utf-8')
    compiler = re.search(r'^set\(CMAKE_CXX_COMPILER_ID "([^"]+)"\)$', text, re.M)
    version = re.search(r'^set\(CMAKE_CXX_COMPILER_VERSION "([^"]+)"\)$', text, re.M)
    require(compiler and version and compiler[1] == compilers[target], 'unexpected SDK build toolchain')
    cache = (build/'CMakeCache.txt').read_text(encoding='utf-8')
    cmake_parts = [re.search(r'^CMAKE_CACHE_'+field+r'_VERSION:INTERNAL=(\d+)\s*$', cache, re.M)
                   for field in ('MAJOR', 'MINOR', 'PATCH')]
    require(all(cmake_parts), 'CMake version unavailable in install build')
    if target == 'linux-x86_64':
        require(version[1].split('.')[0] == '11', 'published Linux SDK requires GNU GCC 11')
        require(re.search(r'^CMAKE_SHARED_LINKER_FLAGS(?::[^=]+)?=.*(?:^|\s)-static-libstdc\+\+(?:\s|$)', cache, re.M)
                or re.search(r'^CMAKE_SHARED_LINKER_FLAGS(?::[^=]+)?=-static-libstdc\+\+(?:\s|$)', cache, re.M),
                'Linux SDK build has no static libstdc++ link declaration')
    if target == 'darwin-arm64':
        require(re.search(r'^CMAKE_OSX_DEPLOYMENT_TARGET:[^=]+=27\.0\s*$', cache, re.M),
                'macOS toolchain deployment target differs')
    notice = prefix/NOTICE_ROOT
    source_notice = subprocess.run(['git', '-C', str(license_source or root), 'cat-file', 'blob', 'HEAD:LICENSE'],
                                   check=True, capture_output=True, timeout=15).stdout
    require(digest(notice/'LICENSE') == hashlib.sha256(source_notice).hexdigest(), 'missing or altered project MIT notice')
    actual = {p.name for p in notice.iterdir()}
    expected = {'LICENSE'} | (set(GCC_NOTICES) if target == 'linux-x86_64' else set())
    require(actual == expected and all((notice/name).is_file() and (notice/name).stat().st_size > 0
                                   for name in actual), 'SDK notice coverage differs')
    if target == 'linux-x86_64':
        require(all(digest(notice/name) == digest(root/'Docs/Legal'/name) for name in GCC_NOTICES[:2]),
                'GCC notice content differs')
    return {'target': target, 'sdk_sha256': digest(library), 'toolchain': compiler[1], 'toolchain_version': version[1],
            'cmake_version': '.'.join(piece[1] for piece in cmake_parts),
            'imported_dependencies': classify(inventory, target, dependencies(library, target)),
            'notices': {name: digest(notice/name) for name in sorted(actual)},
            'install_members': install_members(prefix, build, expected)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inspect-install', nargs=3, metavar=('TARGET', 'PREFIX', 'CMAKE_BUILD'), action='append', default=[])
    parser.add_argument('--license-source', type=Path,
                        help='repository checkout holding the exact older generation source LICENSE')
    args = parser.parse_args(argv)
    try:
        inventory = load_manifest(ROOT)
        verify(ROOT, inventory)
        reports = [inspect(ROOT, inventory, target, Path(prefix), Path(build), args.license_source)
                   for target, prefix, build in args.inspect_install]
        print(json.dumps({'platform_count': len(inventory['platforms']), 'software_count': len(inventory['components']),
                          'asset_count': len(inventory['repository_assets']), 'external_asset_count': len(inventory['external_assets']),
                          'binary_evidence': reports}, sort_keys=True))
        return 0
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print('software/data provenance failed: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
