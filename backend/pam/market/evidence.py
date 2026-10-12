"""Atomic content-addressed files under a private operator-controlled root."""
import hashlib
import os
from pathlib import Path
import re
import stat
from uuid import uuid4

from pam.core.transactions import run_short_write
from pam.core.values import require_utc

from .models import RawBody, RawMarketEvidence


class BodyStore:
    def __init__(self, root):
        self.root = Path(root).absolute()
        self._check_components(self.root)
        self.root.mkdir(parents=True, exist_ok=True)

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
        path = self.path(identity)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            self._read_bytes(identity)
            return identity
        temp = path.parent / (identity + "." + uuid4().hex + ".tmp")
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


def archive(source, store, body, *, fetched_at, mime_type, request_path, parser_version, as_of_date=None):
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

    def save():
        current = RawBody.objects.filter(pk=identity).first()
        if current and current.availability == "PRUNING":
            raise ValueError("Concurrent prune intent blocks body publication.")
        if current and current.availability == "PRUNED":
            store._read_bytes(identity)
            with _permit(("body", identity)):
                RawBody.objects.filter(pk=identity).update(availability="PRESENT", prune_intent=None,
                    intent_policy=None, intent_data_generation=None, intent_protection_generation=None,
                    intent_core_generation=None, intent_started_at=None)
        elif not current:
            RawBody.objects.create(content_hash=identity, size=len(body), availability="PRESENT")
        return RawMarketEvidence.objects.create(source=source, body_id=identity, content_hash=identity,
            fetched_at=fetched_at, as_of_date=as_of_date, mime_type=mime_type, size=len(body),
            request_path=request_path, parser_version=parser_version)
    return run_short_write(save)
