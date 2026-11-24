"""Offline lifecycle qualification; fake age is transport, never cryptography."""
from datetime import date
import importlib.util
import json
import sqlite3
from types import SimpleNamespace

import pytest

from tests.integration.test_split_market import env, market_template, history_env, nav, roots
from tests.integration.test_split_encryption import fake_age


def api():
    assert importlib.util.find_spec('pam.backup.retirement'), 'native market lifecycle producer missing'
    from pam.backup import retirement
    return retirement


def pair(e, packages, age):
    from pam.backup.split_market import create_split_backup
    result = create_split_backup(e['store'], packages, owner=e['owner'])
    recipient = 'age1' + 'q' * 58
    age.encrypt_split_package(result.personal_record, packages, recipient)
    age.encrypt_split_package(result.market_record, packages, recipient, personal_record=result.personal_record)
    return result


def setup(e, tmp_path, age):
    nav(e, '000307', date(2026, 10, 28))
    packages, restores = roots(tmp_path)
    return packages, restores, pair(e, packages, age)


def publish(m, result, packages, restores, e, name, previous=None, **kwargs):
    return m.publish_verified_market_current(result, packages, restores, name,
        owner=e['owner'], expected_previous=previous, **kwargs)


def test_postgresql_daily_capacity_includes_packages_ciphertext_and_restore(tmp_path, monkeypatch):
    from pam.backup.trial import TrialBackupError

    m = api()
    packages, restores = roots(tmp_path)
    schema = tmp_path / 'schema.sqlite3'
    with sqlite3.connect(schema):
        pass
    plan = {'combined_database': 1000}
    primary = {'files': {'personal.json': {'size': 100}}, 'component': 'PERSONAL', 'source_backend': 'postgresql'}
    market = {'files': {'market.json': {'size': 200}, 'bodies/a': {'size': 300}},
              'component': 'MARKET_LATEST', 'source_backend': 'postgresql', 'bodies': {'a': {'size': 300}}}
    monkeypatch.setattr(m, '_restore_capacity_plan', lambda *args, **kwargs: plan)
    estimates = iter((400, 800))
    monkeypatch.setattr(m, 'encryption_write_peak', lambda manifest: next(estimates), raising=False)
    seen = []

    def reject(size):
        seen.append(size)
        raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')

    with pytest.raises(TrialBackupError, match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        m.reserve_daily_publication_peak(schema, {}, {}, primary, market,
            package_bytes=700, check=reject)
    assert seen == [700 + 400 + 800 + 3000 + 300 + m._MAX_JOURNAL_BYTES + 3 * m.personal.MAX_MANIFEST_BYTES]
    assert not list(packages.iterdir()) and not list(restores.iterdir())


def test_native_restore_does_not_reserve_bytes_already_allocated_on_disk(tmp_path, monkeypatch):
    from pam.backup import split_market
    from pam.config import trial_resource_policy as policy

    m = api()
    packages, restores = roots(tmp_path)
    gib = 1024 ** 3
    monkeypatch.setattr(policy, 'postgresql_backup_uses_disk', lambda *paths, **kwargs: True)
    monkeypatch.setattr(m, 'postgresql_backup_uses_disk', lambda *paths: True)
    monkeypatch.setattr(m, '_root_size', lambda path: 20 * gib)
    monkeypatch.setattr(split_market, '_root_size', lambda path: 20 * gib)
    monkeypatch.setattr(m, '_plaintext_restore_peak', lambda *args: 2 * gib)
    monkeypatch.setattr(m.shutil, 'disk_usage', lambda path: SimpleNamespace(free=13 * gib))

    assert m._reserve_restore_peak(packages, restores, {}, {}, {}, {}, encrypted=False) == 2 * gib


@pytest.mark.parametrize(('personal_mib', 'combined_mib', 'retry_mib', 'expected_personal',
                          'expected_combined', 'encrypted'), [
    (512, 512, 448, 448, 448, False),
    (24, 32, 16, 16, 16, True),
    (12, 16, 512, 12, 16, True),
])
def test_postgresql_publication_retry_reserves_and_enforces_each_database_limit(
        history_env, tmp_path, fake_age, monkeypatch, personal_mib, combined_mib, retry_mib,
        expected_personal, expected_combined, encrypted):
    from pam.backup import split_market, split_restore

    m = api()
    packages, restores, result = setup(history_env, tmp_path, fake_age)
    mib = 1024**2
    # Stand in for the PostgreSQL source planner only. Reservation and the
    # PERSONAL/combined SQLite target writers run normally.
    plan = dict(personal_database=personal_mib * mib, combined_database=combined_mib * mib,
                bootstrap_allowance=4 * mib, page_size=4096)
    monkeypatch.setattr(m, 'connection', SimpleNamespace(vendor='postgresql', in_atomic_block=False))
    monkeypatch.setattr(m, '_restore_capacity_plan_for_backend', lambda *args: plan)
    manifest = json.loads((packages / result.market_record.package_name / 'manifest.json').read_bytes())
    body_bytes = sum(item['size'] for item in manifest['bodies'].values())
    cipher_bytes = sum((packages / (record.pk.hex + '.age')).stat().st_size
                       for record in (result.personal_record, result.market_record))
    expected_peak = 3 * expected_combined * mib + body_bytes + m._MAX_JOURNAL_BYTES + 3 * m.personal.MAX_MANIFEST_BYTES
    identity = None
    if encrypted:
        expected_peak += expected_personal * mib + 2 * cipher_bytes
        identity = tmp_path / 'one-use-identity'
        identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
        identity.chmod(0o600)
    reservations = []

    def reserve(size):
        assert size <= expected_peak
        reservations.append(size)

    monkeypatch.setattr(m, 'check_private_write_peak', reserve)
    limits = []
    limit_database = split_restore.limit_restore_database

    def observe_limit(database):
        limit_database(database)
        pages = database.execute('PRAGMA max_page_count').fetchone()[0]
        page_size = database.execute('PRAGMA page_size').fetchone()[0]
        limits.append(pages * page_size)

    monkeypatch.setattr(split_restore, 'limit_restore_database', observe_limit)
    monkeypatch.setattr(split_market, 'limit_restore_database', observe_limit)
    current = publish(m, result, packages, restores, history_env, 'retry', identity_path=identity,
                      retry_database_bytes=retry_mib * mib)
    assert current['verification_kind'] == ('ENCRYPTED_COMBINED' if encrypted else 'PLAINTEXT_COMBINED')
    assert reservations == [expected_peak]
    # Both bootstraps and PERSONAL imports, then the MARKET attachment.
    assert limits == ([expected_personal * mib] * 2 if encrypted else []) + [expected_combined * mib] * 3
    assert (plan['personal_database'], plan['combined_database']) == (personal_mib * mib, combined_mib * mib)


def test_postgresql_publication_rejects_invalid_retry_limits_before_restore(
        history_env, tmp_path, fake_age, monkeypatch):
    m = api()
    packages, restores, result = setup(history_env, tmp_path, fake_age)
    plan = dict(personal_database=16 * 1024**2, combined_database=32 * 1024**2,
                bootstrap_allowance=4 * 1024**2, page_size=4096)
    monkeypatch.setattr(m, '_restore_capacity_plan_for_backend', lambda *args: plan)
    with pytest.raises(m.MarketLifecycleError, match='retry'):
        publish(m, result, packages, restores, history_env, 'retry', retry_database_bytes=4096)
    monkeypatch.setattr(m, 'connection', SimpleNamespace(vendor='postgresql', in_atomic_block=False))
    for invalid in (False, 0, -4096, '4096', 4096.0, 512 * 1024**2 + 4096, 4097):
        with pytest.raises(m.MarketLifecycleError, match='retry'):
            publish(m, result, packages, restores, history_env, 'retry', retry_database_bytes=invalid)
    assert not list(restores.iterdir())
    assert not (packages / '.market-current').exists()


def test_plaintext_producer_publish_two_phase_retire_and_personal_audit_restore(history_env, tmp_path, fake_age):
    m = api()
    e = history_env
    p, r, old = setup(e, tmp_path, fake_age)
    first = publish(m, old, p, r, e, 'first')
    assert first['verification_kind'] == 'PLAINTEXT_COMBINED'
    assert first['encrypted_check'] is None
    assert m.verify_market_current(p, owner=e['owner']) == first
    assert first['date_vector'] and first['bodies']
    assert first['selected'][0]['observations'][0]['payload_sha256']
    assert first['selected'][0]['observations'][0]['body_sha256'] in first['bodies']
    new = pair(e, p, fake_age)
    second = publish(m, new, p, r, e, 'second', first['revision_sha256'])
    done = m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
    old.market_record.refresh_from_db()
    assert old.market_record.status == 'RETIRED'
    assert not (p / old.market_record.package_name).exists()
    assert (p / old.personal_record.package_name / 'personal.json').is_file()
    assert m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner']) == done
    assert m.verify_market_current(p, owner=e['owner']) == second
    # New PERSONAL includes honest terminal audit rows and restores with trusted
    # schema, FK and guards, rather than widening a package column allowlist.
    third = pair(e, p, fake_age)
    from pam.backup.split_restore import restore_personal
    receipt = restore_personal(third.personal_record, p, r, 'audit', owner=e['owner'])
    assert receipt.integrity['immutable_guards'] is True
    with sqlite3.connect(r / 'audit' / 'database.sqlite3') as db:
        assert db.execute('SELECT status FROM backup_backuprecord WHERE id=?', (old.market_record.pk.hex,)).fetchone() == ('RETIRED',)
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE backup_backuprecord SET status='BOGUS'")


def test_encrypted_native_producer_binds_final_target_and_both_decryptions(history_env, tmp_path, fake_age):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    identity = tmp_path / 'one-use-identity'
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    current = publish(m, result, p, r, e, 'encrypted', identity_path=identity)
    assert identity.exists()  # Caller owns import and withdrawal, never the library.
    assert current['verification_kind'] == 'ENCRYPTED_COMBINED'
    assert current['encrypted_check']['market_cipher_sha256'] == result.market_record.encrypted_sha256
    assert current['encrypted_check']['personal_cipher_sha256'] == result.personal_record.encrypted_sha256
    assert len(current['restore']['encrypted_restore']['decryption_receipt_ids']) == 2
    assert m.verify_market_current(p, owner=e['owner']) == current


@pytest.mark.parametrize('fault', ['fake', 'decrypt_only', 'wrong_target', 'cipher', 'manifest', 'body', 'extra', 'link', 'unreadable'])
def test_proof_and_artifact_tampering_fails_closed(history_env, tmp_path, fake_age, monkeypatch, fault):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    if fault in ('fake', 'decrypt_only', 'wrong_target'):
        from pam.backup.split_market import MarketAttachReceipt
        from pam.backup.models import RestoreTestRecord
        from django.utils import timezone
        real = m._restore_split_backup_locked
        def forged(*args, **kwargs):
            if fault == 'wrong_target':
                actual = real(*args, **kwargs)
                return MarketAttachReceipt(actual.record, r / 'wrong')
            record = RestoreTestRecord.objects.create(backup=result.market_record, owner=e['owner'], status='PASS',
                finished_at=timezone.now(),
                integrity={'component_decryption_verified': True} if fault == 'decrypt_only' else {'market_state': 'ATTACHED'})
            return MarketAttachReceipt(record, r / 'first')
        monkeypatch.setattr(m, '_restore_split_backup_locked', forged)
        with pytest.raises(m.MarketLifecycleError):
            publish(m, result, p, r, e, 'first')
        assert not (p / '.market-current' / 'current.json').exists()
        return
    current = publish(m, result, p, r, e, 'first')
    package = p / result.market_record.package_name
    target = package / 'manifest.json'
    if fault == 'cipher': target = p / (result.market_record.pk.hex + '.age')
    if fault == 'body': target = next((package / 'bodies').rglob('*' + next(iter(current['bodies']))))
    if fault == 'extra': target = package / 'unknown'
    if fault == 'link':
        held = tmp_path / 'held-manifest'
        target.rename(held)
        try: target.symlink_to(held)
        except OSError:
            import os
            os.link(held, target)
    elif fault == 'unreadable':
        real = m._hash
        def fail(path):
            if path.name.endswith('.age'): raise PermissionError('offline injected read denial')
            return real(path)
        monkeypatch.setattr(m, '_hash', fail)
    else: target.write_bytes(b'changed')
    with pytest.raises((m.MarketLifecycleError, OSError)):
        m.verify_market_current(p, owner=e['owner'])


@pytest.mark.parametrize('fault', ['personal', 'v1', 'owner', 'current', 'running', 'lease', 'stale', 'no_current'])
def test_retirement_refuses_unqualified_or_busy_input(history_env, tmp_path, fake_age, fault):
    m = api()
    e = history_env
    p, r, old = setup(e, tmp_path, fake_age)
    current = publish(m, old, p, r, e, 'first')
    new = pair(e, p, fake_age)
    if fault != 'no_current': current = publish(m, new, p, r, e, 'second', current['revision_sha256'])
    record, owner, expected = old.market_record, e['owner'], current['revision_sha256']
    from pam.backup.models import BackupRecord, BackupLease, RestoreTestRecord
    if fault == 'personal': record = old.personal_record
    if fault == 'v1': record = BackupRecord.objects.create(owner=owner, status='READY')
    if fault == 'owner': owner = None
    if fault == 'current': record = new.market_record
    if fault == 'running': RestoreTestRecord.objects.create(backup=old.market_record, owner=owner)
    if fault == 'lease': BackupLease.objects.filter(pk=1).update(active=True)
    if fault == 'stale': expected = '0' * 64
    with pytest.raises(m.MarketLifecycleError):
        m.retire_market_package(record, p, expected_current=expected, owner=owner)
    old.market_record.refresh_from_db()
    assert old.market_record.status == 'READY'
    assert (p / old.market_record.package_name / 'manifest.json').is_file()


@pytest.mark.parametrize('encrypted', [False, True])
def test_fix1_large_personal_capacity_refuses_before_bootstrap(history_env, tmp_path, fake_age, monkeypatch, encrypted):
    from pam.backup.models import BackupRecord, RestoreTestRecord
    from django.utils import timezone
    m = api()
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    audit = BackupRecord.objects.create(owner=e['owner'], status='FAILED')
    RestoreTestRecord.objects.create(backup=audit, owner=e['owner'], status='PASS',
        finished_at=timezone.now(), integrity={'synthetic_capacity_payload': 'x' * (5 * 1024 * 1024)})
    p, r = roots(tmp_path)
    result = pair(e, p, fake_age)
    before = m._root_size(p) + m._root_size(r)
    headroom = 4 * m.personal.MAX_MANIFEST_BYTES + 1
    if encrypted:
        headroom += 2 * sum((p / (record.pk.hex + '.age')).stat().st_size
            for record in (result.personal_record, result.market_record))
    limit = before + headroom
    monkeypatch.setattr(m.market, 'MAX_PRIVATE_BYTES', limit)
    from pam.backup.split_restore import _FreshDatabase
    bootstrap_calls = []
    real = _FreshDatabase.get_new_connection
    def connect(self, params):
        bootstrap_calls.append(params['database'])
        return real(self, params)
    monkeypatch.setattr(_FreshDatabase, 'get_new_connection', connect)
    identity = tmp_path / 'identity'
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    with pytest.raises(m.MarketLifecycleError):
        publish(m, result, p, r, e, 'large', **({'identity_path': identity} if encrypted else {}))
    actual = sum(f.stat().st_size for root in (p, r) for f in root.rglob('*') if f.is_file())
    print(json.dumps(dict(encrypted=encrypted, before=before, limit=limit, after=actual,
        bootstrap_calls=len(bootstrap_calls))))
    assert actual <= limit
    assert bootstrap_calls == []
    assert list(r.iterdir()) == []


@pytest.mark.parametrize('encrypted', [False, True])
def test_fix1_small_actual_package_fits_below_global_personal_max(history_env, tmp_path, fake_age, monkeypatch, encrypted):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    before = m._root_size(p) + m._root_size(r)
    limit = before + 96 * 1024 * 1024
    monkeypatch.setattr(m.market, 'MAX_PRIVATE_BYTES', limit)
    measurements, reservations = [], []
    def observe(*args):
        used = sum(f.stat().st_size for root in (p, r) for f in root.rglob('*') if f.is_file())
        measurements.append(used)
        assert used <= limit
    from pam.backup.split_restore import _FreshDatabase
    real = _FreshDatabase.get_new_connection
    def connect(self, params):
        raw = real(self, params)
        raw.set_trace_callback(observe)
        return raw
    monkeypatch.setattr(_FreshDatabase, 'get_new_connection', connect)
    # Observe real import/attachment SQL boundaries as well as the Django
    # bootstrap, and the decrypted tar's coexistence with extracted packages.
    class MeasuredConnection(sqlite3.Connection):
        def execute(self, *args, **kwargs):
            result = super().execute(*args, **kwargs)
            observe()
            return result
        def __exit__(self, *args):
            observe()
            result = super().__exit__(*args)
            observe()
            return result
    real_sqlite_connect = sqlite3.connect
    def measured_connect(*args, **kwargs):
        kwargs.setdefault('factory', MeasuredConnection)
        return real_sqlite_connect(*args, **kwargs)
    monkeypatch.setattr(sqlite3, 'connect', measured_connect)
    real_age = fake_age._age
    def measured_age(*args):
        result = real_age(*args)
        observe()
        return result
    monkeypatch.setattr(fake_age, '_age', measured_age)
    reserve = m._reserve_restore_peak
    def measured_reserve(*args, **kwargs):
        peak = reserve(*args, **kwargs)
        reservations.append(dict(plan=args[2], reserved_peak=peak))
        return peak
    monkeypatch.setattr(m, '_reserve_restore_peak', measured_reserve)
    monkeypatch.setattr(m, '_checkpoint', observe)
    identity = tmp_path / 'identity'
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    current = publish(m, result, p, r, e, 'small', **({'identity_path': identity} if encrypted else {}))
    assert m.verify_market_current(p, owner=e['owner']) == current
    observe()
    assert measurements and max(measurements) <= limit
    assert reservations and max(measurements) <= before + reservations[0]['reserved_peak']
    print(json.dumps(dict(encrypted=encrypted, before=before, limit=limit,
        observed_sql_and_transport_peak=max(measurements), reservation=reservations[0])))


def test_fix1_ready_retirement_intent_fences_next_publish_until_exact_completion(history_env, tmp_path, fake_age, monkeypatch):
    m = api()
    e = history_env
    p, r, a = setup(e, tmp_path, fake_age)
    ca = publish(m, a, p, r, e, 'a')
    b = pair(e, p, fake_age)
    cb = publish(m, b, p, r, e, 'b', ca['revision_sha256'])
    def crash(point):
        if point == 'retirement_intent': raise OSError('stop before durable RETIRING')
    monkeypatch.setattr(m, '_checkpoint', crash)
    with pytest.raises(OSError):
        m.retire_market_package(a.market_record, p, expected_current=cb['revision_sha256'], owner=e['owner'])
    monkeypatch.setattr(m, '_checkpoint', lambda point: None)
    a.market_record.refresh_from_db()
    assert a.market_record.status == 'READY'
    c = pair(e, p, fake_age)
    with pytest.raises(m.MarketLifecycleError, match='retirement'):
        publish(m, c, p, r, e, 'c', cb['revision_sha256'])
    assert not (r / 'c').exists()
    assert m.verify_market_current(p, owner=e['owner']) == cb
    m.retire_market_package(a.market_record, p, expected_current=cb['revision_sha256'], owner=e['owner'])
    a.market_record.refresh_from_db()
    assert a.market_record.status == 'RETIRED'
    cc = publish(m, c, p, r, e, 'c', cb['revision_sha256'])
    assert m.verify_market_current(p, owner=e['owner']) == cc


def test_fix1_sealed_publication_retry_reserves_only_unwritten_metadata(history_env, tmp_path, fake_age, monkeypatch):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    def crash(point):
        if point == 'publication_sealed': raise OSError('stop after complete native seal')
    monkeypatch.setattr(m, '_checkpoint', crash)
    with pytest.raises(OSError): publish(m, result, p, r, e, 'sealed')
    monkeypatch.setattr(m, '_checkpoint', lambda point: None)
    before = m._root_size(p) + m._root_size(r)
    monkeypatch.setattr(m.market, 'MAX_PRIVATE_BYTES', before + m.personal.MAX_MANIFEST_BYTES)
    def no_second_restore(*args, **kwargs):
        raise AssertionError('A complete native seal must not restore a second target.')
    monkeypatch.setattr(m, '_restore_split_backup_locked', no_second_restore)
    current = publish(m, result, p, r, e, 'sealed')
    assert m.verify_market_current(p, owner=e['owner']) == current


@pytest.mark.parametrize('boundary', ['publication_sealed', 'current_prepared', 'current_published',
    'retirement_intent', 'retiring', 'member_removed', 'retirement_complete_sealed', 'retired'])
def test_crash_boundaries_resume_without_losing_last_good(history_env, tmp_path, fake_age, monkeypatch, boundary):
    m = api()
    e = history_env
    p, r, old = setup(e, tmp_path, fake_age)
    first = publish(m, old, p, r, e, 'first')
    new = pair(e, p, fake_age)
    def crash(point):
        if point == boundary: raise OSError('injected crash boundary')
    if boundary.startswith('retir') or boundary == 'member_removed':
        second = publish(m, new, p, r, e, 'second', first['revision_sha256'])
        monkeypatch.setattr(m, '_checkpoint', crash)
        with pytest.raises(OSError):
            m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
        assert m.verify_market_current(p, owner=e['owner']) == second
        monkeypatch.setattr(m, '_checkpoint', lambda point: None)
        m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
        old.market_record.refresh_from_db()
        assert old.market_record.status == 'RETIRED'
    else:
        monkeypatch.setattr(m, '_checkpoint', crash)
        with pytest.raises(OSError): publish(m, new, p, r, e, 'second', first['revision_sha256'])
        assert m.verify_market_current(p, owner=e['owner'])['backup_id'] in (str(old.market_record.pk), str(new.market_record.pk))
        monkeypatch.setattr(m, '_checkpoint', lambda point: None)
        second = publish(m, new, p, r, e, 'second', first['revision_sha256'])
        assert m.verify_market_current(p, owner=e['owner']) == second
    assert (p / old.personal_record.package_name).is_dir()


def test_capacity_and_stale_cas_fail_before_restore_writes(history_env, tmp_path, fake_age, monkeypatch):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    with pytest.raises(m.MarketLifecycleError): publish(m, result, p, r, e, 'stale', '0' * 64)
    assert list(r.iterdir()) == []
    monkeypatch.setattr(m.market, 'MAX_PRIVATE_BYTES', 1)
    with pytest.raises(m.MarketLifecycleError): publish(m, result, p, r, e, 'capacity')
    assert list(r.iterdir()) == []


def test_idempotent_publish_rejects_target_or_verification_kind_drift(history_env, tmp_path, fake_age):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    first = publish(m, result, p, r, e, 'first')
    assert publish(m, result, p, r, e, 'first') == first
    from dataclasses import replace
    with pytest.raises(m.MarketLifecycleError):
        publish(m, replace(result, personal_hash='0' * 64), p, r, e, 'first')
    with pytest.raises(m.MarketLifecycleError): publish(m, result, p, r, e, 'unrelated')
    identity = tmp_path / 'unused-identity'
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    with pytest.raises(m.MarketLifecycleError):
        publish(m, result, p, r, e, 'first', identity_path=identity)
    assert identity.exists()  # Rejected CAS must not consume an unattempted import.


@pytest.mark.parametrize('fault', ['plaintext_instead', 'wrong_encrypted_target'])
def test_encrypted_claim_requires_linked_native_final_attachment(history_env, tmp_path, fake_age, monkeypatch, fault):
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    identity = tmp_path / 'identity'
    identity.write_bytes(b'OFFLINE-TEST-IDENTITY')
    identity.chmod(0o600)
    real = m._restore_encrypted_split_locked
    def changed(result, packages, restores, target, identity, **kwargs):
        if fault == 'plaintext_instead':
            return m._restore_split_backup_locked(result, packages, restores, target, owner=kwargs['owner'])
        receipt = real(result, packages, restores, target, identity, **kwargs)
        receipt.record.integrity['encrypted_restore']['target'] = str(restores / 'unrelated')
        receipt.record.save(update_fields=['integrity'])
        return receipt
    monkeypatch.setattr(m, '_restore_encrypted_split_locked', changed)
    with pytest.raises(m.MarketLifecycleError):
        publish(m, result, p, r, e, 'both', identity_path=identity)
    assert not (p / '.market-current' / 'current.json').exists()
    assert identity.exists()


@pytest.mark.parametrize('fault', ['changed_preimage', 'changed_snapshot', 'unlink_io'])
def test_retirement_failure_preserves_current_and_remaining_evidence(history_env, tmp_path, fake_age, monkeypatch, fault):
    m = api()
    e = history_env
    p, r, old = setup(e, tmp_path, fake_age)
    first = publish(m, old, p, r, e, 'first')
    new = pair(e, p, fake_age)
    second = publish(m, new, p, r, e, 'second', first['revision_sha256'])
    if fault in ('changed_preimage', 'changed_snapshot'):
        def stop(point):
            if point == 'retiring': raise OSError('stop after durable RETIRING')
        monkeypatch.setattr(m, '_checkpoint', stop)
        with pytest.raises(OSError):
            m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
        monkeypatch.setattr(m, '_checkpoint', lambda point: None)
        if fault == 'changed_preimage':
            (p / old.market_record.package_name / 'manifest.json').write_bytes(b'changed')
        else:
            from datetime import timedelta
            old.market_record.snapshot_at += timedelta(seconds=1)
            old.market_record.save(update_fields=['snapshot_at'])
    else:
        from pathlib import Path
        unlink = Path.unlink
        def fail(path, *args, **kwargs):
            if path == p / (old.market_record.pk.hex + '.age'): raise OSError('injected unlink failure')
            return unlink(path, *args, **kwargs)
        monkeypatch.setattr(Path, 'unlink', fail)
    with pytest.raises((m.MarketLifecycleError, OSError)):
        m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
    old.market_record.refresh_from_db()
    assert old.market_record.status == 'RETIRING'
    assert (p / old.market_record.package_name / 'market.json').exists()
    assert (p / old.personal_record.package_name).is_dir()
    assert m.verify_market_current(p, owner=e['owner']) == second


def test_journal_and_current_target_are_closed_and_result_snapshot_is_not_caller_authority(history_env, tmp_path, fake_age):
    from dataclasses import replace
    m = api()
    e = history_env
    p, r, result = setup(e, tmp_path, fake_age)
    with pytest.raises(m.MarketLifecycleError):
        publish(m, replace(result, source_snapshot_sha256='0' * 64), p, r, e, 'wrong')
    first = publish(m, result, p, r, e, 'first')
    # Unknown and duplicate fields are rejected even if semantically redundant.
    pointer = p / '.market-current' / 'current.json'
    original = pointer.read_bytes()
    for bad in [json.dumps({'revision_sha256': first['revision_sha256'], 'approved': True}).encode(),
            ('{"revision_sha256":"' + first['revision_sha256'] + '","revision_sha256":"' + first['revision_sha256'] + '"}').encode()]:
        pointer.write_bytes(bad)
        with pytest.raises(m.MarketLifecycleError): m.verify_market_current(p, owner=e['owner'])
        pointer.write_bytes(original)
    unknown = p / '.market-current' / 'unknown.json'
    unknown.write_bytes(b'{}')
    with pytest.raises(m.MarketLifecycleError): m.verify_market_current(p, owner=e['owner'])
    unknown.unlink()
    descriptor = p / (result.market_record.pk.hex + '.age.json')
    saved = descriptor.read_bytes()
    descriptor.write_bytes(saved + b' ')
    with pytest.raises(m.MarketLifecycleError): m.verify_market_current(p, owner=e['owner'])
    descriptor.write_bytes(saved)
    (r / 'first' / 'RESTORE_DISABLED.json').write_bytes(b'{}')
    with pytest.raises(m.MarketLifecycleError): m.verify_market_current(p, owner=e['owner'])


def test_restored_execution_fence_blocks_publication_and_retirement_before_mutation(history_env, tmp_path, fake_age):
    from django.db import connection
    from pam.backup.models import BackupRecord
    m = api()
    e = history_env
    p, r, old = setup(e, tmp_path, fake_age)
    first = publish(m, old, p, r, e, 'first')
    new = pair(e, p, fake_age)
    second = publish(m, new, p, r, e, 'second', first['revision_sha256'])
    # Presence alone is a fence, including malformed/unreadable marker content.
    marker = e['db'].parent / 'RESTORE_DISABLED.json'
    marker.write_bytes(b'{}')
    try:
        with pytest.raises(m.MarketLifecycleError, match='disabled'):
            publish(m, new, p, r, e, 'second', first['revision_sha256'])
        with pytest.raises(m.MarketLifecycleError, match='disabled'):
            m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
    finally:
        marker.unlink()
    original = connection.settings_dict['NAME']
    connection.close()
    connection.settings_dict['NAME'] = str(r / 'second' / 'database.sqlite3')
    try:
        before = list(BackupRecord.objects.order_by('pk').values())
        with pytest.raises(m.MarketLifecycleError, match='disabled'):
            publish(m, new, p, r, e, 'second', first['revision_sha256'])
        with pytest.raises(m.MarketLifecycleError, match='disabled'):
            m.retire_market_package(old.market_record, p, expected_current=second['revision_sha256'], owner=e['owner'])
        assert list(BackupRecord.objects.order_by('pk').values()) == before
    finally:
        connection.close()
        connection.settings_dict['NAME'] = original
    assert m.verify_market_current(p, owner=e['owner']) == second
    old.market_record.refresh_from_db()
    assert old.market_record.status == 'READY'
