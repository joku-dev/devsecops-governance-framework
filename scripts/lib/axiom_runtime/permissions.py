"""Private native configuration reads, including Linux service credential ACLs.

POSIX ACL group mode bits describe the ACL mask, not actual group access.
Only root and the current reader may have effective access; no group or other
principal is admitted. Missing, unsupported or malformed ACLs fail closed.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import struct

PRIVATE_CONFIGURATION_REQUIRED = 'runtime_configuration_requires_private_regular_file'


def _private_access_acl(raw: bytes, *, mode: int, owner: int, reader: int) -> bool:
    if (type(raw) is not bytes or not 4 <= len(raw) <= 516 or (len(raw)-4) % 8
            or struct.unpack_from('<I', raw)[0] != 2 or owner not in {0, reader}):
        return False
    entries = {}
    for tag, permissions, identifier in struct.iter_unpack('<HHI', raw[4:]):
        if (tag not in {1, 2, 4, 8, 16, 32} or permissions & ~7 or (tag, identifier) in entries
                or (tag in {1, 4, 16, 32}) != (identifier == 0xffffffff)):
            return False
        entries[tag, identifier] = permissions
    if not all((tag, 0xffffffff) in entries for tag in (1, 4, 16, 32)):
        return False
    mask = entries[16, 0xffffffff]
    if (mode & 0o777) != ((entries[1, 0xffffffff] << 6) | (mask << 3) | entries[32, 0xffffffff]):
        return False
    if entries[32, 0xffffffff] or entries[4, 0xffffffff] & mask:
        return False
    for (tag, identifier), permissions in entries.items():
        if tag == 8 and permissions & mask:
            return False
        if tag == 2 and identifier not in {0, reader} and permissions & mask:
            return False
    return True


def read_private_configuration(path: Path, *, maximum_bytes: int | None = None) -> bytes:
    # Keep symlinks/non-regular paths rejected before opening, and bind the
    # permission check and bytes to one no-follow/nonblocking descriptor.
    if maximum_bytes is not None and (type(maximum_bytes) is not int or maximum_bytes < 1):
        raise ValueError(PRIVATE_CONFIGURATION_REQUIRED)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(PRIVATE_CONFIGURATION_REQUIRED)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid not in {0, os.geteuid()}:
            raise ValueError(PRIVATE_CONFIGURATION_REQUIRED)
        private = not info.st_mode & 0o077
        if not private:
            try:
                private = _private_access_acl(os.getxattr(stream.fileno(), 'system.posix_acl_access'),
                    mode=stat.S_IMODE(info.st_mode), owner=info.st_uid, reader=os.geteuid())
            except (OSError, AttributeError):
                private = False
        if not stat.S_ISREG(info.st_mode) or not private:
            raise ValueError(PRIVATE_CONFIGURATION_REQUIRED)
        raw = stream.read() if maximum_bytes is None else stream.read(maximum_bytes + 1)
        if maximum_bytes is not None and len(raw) > maximum_bytes:
            raise ValueError('package_update_request_file_too_large')
        return raw
