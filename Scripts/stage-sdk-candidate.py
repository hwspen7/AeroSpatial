#!/usr/bin/env python3
"""Stage an archive of an already-built trusted SDK for CI, not a GitHub release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import tarfile


def stage(prefix, destination, revision):
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('exact 40-character revision required')
    prefix = prefix.resolve(strict=True)
    destination = destination.resolve()
    if not prefix.is_dir() or destination.is_relative_to(prefix):
        raise ValueError('candidate output must not overlap the installed SDK')
    entries = sorted(prefix.rglob('*'))
    if not 1 <= len(entries) <= 2048:
        raise ValueError('installed SDK entry count outside limits')
    total = 0
    for path in entries:
        entry = path.lstat()
        if stat.S_ISLNK(entry.st_mode):
            target = Path(os.readlink(path))
            resolved = (path.parent / target).resolve()
            if target.is_absolute() or not resolved.is_relative_to(prefix):
                raise ValueError('SDK archive alias points outside the install tree')
            if not resolved.is_file():
                raise ValueError('SDK archive alias does not resolve to an installed file')
        elif stat.S_ISREG(entry.st_mode):
            total += entry.st_size
        elif not stat.S_ISDIR(entry.st_mode):
            raise ValueError('SDK archive contains a non-regular entry')
    if not 0 < total <= 256 * 1024**2:
        raise ValueError('installed SDK size outside limits')

    destination.mkdir(exist_ok=False)
    archive = destination/'sdk.tar.gz'
    with tarfile.open(archive, mode='x:gz', dereference=False) as packed:
        for path in entries:
            packed.add(path, arcname=path.relative_to(prefix).as_posix(), recursive=False)
    digest = hashlib.sha256()
    with archive.open('rb') as source:
        for block in iter(lambda: source.read(1024**2), b''):
            digest.update(block)
    record = dict(schema='aerospatial.sdk-build-candidate/1', revision=revision,
                  platform=platform.system(), architecture=platform.machine(),
                  archive='sdk.tar.gz', archive_sha256=digest.hexdigest(),
                  production_release=False)
    with (destination/'candidate.json').open('x', encoding='utf-8') as file:
        json.dump(record,file,sort_keys=True)
        file.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('install_tree', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('revision')
    args = parser.parse_args()
    try:
        stage(args.install_tree,args.output,args.revision)
    except (ValueError,OSError,RuntimeError,tarfile.TarError) as error:
        parser.exit(1,f'SDK candidate staging: {error}\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
