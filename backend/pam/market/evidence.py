"""Atomic content-addressed files under a private operator-controlled root."""
import hashlib
import os
from pathlib import Path
import re
import stat
from contextlib import contextmanager
from uuid import uuid4
from django.db import connection

from pam.core.transactions import run_short_write
from pam.core.values import require_utc

from .models import RawBody, RawMarketEvidence


class BodyStore:
    def __init__(self, root):
        self.root = Path(root).absolute()
        self._check_components(self.root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    @staticmethod
    def _rename_noreplace(directory, temporary, identity):
        """Linux atomic rename without ever replacing an unknown shared target."""
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        rename = libc.renameat2
        rename.argtypes = (ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
        rename.restype = ctypes.c_int
        if rename(directory,os.fsencode(temporary),directory,os.fsencode(identity),1) != 0:
            number = ctypes.get_errno()
            raise OSError(number,os.strerror(number))

    def require_private_root(self):
        self._check_components(self.root)
        info = self.root.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('A pre-provisioned private operator-owned body root is required.')

    @contextmanager
    def _root_descriptor(self):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        descriptor = os.open(self.root.anchor,flags)
        try:
            for part in self.root.parts[1:]:
                child = os.open(part,flags,dir_fd=descriptor)
                os.close(descriptor)
                descriptor = child
            yield descriptor
            # An open descriptor survives rename. Even an empty-root audit must
            # prove it inspected the root still configured at this path.
            self._check_components(self.root)
            opened,current=os.fstat(descriptor),os.stat(self.root,follow_symlinks=False)
            if not stat.S_ISDIR(current.st_mode) or (opened.st_dev,opened.st_ino)!=(current.st_dev,current.st_ino):
                raise ValueError('Body root identity changed.')
        finally:
            os.close(descriptor)

    def _directory_identity(self,root,directory,identity):
        self._check_components(self.root)
        expected, actual = os.fstat(root),os.stat(self.root,follow_symlinks=False)
        if (expected.st_dev,expected.st_ino) != (actual.st_dev,actual.st_ino):
            raise ValueError('Body root identity changed.')
        expected, actual = os.fstat(directory),os.stat(identity[:2],dir_fd=root,follow_symlinks=False)
        if not stat.S_ISDIR(actual.st_mode) or (expected.st_dev,expected.st_ino) != (actual.st_dev,actual.st_ino):
            raise ValueError('Body directory identity changed.')

    @contextmanager
    def _body_directory(self,identity,*,create=False):
        self.path(identity)
        with self._root_descriptor() as root:
            if create:
                try:
                    os.mkdir(identity[:2],0o700,dir_fd=root)
                    os.fsync(root)
                except FileExistsError:
                    pass
            directory = os.open(identity[:2],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=root)
            try:
                self._directory_identity(root,directory,identity)
                yield root,directory
                self._directory_identity(root,directory,identity)
            finally:
                os.close(directory)

    def inspect(self,identity,*,expected_size=None,durable=False):
        """No-follow bounded read; None denotes only a genuinely missing target."""
        try:
            with self._body_directory(identity) as (root,directory):
                descriptor = os.open(identity,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=directory)
                try:
                    before = os.fstat(descriptor)
                    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > 16*1024*1024
                            or (expected_size is not None and before.st_size != expected_size)):
                        raise ValueError('Evidence body identity/size is invalid.')
                    chunks = []
                    remaining = before.st_size
                    while remaining:
                        chunk = os.read(descriptor,min(65536,remaining))
                        if not chunk:
                            raise ValueError('Evidence body was truncated.')
                        chunks.append(chunk); remaining -= len(chunk)
                    body = b''.join(chunks)
                    after = os.fstat(descriptor)
                    target = os.stat(identity,dir_fd=directory,follow_symlinks=False)
                    if ((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns) !=
                        (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)
                        or (after.st_dev,after.st_ino) != (target.st_dev,target.st_ino)
                        or after.st_nlink != 1 or hashlib.sha256(body).hexdigest() != identity):
                        raise ValueError('Evidence body integrity failure.')
                    self._directory_identity(root,directory,identity)
                    if durable:
                        os.fsync(descriptor);os.fsync(directory);os.fsync(root)
                    return body
                finally:
                    os.close(descriptor)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise ValueError('Evidence path integrity is unknown.') from exc

    def _write_linux(self,identity,body):
        with self._body_directory(identity,create=True) as (root,directory):
            existing = self.inspect(identity,expected_size=len(body))
            if existing is not None:
                self.inspect(identity,expected_size=len(body),durable=True)
                return identity
            temporary = identity+'.'+uuid4().hex+'.tmp'
            descriptor = os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=directory)
            try:
                try:
                    offset = 0
                    while offset < len(body):
                        count = os.write(descriptor,body[offset:])
                        if count <= 0:raise OSError('Incomplete body write.')
                        offset += count
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                self._directory_identity(root,directory,identity)
                try:
                    self._rename_noreplace(directory,temporary,identity)
                except FileExistsError:
                    # Another exact writer may have won; never overwrite its target.
                    if self.inspect(identity,expected_size=len(body)) != body:
                        raise ValueError('Concurrent evidence identity mismatch.')
                os.fsync(directory);os.fsync(root)
                if self.inspect(identity,expected_size=len(body)) != body:
                    raise ValueError('Evidence publication readback failed.')
            finally:
                try:os.unlink(temporary,dir_fd=directory)
                except FileNotFoundError:pass
            return identity

    @staticmethod
    def _check_components(path):
        for component in (*reversed(path.parents), path):
            try:
                info = component.lstat()
            except FileNotFoundError:
                continue
            if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
                raise ValueError("Evidence path contains a link/reparse/shared filesystem identity.")

    def path(self, identity):
        if not isinstance(identity, str) or re.fullmatch(r"[a-f0-9]{64}", identity) is None:
            raise ValueError("Only content hashes resolve evidence paths.")
        path = self.root / identity[:2] / identity
        self._check_components(path)
        if not path.resolve().is_relative_to(self.root.resolve()):
            raise ValueError("Evidence path escaped the controlled root.")
        return path

    def read(self, identity):
        state = RawBody.objects.filter(pk=identity).values_list("availability", flat=True).first()
        if state is not None and state != "PRESENT":
            raise ValueError("Evidence content is unavailable during/after pruning.")
        return self._read_bytes(identity)

    def _read_bytes(self, identity):
        if os.name == 'posix':
            body = self.inspect(identity)
            if body is None:raise ValueError('PRESENT evidence is unexpectedly missing.')
            return body
        path = self.path(identity)
        try:
            body = path.read_bytes()
        except FileNotFoundError:
            raise ValueError("PRESENT evidence is unexpectedly missing.") from None
        if hashlib.sha256(body).hexdigest() != identity:
            raise ValueError("Evidence body integrity failure.")
        return body

    def write(self, body):
        if not isinstance(body, bytes):
            raise ValueError("Exact response bytes are required.")
        identity = hashlib.sha256(body).hexdigest()
        if os.name == 'posix':
            return self._write_linux(identity,body)
        path = self.path(identity)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            self._read_bytes(identity)
            return identity
        temp = path.parent / (identity + "." + uuid4().hex + ".tmp")
        # Preserve the recovery filename when the UUID suffix exceeds MAX_PATH.
        if os.name == "nt" and len(str(temp.absolute())) >= 260:
            absolute = str(temp.parent.resolve() / temp.name)
            if not absolute.startswith("\\\\?\\"):
                temp = Path("\\\\?\\UNC\\" + absolute[2:] if absolute.startswith("\\\\") else "\\\\?\\" + absolute)
        try:
            with temp.open("xb") as file:
                file.write(body)
                file.flush()
                os.fsync(file.fileno())
            self.path(identity)
            os.replace(temp, path)
            self._read_bytes(identity)
        finally:
            if temp.exists():
                temp.unlink()
        return identity

    def _remove(self, identity):
        from .guards import allowed
        if not allowed("file", identity):
            raise PermissionError("Only the qualified retention service may remove a raw body.")
        self.path(identity).unlink()


