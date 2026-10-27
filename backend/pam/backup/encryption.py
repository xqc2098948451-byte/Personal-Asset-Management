"""age CLI X25519 adapter; private identities never enter application state."""

import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

from django.utils import timezone

from pam.market.evidence import BodyStore

from .models import RestoreTestRecord
from .package import _hash, _safe_root
from .restore import _manifest, _regular, restore_local_backup


class EncryptionError(RuntimeError):
    pass


_RECIPIENT = re.compile(r"age1[023456789acdefghjklmnpqrstuvwxyz]{58}\Z")
_ENTRY = re.compile(r"(?:manifest\.json|database\.sqlite3|bodies/[0-9a-f]{2}/[0-9a-f]{64})\Z")


def _age(executable, arguments):
    try:
        result = subprocess.run([str(executable), *map(str, arguments)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EncryptionError("age operation did not complete.") from exc
    if result.returncode != 0:
        raise EncryptionError("age operation failed.")


def encrypt_local_package(record, package_root, recipient, *, age_executable="age"):
    """Produce and verify a local cipher without claiming independent copy."""
    if record.status != "READY" or record.package_name != record.pk.hex:
        raise EncryptionError("A READY package is required.")
    if not isinstance(recipient, str) or _RECIPIENT.fullmatch(recipient) is None:
        raise EncryptionError("An X25519 age recipient is required.")
    root = _safe_root(package_root)
    package = root / record.package_name
    manifest = _manifest(record, package)
    final = root / (record.package_name + ".age")
    if final.exists():
        raise EncryptionError("This package already has a local ciphertext.")
    with tempfile.TemporaryDirectory(prefix=".age-work-", dir=root) as scratch:
        archive = Path(scratch) / "package.tar"
        output = Path(scratch) / "package.age"
        with tarfile.open(archive, "w") as tar:
            for relative in ("manifest.json", *sorted(manifest["files"])):
                source = package / relative
                _regular(source)
                info = tarfile.TarInfo(record.package_name + "/" + relative)
                info.size = source.stat().st_size
                info.mode = 0o600
                with source.open("rb") as stream:
                    tar.addfile(info, stream)
        _age(age_executable, ["-r", recipient, "-o", output, archive])
        _regular(output)
        with output.open("rb") as stream:
            if stream.read(len(b"age-encryption.org/v1\n")) != b"age-encryption.org/v1\n":
                raise EncryptionError("age ciphertext header is invalid.")
        digest = _hash(output)
        os.replace(output, final)
        record.encrypted_sha256 = digest
        record.recipient_fingerprint = hashlib.sha256(recipient.encode("ascii")).hexdigest()
        record.save(update_fields=["encrypted_sha256", "recipient_fingerprint"])
        return final


def restore_encrypted_package(record, package_root, restore_root, target_name, identity_path,
        *, age_executable="age", owner=None):
    """Decrypt to controlled scratch, verify the archive, then use the same restore gate."""
    packages, root = _safe_root(package_root), _safe_root(restore_root)
    cipher = packages / (record.pk.hex + ".age")
    identity = Path(identity_path).absolute()
    try:
        if (record.status != "READY" or not record.encrypted_sha256
                or identity.is_relative_to(packages) or identity.is_relative_to(root)):
            raise EncryptionError("Ciphertext or separate identity is unavailable.")
        BodyStore._check_components(identity)
        _regular(identity)
        _regular(cipher)
        if _hash(cipher) != record.encrypted_sha256:
            raise EncryptionError("Ciphertext hash differs from durable record.")
        with tempfile.TemporaryDirectory(prefix=".decrypt-work-", dir=root) as scratch:
            temp_root = Path(scratch)
            archive = temp_root / "decrypted.tar"
            _age(age_executable, ["-d", "-i", identity, "-o", archive, cipher])
            package = temp_root / record.pk.hex
            package.mkdir(mode=0o700)
            with tarfile.open(archive, "r:") as tar:
                seen = set()
                for member in tar:
                    prefix = record.pk.hex + "/"
                    if (not member.isfile() or not member.name.startswith(prefix)
                            or _ENTRY.fullmatch(member.name[len(prefix):]) is None
                            or member.name in seen):
                        raise EncryptionError("Decrypted archive contains an invalid entry.")
                    seen.add(member.name)
                    source = tar.extractfile(member)
                    if source is None:
                        raise EncryptionError("Decrypted archive entry is unreadable.")
                    destination = package / member.name[len(prefix):]
                    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                        getattr(os, "O_NOFOLLOW", 0), 0o600)
                    with os.fdopen(descriptor, "wb") as output:
                        remaining = member.size
                        while remaining:
                            chunk = source.read(min(1024 * 1024, remaining))
                            if not chunk:
                                raise EncryptionError("Decrypted archive entry was truncated.")
                            output.write(chunk)
                            remaining -= len(chunk)
                        output.flush()
                        os.fsync(output.fileno())
            archive.unlink()
            return restore_local_backup(record, temp_root, root, target_name, owner=owner,
                _decrypted_staging=True)
    except (EncryptionError, tarfile.TarError, OSError) as exc:
        RestoreTestRecord.objects.create(backup=record, owner=owner, status="FAILED",
            finished_at=timezone.now(), error_category="ENCRYPTION_FAILURE")
        if isinstance(exc, EncryptionError):
            raise
        raise EncryptionError("Encrypted package could not be restored.") from exc
