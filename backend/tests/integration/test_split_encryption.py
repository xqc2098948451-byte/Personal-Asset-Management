"""Finite fake-age transport branches; actual age qualification is separate."""
import importlib.util
from pathlib import Path
import hashlib
import json
import tarfile
import pytest

from tests.integration.test_split_market import env, market_template, history_env, nav, roots


def test_split_encryption_has_separate_closed_entry_contract():
    assert importlib.util.find_spec('pam.backup.split_encryption') is not None, 'split age adapter missing'
    from pam.backup.split_encryption import allowed_entry
    assert allowed_entry('PERSONAL', 'personal.json')
    assert not allowed_entry('PERSONAL', 'market.json')
    assert allowed_entry('MARKET_LATEST', 'market.json')
    assert not allowed_entry('MARKET_LATEST', 'database.sqlite3')
    assert not allowed_entry('MARKET_LATEST', '../personal.json')


def test_postgresql_personal_package_size_is_bound_to_backend(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from uuid import uuid4

    from pam.backup import split_contract, split_export
    from pam.backup.package import BackupInvalid

    record = SimpleNamespace(pk=uuid4(), snapshot_at=datetime.now(timezone.utc))
    monkeypatch.setattr(split_contract, 'MAX_PERSONAL_BYTES', 128)
    monkeypatch.setattr(split_contract, 'MAX_POSTGRESQL_PERSONAL_BYTES', 256, raising=False)
    tables = {'example': {'rows': [['x' * 50]]}}
    with pytest.raises(BackupInvalid, match='byte bound'):
        split_export._personal_package(tables, [], 'schema', 'source', record)
    raw, manifest = split_export._personal_package(tables, [], 'schema', 'source', record,
        source_backend='postgresql')
    assert 128 < len(raw) <= 256
    assert manifest['source_backend'] == 'postgresql'
    with pytest.raises(BackupInvalid, match='byte bound'):
        split_export._personal_package({'example': {'rows': [['x' * 300]]}}, [], 'schema',
            'source', record, source_backend='postgresql')


def test_postgresql_personal_stream_has_no_tar_file_and_recovers_large_payload(tmp_path, monkeypatch):
    import io
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from uuid import uuid4

    from pam.backup import split_contract, split_encryption, split_export

    record = SimpleNamespace(pk=uuid4(), snapshot_at=datetime.now(timezone.utc))
    record.package_name = record.pk.hex
    monkeypatch.setattr(split_contract, 'MAX_PERSONAL_BYTES', 128)
    monkeypatch.setattr(split_contract, 'MAX_POSTGRESQL_PERSONAL_BYTES', 1024)
    raw, manifest = split_export._personal_package({'example': {'rows': [['x' * 300]]}}, [],
        'schema', 'source', record, source_backend='postgresql')
    manifest_bytes = split_contract.canonical(manifest)
    record.manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    original = tmp_path / 'original'
    original.mkdir()
    (original / 'manifest.json').write_bytes(manifest_bytes)
    (original / 'personal.json').write_bytes(raw)
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode='w|', format=tarfile.USTAR_FORMAT) as tar:
        split_encryption._add_tar_entries(tar, original, record.pk.hex, 'PERSONAL', manifest)
    archive.seek(0)
    with tarfile.open(fileobj=archive, mode='r|') as tar:
        split_encryption._extract_members(record, 'PERSONAL', tar, tmp_path, postgres_personal=True)
    assert (tmp_path / record.pk.hex / 'personal.json').read_bytes() == raw
    assert not list(tmp_path.rglob('*.tar'))
    legacy = tmp_path / 'legacy'
    legacy.mkdir()
    archive.seek(0)
    with tarfile.open(fileobj=archive, mode='r|') as tar:
        with pytest.raises(split_encryption.EncryptionError, match='exceeds bound'):
            split_encryption._extract_members(record, 'PERSONAL', tar, legacy)


@pytest.fixture
def fake_age(monkeypatch):
    """Transport test only: intentionally NOT cryptography or actual age execution."""
    import pam.backup.split_encryption as module
    def run(executable, args):
        target, source = Path(args[args.index('-o') + 1]), Path(args[-1])
        if '-d' in args:
            from pam.backup.models import RestoreTestRecord
            assert RestoreTestRecord.objects.filter(backup_id=source.stem, status='RUNNING').exists()
            if Path(args[args.index('-i') + 1]).read_bytes() != b'OFFLINE-TEST-IDENTITY':
                raise module.EncryptionError('age operation failed.')
            raw = source.read_bytes()
            if not raw.startswith(b'age-encryption.org/v1\n'):
                raise module.EncryptionError('age operation failed.')
            target.write_bytes(raw[len(b'age-encryption.org/v1\n'):])
        else:
            target.write_bytes(b'age-encryption.org/v1\n' + source.read_bytes())
    monkeypatch.setattr(module, '_age', run)
    return module


