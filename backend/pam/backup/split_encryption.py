"""Real age CLI transport for each closed v2 component; v1 is untouched.

Only public recipient fingerprints and ciphertext hashes persist. An operator
supplies a separate identity file during a restore; it is never read or logged
by Python. Independent/off-host delivery remains an external qualification.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from threading import Event, Timer

from django.db import connection
from . import split_contract as personal, split_market_contract as market
from .encryption import EncryptionError, _age, _RECIPIENT
from .models import BackupRecord, RestoreTestRecord
from .package import _hash, _safe_root, _write
from .restore import RestoreInvalid, _TARGET, _regular
from .bundle import read_json as _read_json
from .split_restore import _load as load_personal, restore_personal
from .split_market import _load_market, _restore_split_backup_locked, _root_size, check_private_write_peak
from pam.market.evidence import BodyStore
from pam.market.body_intents import storage_lock
from pam.config.trial_resource_policy import private_capacity_limit
from django.utils import timezone

_BODY_ENTRY = re.compile(r'bodies/([0-9a-f]{2})/([0-9a-f]{64})\Z')
_HEADER = b'age-encryption.org/v1\n'
MAX_CIPHER_BYTES = market.MAX_PACKAGE_BYTES + 16 * 1024 * 1024
_PG_PERSONAL_RECEIPT = 'pam-split-age-pg-personal-v2'


@contextmanager
def _age_stream(executable, arguments, *, encrypt):
    """Stream tar through age with a deadline that also interrupts pipe I/O."""
    try:
        child = subprocess.Popen([str(executable), *map(str, arguments)],
            stdin=subprocess.PIPE if encrypt else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL if encrypt else subprocess.PIPE,
            stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise EncryptionError('age operation did not start.') from exc
    pipe = child.stdin if encrypt else child.stdout
    expired = Event()

    def stop_at_deadline():
        expired.set()
        child.kill()

    timer = Timer(300, stop_at_deadline)
    timer.daemon = True
    timer.start()
    try:
        yield pipe
        pipe.close()
        if child.wait() != 0:
            if expired.is_set():
                raise EncryptionError('age stream deadline exceeded.')
            raise EncryptionError('age operation failed.')
    except OSError as exc:
        if expired.is_set():
            raise EncryptionError('age stream deadline exceeded.') from exc
        raise EncryptionError('age stream did not complete.') from exc
    finally:
        timer.cancel()
        if child.poll() is None:
            child.kill()
        child.wait()
        if not pipe.closed:
            try:
                pipe.close()
            except OSError:
                pass


def _add_tar_entries(tar, package, backup_id, component, manifest):
    for relative in ('manifest.json', *sorted(manifest['files'])):
        if not allowed_entry(component, relative):
            raise EncryptionError('Split component entry contract differs.')
        source = package / relative
        _regular(source)
        info = tarfile.TarInfo(backup_id + '/' + relative)
        info.size, info.mode = source.stat().st_size, 0o600
        with source.open('rb') as stream:
            tar.addfile(info, stream)


def allowed_entry(component, relative):
    if component == 'PERSONAL':
        return relative in {'manifest.json', 'personal.json'}
    if component != 'MARKET_LATEST':
        return False
    match = _BODY_ENTRY.fullmatch(relative)
    return relative in {'manifest.json', 'market.json'} or bool(match and match[1] == match[2][:2])


def _durable(record):
    current = BackupRecord.objects.get(pk=record.pk)
    if current.status != 'READY' or current.package_name != current.pk.hex:
        raise EncryptionError('A durable READY split record is required.')
    return current


def _validated(record, root, personal_record=None):
    package = root / record.package_name
    BodyStore._check_components(package)
    _, header = _read_json(package / 'manifest.json', personal.MAX_MARKET_MANIFEST_BYTES)
    if type(header) is not dict:
        raise EncryptionError('Split manifest is invalid.')
    component = header.get('component')
    if component == 'PERSONAL':
        manifest, _ = load_personal(record, package)
    elif component == 'MARKET_LATEST' and personal_record is not None:
        primary = _durable(personal_record)
        if primary.owner_id != record.owner_id:
            raise EncryptionError('Split component owners differ.')
        pm, tables = load_personal(primary, root / primary.package_name)
        manifest, _ = _load_market(record, package, primary, pm, tables)
    else:
        raise EncryptionError('Unsupported split component or absent PERSONAL binding.')
    return component, manifest


def encryption_write_peak(manifest):
    manifest_allowance = (personal.MAX_MARKET_MANIFEST_BYTES if manifest['component'] == 'MARKET_LATEST'
                          else personal.MAX_MANIFEST_BYTES)
    total = sum(info['size'] for info in manifest['files'].values()) + manifest_allowance
    # Tar entry headers, record padding and age framing.
    padding = 16 * 1024 * 1024
    if manifest.get('source_backend') == 'postgresql':
        return total + 1024 * (1 + len(manifest['files'])) + padding
    return total * 2 + padding


@storage_lock()
def encrypt_split_package(record, package_root, recipient, *, personal_record=None, age_executable='age',
        proof_recipient=None):
    """Validate plaintext first, then publish one new ciphertext plus bound receipt."""
    if type(recipient) is not str or not _RECIPIENT.fullmatch(recipient):
        raise EncryptionError('An X25519 age recipient is required.')
    if proof_recipient is not None and (type(proof_recipient) is not str
            or not _RECIPIENT.fullmatch(proof_recipient) or proof_recipient == recipient):
        raise EncryptionError('Invalid separate age proof recipient.')
    current = _durable(record)
    root = _safe_root(package_root)
    final, descriptor = root / (current.pk.hex + '.age'), root / (current.pk.hex + '.age.json')
    if final.exists() or descriptor.exists() or current.encrypted_sha256 or current.recipient_fingerprint:
        raise EncryptionError('This split record already has ciphertext binding.')
    try:
        component, manifest = _validated(current, root, personal_record)
        stream_archive = manifest.get('source_backend') == 'postgresql'
        peak = encryption_write_peak(manifest)
        check_private_write_peak(peak)
        if (_root_size(root) + peak > private_capacity_limit(market.MAX_PRIVATE_BYTES, backup_paths=(root,)) or
                shutil.disk_usage(root).free < 10 * 1024**3 + peak):
            raise EncryptionError('Split encryption private peak bound exceeded.')
        if stream_archive and connection.vendor == 'postgresql' and not connection.in_atomic_block:
            # The package lock remains held. No database reads are needed while
            # age streams the validated files, so release the ORM connection.
            connection.close()
        with tempfile.TemporaryDirectory(prefix='.age-', dir=root) as scratch:
            archive, output = Path(scratch) / 'package.tar', Path(scratch) / 'package.age'
            os.chmod(scratch, 0o700)
            arguments = ['-r', recipient]
            if proof_recipient is not None:
                if not stream_archive:
                    raise EncryptionError('A proof recipient requires a PostgreSQL split.')
                arguments.extend(('-r', proof_recipient))
            arguments.extend(('-o', output))
            if stream_archive:
                with _age_stream(age_executable, arguments, encrypt=True) as stream:
                    with tarfile.open(fileobj=stream, mode='w|', format=tarfile.USTAR_FORMAT) as tar:
                        _add_tar_entries(tar, root / current.package_name, current.pk.hex, component, manifest)
            else:
                with tarfile.open(archive, 'w', format=tarfile.USTAR_FORMAT) as tar:
                    _add_tar_entries(tar, root / current.package_name, current.pk.hex, component, manifest)
                os.chmod(archive, 0o600)
                _age(age_executable, [*arguments, archive])
            _regular(output)
            if output.stat().st_size > MAX_CIPHER_BYTES or output.stat().st_size <= len(_HEADER):
                raise EncryptionError('Split ciphertext size differs.')
            with output.open('rb') as stream:
                if stream.read(len(_HEADER)) != _HEADER:
                    raise EncryptionError('Split ciphertext header differs.')
            os.chmod(output, 0o600)
            cipher_hash = _hash(output)
            fingerprint = hashlib.sha256(recipient.encode('ascii')).hexdigest()
            receipt_format = (_PG_PERSONAL_RECEIPT if stream_archive and component == 'PERSONAL'
                              else 'pam-split-age-v2')
            receipt = dict(format=receipt_format, backup_id=str(current.pk), component=component,
                manifest_sha256=current.manifest_sha256, cipher_sha256=cipher_hash,
                cipher_size=output.stat().st_size, recipient_fingerprint=fingerprint)
            os.rename(output, final)
            _write(descriptor, personal.canonical(receipt))
            current.encrypted_sha256, current.recipient_fingerprint = cipher_hash, fingerprint
            current.save(update_fields=['encrypted_sha256', 'recipient_fingerprint'])
            record.encrypted_sha256, record.recipient_fingerprint = cipher_hash, fingerprint
            return final
    except (RestoreInvalid, OSError, ValueError, TypeError, KeyError, tarfile.TarError) as exc:
        raise EncryptionError('Split plaintext or encryption validation failed.') from exc


def _cipher_receipt(record, packages):
    cipher = packages / (record.pk.hex + '.age')
    descriptor = packages / (record.pk.hex + '.age.json')
    _regular(cipher)
    _, receipt = _read_json(descriptor, personal.MAX_MANIFEST_BYTES)
    fields = {'format', 'backup_id', 'component', 'manifest_sha256', 'cipher_sha256', 'cipher_size', 'recipient_fingerprint'}
    if (type(receipt) is not dict or set(receipt) != fields or
            receipt['format'] not in {'pam-split-age-v2', _PG_PERSONAL_RECEIPT} or
            (receipt['format'] == _PG_PERSONAL_RECEIPT and receipt['component'] != 'PERSONAL') or
            receipt['backup_id'] != str(record.pk) or receipt['manifest_sha256'] != record.manifest_sha256 or
            receipt['component'] not in {'PERSONAL', 'MARKET_LATEST'} or
            not personal.SHA256.fullmatch(record.encrypted_sha256) or
            not personal.SHA256.fullmatch(record.recipient_fingerprint) or
            receipt['cipher_sha256'] != record.encrypted_sha256 or
            receipt['recipient_fingerprint'] != record.recipient_fingerprint or
            type(receipt['cipher_size']) is not int or
            not len(_HEADER) < receipt['cipher_size'] <= MAX_CIPHER_BYTES or
            cipher.stat().st_size != receipt['cipher_size'] or _hash(cipher) != record.encrypted_sha256):
        raise EncryptionError('Split ciphertext/recipient/durable-record binding differs.')
    return cipher, receipt


def _extract_members(record, component, tar, scratch, *, postgres_personal=False):
    package = scratch / record.pk.hex
    package.mkdir(mode=0o700)
    total, seen = 0, set()
    for member in tar:
        prefix = record.pk.hex + '/'
        relative = member.name[len(prefix):] if member.name.startswith(prefix) else ''
        manifest_allowance = (personal.MAX_MARKET_MANIFEST_BYTES if component == 'MARKET_LATEST'
                              else personal.MAX_MANIFEST_BYTES)
        bound = (manifest_allowance if relative == 'manifest.json' else
                 personal.personal_byte_limit('postgresql' if postgres_personal else None) if component == 'PERSONAL' else
                 market.MAX_MARKET_BYTES if relative == 'market.json' else market.MAX_BODY_BYTES)
        total += member.size
        if (not member.isfile() or member.issparse() or member.pax_headers or
                not member.name.startswith(prefix) or not allowed_entry(component, relative) or
                relative in seen or type(member.size) is not int or not 0 <= member.size <= bound or
                total > market.MAX_PACKAGE_BYTES or len(seen) >= personal.MAX_TOTAL_ROWS):
            raise EncryptionError('Decrypted split archive entry differs or exceeds bound.')
        seen.add(relative)
        source = tar.extractfile(member)
        if source is None:
            raise EncryptionError('Decrypted split entry is unreadable.')
        destination = package / relative
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
        descriptor = os.open(destination, flags, 0o600)
        with os.fdopen(descriptor, 'wb') as output:
            remaining = member.size
            while remaining:
                chunk = source.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise EncryptionError('Decrypted split entry is truncated.')
                output.write(chunk)
                remaining -= len(chunk)
            output.flush()
            os.fsync(output.fileno())
    if 'manifest.json' not in seen:
        raise EncryptionError('Decrypted split manifest is missing.')
    if postgres_personal:
        raw, manifest = _read_json(package / 'manifest.json', personal.MAX_MANIFEST_BYTES)
        if type(manifest) is not dict or manifest.get('source_backend') != 'postgresql':
            raise EncryptionError('Decrypted PostgreSQL PERSONAL backend differs.')
        if hashlib.sha256(raw).hexdigest() != record.manifest_sha256:
            raise EncryptionError('Decrypted PostgreSQL PERSONAL manifest differs.')


def _extract(record, component, archive, scratch):
    if archive.stat().st_size > MAX_CIPHER_BYTES:
        raise EncryptionError('Decrypted split archive size exceeded.')
    with tarfile.open(archive, 'r:') as tar:
        _extract_members(record, component, tar, scratch)


@contextmanager
def _decrypted_locked(records, package_root, restore_root, identity_path, age_executable, *, attempts_out=None):
    packages, root = _safe_root(package_root), _safe_root(restore_root)
    identity = Path(identity_path).absolute()
    refreshed = [_durable(record) for record in records]
    if any(before.owner_id != after.owner_id for before, after in zip(records, refreshed, strict=True)):
        raise EncryptionError('Encrypted split durable owner changed before read protection.')
    records = refreshed
    attempts = [RestoreTestRecord.objects.create(backup=record, owner_id=record.owner_id, status='RUNNING') for record in records]
    try:
        if (identity.is_relative_to(packages) or identity.is_relative_to(root) or
                packages == root or packages.is_relative_to(root) or root.is_relative_to(packages)):
            raise EncryptionError('A separate temporary restore identity and isolated roots are required.')
        BodyStore._check_components(identity)
        _regular(identity)
        if os.name == 'posix' and identity.stat().st_mode & 0o077:
            raise EncryptionError('Restore identity permissions are too broad.')
        checked = [(record, *_cipher_receipt(record, packages)) for record in records]
        stream_archive = any(receipt.get('format') == _PG_PERSONAL_RECEIPT for _, _, receipt in checked)
        peak = sum(receipt['cipher_size'] * (1 if stream_archive else 2) for _, _, receipt in checked)
        check_private_write_peak(peak)
        if (_root_size(packages) + _root_size(root) + peak
                > private_capacity_limit(market.MAX_PRIVATE_BYTES, backup_paths=(packages, root)) or
                shutil.disk_usage(packages).free < 10 * 1024**3 + peak):
            raise EncryptionError('Split decryption private peak bound exceeded.')
        # Scratch is below packages (not restores); the unchanged PERSONAL gate
        # still requires its package and restore roots to be disjoint.
        with tempfile.TemporaryDirectory(prefix='.decrypt-', dir=packages) as work:
            scratch = Path(work)
            os.chmod(scratch, 0o700)
            for record, cipher, receipt in checked:
                if stream_archive:
                    with _age_stream(age_executable, ['-d', '-i', identity, cipher], encrypt=False) as stream:
                        with tarfile.open(fileobj=stream, mode='r|') as tar:
                            _extract_members(record, receipt['component'], tar, scratch,
                                postgres_personal=receipt.get('format') == _PG_PERSONAL_RECEIPT)
                        # Consume bounded tar padding and force age to authenticate
                        # the end of the stream before creating a restore target.
                        if len(stream.read(tarfile.RECORDSIZE + 1)) > tarfile.RECORDSIZE or stream.read(1):
                            raise EncryptionError('Unexpected trailing split archive data.')
                    continue
                archive = scratch / (record.pk.hex + '.tar')
                _age(age_executable, ['-d', '-i', identity, '-o', archive, cipher])
                _regular(archive)
                os.chmod(archive, 0o600)
                _extract(record, receipt['component'], archive, scratch)
                archive.unlink()
            yield scratch
        for attempt in attempts:
            attempt.status, attempt.finished_at = 'PASS', timezone.now()
            attempt.integrity = dict(component_decryption_verified=True, cipher_sha256=attempt.backup.encrypted_sha256,
                manifest_sha256=attempt.backup.manifest_sha256, recipient_fingerprint=attempt.backup.recipient_fingerprint)
            attempt.save(update_fields=['status', 'finished_at', 'integrity'])
        if attempts_out is not None:
            attempts_out.extend(attempts)
    except Exception as exc:
        for attempt in attempts:
            attempt.status, attempt.finished_at = 'FAILED', timezone.now()
            attempt.error_category = 'SPLIT_ENCRYPTION_FAILURE'
            attempt.save(update_fields=['status', 'finished_at', 'error_category'])
        if isinstance(exc, (RestoreInvalid, OSError, ValueError, TypeError, KeyError, tarfile.TarError)):
            raise EncryptionError('Encrypted split restore validation failed.') from exc
        raise


@contextmanager
def _decrypted(records, package_root, restore_root, identity_path, age_executable):
    with storage_lock():
        with _decrypted_locked(records, package_root, restore_root, identity_path, age_executable) as scratch:
            yield scratch


def _new_target(root, target_name):
    root = _safe_root(root)
    if type(target_name) is not str or not _TARGET.fullmatch(target_name):
        raise EncryptionError('Encrypted split target name invalid.')
    target = root / target_name
    BodyStore._check_components(target)
    if target.exists():
        raise EncryptionError('Encrypted split restore requires a new target.')


@storage_lock()
def restore_encrypted_personal(record, package_root, restore_root, target_name, identity_path,
        *, age_executable='age', owner=None):
    return _restore_encrypted_personal_locked(record, package_root, restore_root, target_name,
        identity_path, age_executable=age_executable, owner=owner)


def _restore_encrypted_personal_locked(record, package_root, restore_root, target_name, identity_path,
        *, age_executable='age', owner=None):
    current = _durable(record)
    if current.owner_id != (owner.pk if owner else None):
        raise EncryptionError('Encrypted PERSONAL owner differs.')
    _new_target(restore_root, target_name)
    attempts = []
    with _decrypted_locked([current], package_root, restore_root, identity_path, age_executable,
            attempts_out=attempts) as scratch:
        component, _ = _validated(current, scratch)
        if component != 'PERSONAL':
            raise EncryptionError('Encrypted PERSONAL component is required.')
        receipt = restore_personal(current, scratch, restore_root, target_name, owner=owner)
    receipt.integrity['encrypted_restore'] = dict(format='pam-encrypted-restore-v2', kind='PERSONAL',
        target=str(Path(restore_root).absolute() / target_name),
        decryption_receipt_ids=[str(a.pk) for a in attempts],
        personal_cipher_sha256=current.encrypted_sha256)
    receipt.save(update_fields=['integrity'])
    return receipt


@storage_lock()
def restore_encrypted_split(result, package_root, restore_root, target_name, identity_path,
        *, age_executable='age', owner=None):
    return _restore_encrypted_split_locked(result, package_root, restore_root, target_name,
        identity_path, age_executable=age_executable, owner=owner)


def _restore_encrypted_split_locked(result, package_root, restore_root, target_name, identity_path,
        *, age_executable='age', owner=None):
    primary, attached = _durable(result.personal_record), _durable(result.market_record)
    if any(r.owner_id != (owner.pk if owner else None) for r in (primary, attached)):
        raise EncryptionError('Encrypted split owner differs.')
    _new_target(restore_root, target_name)
    attempts = []
    started = timezone.now()
    with _decrypted_locked([primary, attached], package_root, restore_root, identity_path, age_executable,
            attempts_out=attempts) as scratch:
        if _validated(primary, scratch)[0] != 'PERSONAL' or _validated(attached, scratch, primary)[0] != 'MARKET_LATEST':
            raise EncryptionError('Encrypted split pair differs.')
        # Both complete plaintext components are validated before target creation.
        receipt = _restore_split_backup_locked(result, scratch, restore_root, target_name, owner=owner)
    personal_proof = RestoreTestRecord.objects.get(backup=primary, status='PASS',
        started_at__gte=started, integrity__market_state='MISSING')
    receipt.record.integrity['encrypted_restore'] = dict(format='pam-encrypted-restore-v2', kind='COMBINED',
        target=str(receipt.target), decryption_receipt_ids=[str(a.pk) for a in attempts],
        personal_restore_receipt_id=str(personal_proof.pk),
        personal_cipher_sha256=primary.encrypted_sha256, market_cipher_sha256=attached.encrypted_sha256)
    receipt.record.save(update_fields=['integrity'])
    return receipt
