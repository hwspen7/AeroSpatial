"""Read-only physical evidence qualification."""

import hashlib


def stream_sha256(handle):
    """Hash a stream with a bounded buffer on every supported Python version."""
    digest=hashlib.sha256()
    for block in iter(lambda: handle.read(1024*1024),b''):
        digest.update(block)
    return digest.hexdigest()
