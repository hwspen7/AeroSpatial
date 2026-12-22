"""Verify independently witnessed evidence against a locally pinned public key.

The signature authenticates the exact verdict inputs and the witness's review.
It cannot independently establish that a trusted witness recorded real devices.
"""

from __future__ import annotations

import argparse
import base64
import binascii
from getpass import getpass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import (
    Encoding, PublicFormat, load_pem_private_key, load_pem_public_key,
)
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey,
)

_DOMAIN = b'AeroSpatial independent physical evidence review\0'
_REVIEW = 'aerospatial.physical-review/1'
_TRUST = 'aerospatial.physical-trust/1'
_ID = re.compile(r'[a-z][a-z0-9_-]{0,63}\Z')
_PROFILES = frozenset(('video-reconnect', 'field-track', 'accelerator', 'airpods',
                       'passive-camera', 'iphone-endurance', 'power-loss-restart'))
_SOURCES = frozenset(('device-export', 'instrument-export'))


def _read(path, limit):
    path=Path(path)
    if path.is_symlink():
        raise ValueError('linked witness or configuration file')
    flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
    with os.fdopen(os.open(path,flags),'rb') as src:
        info=os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:
            raise ValueError('empty or oversized witness or configuration file')
        result=src.read(limit+1)
    if len(result)!=info.st_size:
        raise ValueError('witness or configuration file changed while it was read')
    return result


def _pairs(values):
    result={}
    for key,value in values:
        if key in result:
            raise ValueError('duplicate review JSON field')
        result[key]=value
    return result


def _constant(value):
    raise ValueError('invalid numeric constant in review JSON')


def _load(path):
    return json.loads(_read(path,65536),object_pairs_hook=_pairs,parse_constant=_constant)


def _hex(value,n):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{%d}' % n,value) is not None


