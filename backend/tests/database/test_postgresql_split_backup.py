"""Targeted PostgreSQL split-backup rehearsal using an isolated database."""
from contextlib import closing
from datetime import datetime, timezone
import os
import sqlite3
from uuid import uuid4

import pytest


def test_postgresql_projection_preserves_sqlite_scalar_contract():
    from uuid import UUID

    from pam.backup.postgresql_split import sqlite_scalar

    assert sqlite_scalar(UUID('12345678-1234-1234-1234-1234567890ab')) == '123456781234123412341234567890ab'
    assert sqlite_scalar(datetime(2026, 11, 13, 9, 30, tzinfo=timezone.utc)) == '2026-11-13 09:30:00'
    assert type(sqlite_scalar(True)) is int and sqlite_scalar(True) == 1
    assert sqlite_scalar('{"k": 1.00000000000000001}') == '{"k": 1.00000000000000001}'


def test_postgresql_repeatable_read_view_with_native_rows(django_db_blocker):
    if not os.environ.get('PAM_TEST_POSTGRESQL_SPLIT_DB'):
        pytest.skip('An isolated PostgreSQL split rehearsal database is required')
    import psycopg
    from django.db import connection

    from pam.backup.postgresql_split import postgresql_snapshot

    name = os.environ['PAM_TEST_POSTGRESQL_SPLIT_DB']
    assert name.startswith('pam_rehearsal_split_')
    with django_db_blocker.unblock():
        connection.close()
        assert connection.vendor == 'postgresql' and connection.settings_dict['NAME'] == name
        with postgresql_snapshot(connection) as (source, _):
            with psycopg.connect(**connection.get_connection_params()) as writer:
                username = 'split-concurrent-' + uuid4().hex
                writer.execute('INSERT INTO auth_user (username,password,is_superuser,first_name,last_name,email,is_staff,is_active,date_joined) '
                               "VALUES (%s,'',false,'','','',false,true,now())", [username])
            try:
                assert username not in {row[0] for row in source.table_rows('auth_user', ('username',), 1000)}
            finally:
                with psycopg.connect(**connection.get_connection_params()) as writer:
                    writer.execute('DELETE FROM auth_user WHERE username=%s', [username])


def test_postgresql_split_restores_in_a_disabled_target(django_db_blocker, tmp_path):
    body_root = os.environ.get('PAM_TEST_POSTGRESQL_SPLIT_BODIES')
    if not body_root or not os.environ.get('PAM_TEST_POSTGRESQL_SPLIT_DB'):
        pytest.skip('An isolated PostgreSQL split fixture and its raw body store are required')
    from pathlib import Path
    import json
    import re
    import subprocess

    from django.contrib.auth import get_user_model
    from django.db import connection

    from pam.backup.split_market import _capacity_check, create_split_backup, restore_split_backup
    from pam.backup.retirement import publish_verified_market_current
    from pam.backup.split_encryption import encrypt_split_package, restore_encrypted_personal, restore_encrypted_split
    from pam.backup.trial import TrialBackupError
    from pam.market.evidence import BodyStore

    name = os.environ['PAM_TEST_POSTGRESQL_SPLIT_DB']
    assert name.startswith('pam_rehearsal_split_')
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    with django_db_blocker.unblock():
        assert connection.vendor == 'postgresql' and connection.settings_dict['NAME'] == name
        owner = get_user_model().objects.get(username='owner')
        store = BodyStore(Path(body_root))
        checks = []

        def record(size):
            checks.append(size)

        token = _capacity_check.set(record)
        try:
            result = create_split_backup(store, packages, owner=owner, check_daily_peak=True)
        finally:
            _capacity_check.reset(token)
        assert len(checks) == 3 and checks[1] > checks[2] > 0
        separate = tmp_path / 'low-headroom'
        separate.mkdir(mode=0o700)
        allowed = checks[1] - 1

        def limited(size):
            if size > allowed:
                raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')

        token = _capacity_check.set(limited)
        try:
            with pytest.raises(TrialBackupError, match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
                create_split_backup(store, separate, owner=owner, check_daily_peak=True)
        finally:
            _capacity_check.reset(token)
        assert not list(separate.iterdir())
        for record in (result.personal_record, result.market_record):
            manifest = json.loads((packages / record.package_name / 'manifest.json').read_bytes())
            assert manifest['source_backend'] == 'postgresql'
        age = os.environ.get('PAM_TEST_POSTGRESQL_SPLIT_AGE')
        if age:
            age = Path(age)
            key = tmp_path / 'identity.txt'
            keygen = age.with_name('age-keygen' + age.suffix)
            key_receipt = subprocess.run([keygen, '-o', key], check=True, capture_output=True, text=True)
            key.chmod(0o600)
            recipient = re.search(r'age1[023456789acdefghjklmnpqrstuvwxyz]{58}', key_receipt.stderr)[0]
            encrypt_split_package(result.personal_record, packages, recipient, age_executable=age)
            encrypt_split_package(result.market_record, packages, recipient, personal_record=result.personal_record, age_executable=age)
            current = publish_verified_market_current(result, packages, restores, 'current', owner=owner, age_executable=age)
            assert current['verification_kind'] == 'PLAINTEXT_COMBINED'
            only = restore_encrypted_personal(result.personal_record, packages, restores, 'personal-only', key, owner=owner, age_executable=age)
            assert only.status == 'PASS' and only.integrity['market_state'] == 'MISSING'
            receipt = restore_encrypted_split(result, packages, restores, 'combined', key, owner=owner, age_executable=age)
            key.unlink()
        else:
            receipt = restore_split_backup(result, packages, restores, 'combined', owner=owner)
        assert receipt.status == 'PASS'
        assert (receipt.target / 'RESTORE_DISABLED.json').is_file()
        with closing(sqlite3.connect(receipt.target / 'database.sqlite3')) as restored:
            assert restored.execute('PRAGMA integrity_check').fetchone() == ('ok',)
            assert restored.execute('PRAGMA foreign_key_check').fetchone() is None
            assert restored.execute('SELECT username FROM auth_user').fetchall() == [('owner',)]
            assert restored.execute('SELECT COUNT(*) FROM accounts_cashpositionrevision').fetchone() == (1,)
            assert restored.execute('SELECT COUNT(*) FROM history_monthlysnapshot').fetchone() == (1,)
            assert restored.execute('SELECT COUNT(*) FROM market_observation').fetchone() == (1,)
            assert restored.execute('SELECT COUNT(*) FROM jobs_jobdefinition WHERE enabled=1').fetchone() == (0,)
        assert any(path.is_file() for path in (receipt.target / 'bodies').rglob('*'))