def encrypted_pair(history_env, tmp_path, module):
    from datetime import date
    from pam.backup.split_market import create_split_backup
    nav(history_env, '000307', date(2026, 10, 28))
    packages, restores = roots(tmp_path)
    result = create_split_backup(history_env['store'], packages, owner=history_env['owner'])
    recipient = 'age1' + 'q'*58
    module.encrypt_split_package(result.personal_record, packages, recipient)
    module.encrypt_split_package(result.market_record, packages, recipient, personal_record=result.personal_record)
    identity = tmp_path / 'identity.txt'
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    return result, packages, restores, identity


def test_fake_age_combined_and_personal_only_roundtrip(history_env, tmp_path, fake_age):
    module = fake_age
    result, packages, restores, identity = encrypted_pair(history_env, tmp_path, module)
    # Preserve the plaintext originals under unrelated names, proving decrypt
    # and validation consume only the two ciphertexts and durable bindings.
    (packages / result.personal_record.package_name).rename(packages / 'held-personal')
    (packages / result.market_record.package_name).rename(packages / 'held-market')
    personal = module.restore_encrypted_personal(result.personal_record, packages, restores, 'only', identity,
        owner=history_env['owner'])
    assert personal.status == 'PASS' and personal.integrity['market_state'] == 'MISSING'
    receipt = module.restore_encrypted_split(result, packages, restores, 'both', identity, owner=history_env['owner'])
    assert receipt.status == 'PASS' and receipt.integrity['market_state'] == 'ATTACHED'
    assert not list(restores.glob('.decrypt-*'))


@pytest.mark.parametrize('fault', ['bad_key', 'missing_key', 'key_in_packages', 'bad_cipher', 'recipient_hash', 'path', 'extra', 'size', 'missing_body', 'target_exists'])
def test_fake_age_rejects_transport_faults(history_env, tmp_path, fake_age, fault):
    module = fake_age
    result, packages, restores, identity = encrypted_pair(history_env, tmp_path, module)
    record = result.market_record
    if fault == 'bad_key':
        identity.write_bytes(b'WRONG')
    elif fault == 'missing_key':
        identity.unlink()
    elif fault == 'key_in_packages':
        relocated = packages / 'invalid-identity.txt'
        identity.rename(relocated)
        identity = relocated
    elif fault == 'bad_cipher':
        (packages / (record.pk.hex + '.age')).write_bytes(b'badcipher')
    elif fault == 'recipient_hash':
        record.recipient_fingerprint = '0'*64
        record.save(update_fields=['recipient_fingerprint'])
    elif fault == 'target_exists':
        (restores / 'invalid').mkdir()
    else:
        cipher = packages / (record.pk.hex + '.age')
        archive = tmp_path / 'edited.tar'
        with tarfile.open(archive, 'w') as tar:
            package = packages / record.package_name
            for source in sorted(package.rglob('*')):
                if not source.is_file(): continue
                relative = source.relative_to(package).as_posix()
                if fault == 'missing_body' and relative.startswith('bodies/'): continue
                info = tarfile.TarInfo(record.pk.hex + '/' + relative)
                info.size = source.stat().st_size
                with source.open('rb') as stream: tar.addfile(info, stream)
            if fault in ('path', 'extra', 'size'):
                info = tarfile.TarInfo(record.pk.hex + '/' + ('../escape' if fault == 'path' else 'extra.sql' if fault == 'extra' else 'market.json'))
                info.size = 2**31 if fault == 'size' else 0
                # Oversize entry is rejected from its header before contents.
                tar.fileobj.write(info.tobuf())
        cipher.write_bytes(b'age-encryption.org/v1\n' + archive.read_bytes())
        record.encrypted_sha256 = hashlib.sha256(cipher.read_bytes()).hexdigest()
        record.save(update_fields=['encrypted_sha256'])
        descriptor = packages / (record.pk.hex + '.age.json')
        value = json.loads(descriptor.read_bytes())
        value.update(cipher_sha256=record.encrypted_sha256, cipher_size=cipher.stat().st_size)
        descriptor.write_bytes(json.dumps(value, sort_keys=True, separators=(',', ':')).encode())
    with pytest.raises((module.EncryptionError, ValueError)):
        module.restore_encrypted_split(result, packages, restores, 'invalid', identity, owner=history_env['owner'])
    if fault != 'target_exists': assert not (restores / 'invalid').exists()
