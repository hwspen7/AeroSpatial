"""Prepare an official verified podspec and require the verified payload digest."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def verified_spec(raw, lock):
    if hashlib.sha256(raw).hexdigest()!=lock['podspec_sha256']:
        raise ValueError('official podspec digest changed')
    spec=json.loads(raw)
    if (spec.get('name')!='DJI-SDK-iOS' or spec.get('version')!=lock['version']
            or spec.get('source')!={'http':lock['archive']} or 'dependencies' in spec):
        raise ValueError('official podspec identity or dependency graph changed')
    spec['source']['sha256']=lock['sha256']
    return spec


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    lock=json.loads(Path(__file__).with_name('toolchains.json').read_text(encoding='utf-8'))['dji_ios']
    raw=subprocess.run(
        ['curl','--proto','=https','--tlsv1.2','--fail','--silent','--show-error',
         '--location','--max-filesize','65536',lock['podspec']],
        check=True,capture_output=True,timeout=30).stdout
    if len(raw)>65536:
        parser.error('podspec exceeded input limit')
    spec=verified_spec(raw,lock)
    with args.output.open('x',encoding='utf-8') as file:
        json.dump(spec,file,indent=2)
    print(json.dumps(dict(version=lock['version'],podspec_sha256=lock['podspec_sha256'],
                          download_sha256=lock['sha256']),sort_keys=True))


if __name__=='__main__':
    main()