def _name(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _expect(*, profile, commit, capture_id, source, digests):
    if (type(profile) is not str or profile not in _PROFILES
            or not _hex(commit,40) or not _hex(capture_id,32)
            or type(source) is not str or source not in _SOURCES
            or type(digests) is not dict or not 1<=len(digests)<=16
            or any(not _name(name) or not _hex(digest,64) for name,digest in digests.items())):
        raise ValueError('review requires a concrete physical source, candidate, capture and exact input hashes')
    return dict(schema=_REVIEW,profile=profile,commit=commit,capture_id=capture_id,
                source=source,digests=dict(digests))


def _encode(message):
    return _DOMAIN+json.dumps(message,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def _b64(value,n):
    if type(value) is not str or len(value)!=4*((n+2)//3):
        raise ValueError('invalid review key or signature length')
    try:
        data=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError('invalid review key or signature encoding') from exc
    if len(data)!=n or base64.b64encode(data).decode('ascii')!=value:
        raise ValueError('noncanonical review key or signature')
    return data


def make_review(private_key,*,witness,profile,commit,capture_id,source,digests):
    if not isinstance(private_key,Ed25519PrivateKey) or not _name(witness):
        raise ValueError('independent witness requires an Ed25519 key and a descriptive identity')
    value=_expect(profile=profile,commit=commit,capture_id=capture_id,source=source,digests=digests)
    value['witness']=witness
    return {'statement':value,'signature':base64.b64encode(private_key.sign(_encode(value))).decode('ascii')}


def trust_entry(witness,public_key):
    if not _name(witness) or not isinstance(public_key,Ed25519PublicKey):
        raise ValueError('expected a descriptive witness name and Ed25519 public key')
    raw=public_key.public_bytes(Encoding.Raw,PublicFormat.Raw)
    return dict(schema=_TRUST,witnesses={witness:base64.b64encode(raw).decode('ascii')})


def verify_review(attestation,trust_store,*,profile,commit,capture_id,source,digests):
    expected=_expect(profile=profile,commit=commit,capture_id=capture_id,source=source,digests=digests)
    doc,trust=_load(attestation),_load(trust_store)
    if (type(doc) is not dict or set(doc)!={'statement','signature'}
            or type(doc['statement']) is not dict):
        raise ValueError('invalid independent review envelope')
    if (type(trust) is not dict or set(trust)!={'schema','witnesses'} or trust['schema']!=_TRUST
            or type(trust['witnesses']) is not dict or not 1<=len(trust['witnesses'])<=128):
        raise ValueError('no usable owner-pinned witness registry')
    witness=doc['statement'].get('witness')
    if not _name(witness) or witness not in trust['witnesses']:
        raise ValueError('review witness is not pinned by the owner')
    if doc['statement']!=dict(expected,witness=witness):
        raise ValueError('signed review does not match this capture, source and exact input hashes')
    given=_b64(doc['signature'],64)
    public_key=Ed25519PublicKey.from_public_bytes(_b64(trust['witnesses'][witness],32))
    try:
        public_key.verify(given,_encode(doc['statement']))
    except InvalidSignature as exc:
        raise ValueError('invalid signature for owner-pinned independent witness') from exc
    return witness


def _from_config(path):
    data=_load(path)
    if (type(data) is not dict or data.get('schema')!='aerospatial.device-kit-input/1'
            or type(data.get('inputs')) is not dict):
        raise ValueError('expected a device-kit input configuration')
    rows=data['inputs']
    root=Path(path).resolve(strict=True).parent
    digests={}
    for name,item in rows.items():
        if (type(item) is not dict or set(item)!={'path','sha256'}
                or type(item['path']) is not str or not _hex(item['sha256'],64)):
            raise ValueError('input maps must contain a path and full SHA-256')
        relative=Path(item['path'])
        if relative.is_absolute() or not relative.parts or '..' in relative.parts:
            raise ValueError('witness inputs must be relative files inside the capture directory')
        target=root/relative
        if target.is_symlink() or not target.resolve(strict=True).is_relative_to(root):
            raise ValueError('linked or external witness input')
        flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
        with os.fdopen(os.open(target,flags),'rb') as stream:
            info=os.fstat(stream.fileno())
            limit=(8<<30 if data.get('profile')=='accelerator' else 256<<20) if name=='trace' else 64<<20
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:
                raise ValueError('empty or excessive witness input')
            digest=sha256()
            remaining=info.st_size
            while remaining:
                block=stream.read(min(remaining,2**20))
                if not block:
                    raise ValueError('witness input truncated during review')
                digest.update(block)
                remaining-=len(block)
            if stream.read(1) or os.fstat(stream.fileno()).st_mtime_ns!=info.st_mtime_ns:
                raise ValueError('witness input changed during review')
        if digest.hexdigest()!=item['sha256']:
            raise ValueError('review input does not match its pinned SHA-256')
        digests[name]=item['sha256']
    return dict(profile=data.get('profile'),commit=data.get('commit'),capture_id=data.get('capture_id'),
                source=data.get('source'),digests=digests)


def _private_key(path):
    payload=_read(path,16384)
    try:
        return load_pem_private_key(payload,password=None)
    except TypeError as exc:
        if not sys.stdin.isatty():
            raise ValueError('encrypted witness key requires a private interactive terminal') from exc
        return load_pem_private_key(payload,password=getpass('Witness key passphrase: ').encode())


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest='command',required=True)
    signer=modes.add_parser('sign',help='witness signs the exact reviewed configuration')
    signer.add_argument('--config',required=True,type=Path)
    signer.add_argument('--witness',required=True)
    signer.add_argument('--private-key',required=True,type=Path)
    signer.add_argument('--output',required=True,type=Path)
    registry=modes.add_parser('trust-entry',help='print a trust entry from an owner-verified public key')
    registry.add_argument('--witness',required=True)
    registry.add_argument('--public-key',required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        if args.command=='trust-entry':
            print(json.dumps(trust_entry(args.witness,load_pem_public_key(_read(args.public_key,16384))),indent=2))
        else:
            spec=_from_config(args.config)
            doc=make_review(_private_key(args.private_key),witness=args.witness,**spec)
            flags=os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,'O_NOFOLLOW',0)
            with os.fdopen(os.open(args.output,flags,0o600),'w',encoding='utf-8') as out:
                json.dump(doc,out,sort_keys=True,indent=2)
                out.write('\n')
    except (OSError,ValueError,TypeError) as exc:
        print(f'Review refused: {exc}',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
