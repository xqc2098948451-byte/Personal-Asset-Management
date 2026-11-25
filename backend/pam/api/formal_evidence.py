"""Bounded reads from the formal operator's private report directory."""

import os
from pathlib import Path
import stat

from pam.config.trial_profile import strict_json


READ_LIMIT = 16 * 1024


def _protected_file(fd, *, owner=None):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > READ_LIMIT:
        raise ValueError('A bounded regular formal receipt is required.')
    if owner is not None and (info.st_uid != owner or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError('The formal receipt must be private and owned by the report directory owner.')
    with os.fdopen(fd, 'rb', closefd=False) as stream:
        return stream.read(READ_LIMIT + 1)


def read_formal_evidence(root, name):
    if Path(name).name != name:
        raise ValueError('Expected a formal evidence filename.')
    if (not root.is_absolute() or '..' in root.parts
            or any(part.is_symlink() or part.is_junction() for part in (root, *root.parents))):
        raise ValueError('A dedicated absolute formal report directory is required.')
    if os.name == 'posix':
        # Open the final component relative to the verified directory even if renamed during the read.
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(directory)
            if info.st_uid not in (os.geteuid(), 0) or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError('The formal report directory must be private.')
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                raw = _protected_file(fd, owner=info.st_uid)
            finally:
                os.close(fd)
        finally:
            os.close(directory)
    else:
        path = root / name
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError('A regular formal receipt is required.')
        with path.open('rb') as stream:
            raw = _protected_file(stream.fileno())
    if len(raw) > READ_LIMIT:
        raise ValueError('Backup journal byte limit exceeded.')
    return strict_json(raw)
