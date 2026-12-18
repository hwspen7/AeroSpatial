"""Private key-file and AES-256-GCM envelope support for new camera databases."""
import hmac
import os
from pathlib import Path
import stat


class CheckpointLocked(ValueError):
    """An encrypted checkpoint requires its original key."""


def read_key_file(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('checkpoint key must be a private regular file')
    flags = os.O_RDONLY | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_NONBLOCK',0) | getattr(os,'O_BINARY',0)
    fd = os.open(path,flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or (os.name=='posix' and info.st_mode & 0o077):
            raise ValueError('checkpoint key must be a private regular file (mode 0600 on POSIX)')
        key = os.read(fd,33)
    finally:
        os.close(fd)
    if len(key)!=32:
        raise ValueError('checkpoint key file must contain exactly 32 random bytes')
    return key


def cipher_types():
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    except ImportError as exc:
        raise ValueError('encrypted checkpoints require the privacy extra') from exc
    return AESGCM, HKDF, hashes.SHA256, InvalidTag


class Cipher:
    """Per-database domain-separated key and verifier; AAD binds the commit generation."""
    OVERHEAD = 12 + 16 + 4  # nonce, tag, acknowledgement length prefix

    def __init__(self, key, salt, types, *, verifier=None):
        if type(salt) is not bytes or len(salt)!=32:
            raise ValueError('invalid encrypted checkpoint metadata')
        aes, hkdf, sha256, self.invalid_tag = types
        material=hkdf(algorithm=sha256(), length=64, salt=salt,
                      info=b'AeroSpatial camera checkpoint v2').derive(key)
        self.verifier=material[32:]
        if verifier is not None and (type(verifier) is not bytes or
                                     not hmac.compare_digest(self.verifier,verifier)):
            raise CheckpointLocked('encrypted checkpoint key is incorrect')
        self._context=b'ASVC2\x00'+salt
        self._cipher=aes(material[:32])

    def _aad(self, generation):
        return self._context+generation.to_bytes(8,'big')

    def seal(self, generation, payload, acknowledgement):
        ack=acknowledgement.encode('utf-8')
        plain=len(ack).to_bytes(4,'big')+ack+payload
        nonce=os.urandom(12)
        return nonce+self._cipher.encrypt(nonce,plain,self._aad(generation))

    def unseal(self, generation, sealed, max_ack, max_state):
        try:
            data=self._cipher.decrypt(sealed[:12],sealed[12:],self._aad(generation))
        except self.invalid_tag as exc:
            raise ValueError('encrypted checkpoint authentication failed') from exc
        n=int.from_bytes(data[:4],'big')
        split=4+n
        if not 0<n<=max_ack or not 0<len(data)-split<=max_state:
            raise ValueError('invalid encrypted checkpoint envelope')
        return data[split:],data[4:split].decode('utf-8')