def archive(source, store, body, *, fetched_at, mime_type, request_path, parser_version, as_of_date=None,
            write_guard=None, _commit=None):
    from .body_intents import storage_lock
    if connection.in_atomic_block:
        raise ValueError('Evidence staging requires execution outside a transaction.')
    with storage_lock():
        return _archive_locked(source, store, body, fetched_at=fetched_at, mime_type=mime_type,
            request_path=request_path, parser_version=parser_version, as_of_date=as_of_date,
            write_guard=write_guard, _commit=_commit)


def _archive_locked(source, store, body, *, fetched_at, mime_type, request_path, parser_version, as_of_date,
                    write_guard, _commit):
    from .guards import _permit
    require_utc(fetched_at)
    spec = source.spec
    if (not isinstance(body, bytes) or len(body) > spec["max_bytes"] or mime_type not in spec["mime_types"]
            or request_path not in spec["paths"] or not parser_version):
        raise ValueError("Response is outside the evidence contract.")
    identity = hashlib.sha256(body).hexdigest()
    current = RawBody.objects.filter(pk=identity).first()
    if current and current.availability == "PRUNING":
        raise ValueError("Prune intent must be coordinated before the same body is reused.")
    if current and current.availability == "PRESENT":
        store.read(identity)  # Never silently repair an unexpected PRESENT loss.
    store.write(body)  # Bytes become durable before any evidence FK may refer to them.
    if store._read_bytes(identity) != body:
        raise ValueError("Evidence staging readback mismatch.")

    def save():
        if write_guard is not None:
            write_guard()
        current = RawBody.objects.filter(pk=identity).first()
        if current and current.availability == "PRUNING":
            raise ValueError("Concurrent prune intent blocks body publication.")
        if current and current.availability == "PRUNED":
            with _permit(("body", identity)):
                RawBody.objects.filter(pk=identity).update(availability="PRESENT", prune_intent=None,
                    intent_policy=None, intent_data_generation=None, intent_protection_generation=None,
                    intent_core_generation=None, intent_started_at=None)
        elif not current:
            RawBody.objects.create(content_hash=identity, size=len(body), availability="PRESENT")
        return RawMarketEvidence.objects.create(source=source, body_id=identity, content_hash=identity,
            fetched_at=fetched_at, as_of_date=as_of_date, mime_type=mime_type, size=len(body),
            request_path=request_path, parser_version=parser_version)
    return (_commit or run_short_write)(save)
