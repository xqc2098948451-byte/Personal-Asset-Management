"""One OS-held PDF parser admission for forward-policy collection workers."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import stat
import time

from .collection_context import check, current, remaining_seconds


def _regular(path, metadata):
    if (not stat.S_ISREG(metadata.st_mode) or path.is_symlink()
            or getattr(metadata, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)):
        raise ValueError('COLLECTION_PDF_LOCK_PATH')


def _lock_path(database):
    # Only the configured, existing database supplies this fixed sibling path.
    path = Path(database).absolute()
    try:
        _regular(path, path.lstat())
        if path.resolve(strict=True) != path:
            raise ValueError('COLLECTION_PDF_LOCK_PATH')
    except OSError as exc:
        raise ValueError('COLLECTION_PDF_LOCK_PATH') from exc
    return path.with_name(path.name + '.collection-pdf.lock')


def _connection_lock_path(connection):
    if connection.vendor == 'postgresql':
        from .postgresql_runtime import collection_data_root

        return collection_data_root() / '.collection-pdf.lock'
    return _lock_path(connection.settings_dict['NAME'])


@contextmanager
def _process_lock(path):
    """ProcessLock's nonblocking byte/flock pattern, with safe file opening."""
    try:
        if path.exists() or path.is_symlink():
            _regular(path, path.lstat())
        fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0)
                     | getattr(os, 'O_NONBLOCK', 0), 0o600)
    except OSError as exc:
        raise ValueError('COLLECTION_PDF_LOCK_PATH') from exc
    held = False
    with os.fdopen(fd, 'r+b') as file:
        metadata = os.fstat(file.fileno())
        _regular(path, metadata)
        actual = path.lstat()
        _regular(path, actual)
        if (metadata.st_dev, metadata.st_ino) != (actual.st_dev, actual.st_ino):
            raise ValueError('COLLECTION_PDF_LOCK_PATH')
        if metadata.st_size == 0:
            file.write(b'\0'); file.flush()
        file.seek(0)
        try:
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
            yield file if held else None
        finally:
            if held:
                if os.name == 'nt':
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(file.fileno(), fcntl.LOCK_UN)


@contextmanager
def pdf_admission(timeout):
    from .calendar_collection_policy import active_at
    from pam.market.gold_scope import active_at as gold_active_at
    worker = current()
    if worker is None or not (active_at(worker[1]) or worker[0].startswith('gold-') and gold_active_at(worker[1])):
        yield dict(timeout=timeout)
        return
    from django.db import connection
    check()
    if connection.in_atomic_block:
        raise ValueError('COLLECTION_PDF_TRANSACTION')
    path = _connection_lock_path(connection)
    while True:
        check()
        with _process_lock(path) as acquired:
            if acquired:
                # Leave a small cleanup margin; never start without live time.
                limits = dict(timeout=min(timeout, remaining_seconds(reserve=.05)))
                if os.name == 'posix':
                    # The parser retains the same flock if only its worker is
                    # killed. Normal run()/timeout waits for parser exit first.
                    limits['pass_fds'] = (acquired.fileno(),)
                yield limits
                check()
                return
        time.sleep(min(.1, remaining_seconds()))
