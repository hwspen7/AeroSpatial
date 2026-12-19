"""Extract only the exact regular Windows SDK DLL into a private new file."""
import shutil
import sys
import tarfile
from pathlib import Path


def extract(archive, output):
    if not 0 < archive.stat().st_size <= 64 * 1024 * 1024:
        raise ValueError('invalid archive size')
    with tarfile.open(archive, 'r:gz') as pkg:
        chosen = None
        total = 0
        for count, member in enumerate(pkg, start=1):
            total += member.size
            if count > 1024 or not 0 <= total <= 256 * 1024 * 1024:
                raise ValueError('unexpected archive expansion')
            if member.name != 'bin/aerospatial_sdk.dll':
                continue
            if chosen is not None or not member.isfile() or not 0 < member.size <= 64 * 1024 * 1024:
                raise ValueError('invalid or duplicate SDK library')
            chosen = member
        if chosen is None:
            raise ValueError('SDK library missing')
        with pkg.extractfile(chosen) as source, output.open('xb') as target:
            shutil.copyfileobj(source, target, 1024 * 1024)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: extract-loader-input.py ARCHIVE OUTPUT')
    extract(*map(Path, sys.argv[1:]))
