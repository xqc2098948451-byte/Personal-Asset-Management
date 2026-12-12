import io
from datetime import date
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from uuid import uuid4

import pytest


def test_private_archive_rejects_authentication_and_shared_tables():
    from pam.backup import managed_private as backup
    from pam.backup.restore import RestoreInvalid

    payload = backup.private_payload(42, backup.empty_tables())
    for extra_table in ('auth_user', 'django_session', 'managed_accounts_managedaccount', 'market_observation'):
        changed = dict(payload, tables={**payload['tables'], extra_table: {'columns': [], 'rows': []}})
        with pytest.raises(RestoreInvalid, match='table allowlist'):
            backup.validate_private_payload(changed, expected_user_id=42)


def test_daily_snapshot_private_archive_round_trip():
    from pam.backup import managed_private as backup
    from pam.backup.restore import RestoreInvalid

    tables = backup.empty_tables()
    daily = tables['history_dailyassetsnapshot']
    daily['rows'] = [[1, 42, '2026-01-01', '1000.001', None, None, None, None, None, None, '2026-01-01 01:00:00']]
    payload = json.loads(json.dumps(backup.private_payload(42, tables)))
    assert backup.validate_private_payload(payload, expected_user_id=42) == [
        ('history_dailyassetsnapshot', dict(zip(daily['columns'], daily['rows'][0], strict=True)))]
    daily['rows'][0][1] = 43
    with pytest.raises(RestoreInvalid, match='account ownership'):
        backup.private_payload(42, tables)
    del tables['history_dailyassetsnapshot']
    with pytest.raises(RestoreInvalid, match='daily_asset_snapshots'):
        backup.private_payload(42, tables)
    payload['tables'].pop('history_dailyassetsnapshot')
    with pytest.raises(RestoreInvalid, match='daily_asset_snapshots'):
        backup.validate_private_payload(payload, expected_user_id=42)
    assert payload.pop('capabilities') == {'daily_asset_snapshots': True}
    with pytest.warns(RuntimeWarning, match='historical asset peaks'):
        assert backup.validate_private_payload(payload, expected_user_id=42) == []


def test_managed_import_restores_zero_balance_before_archive_confirmation():
    from pam.backup import managed_private as backup

    tables = backup.empty_tables()

    def add(table, **values):
        entry = tables[table]
        entry['rows'].append([values.get(column) for column in entry['columns']])

    add('accounts_cashposition', id='cash', owner_id=42)
    add('accounts_accountconfirmation', id='open', owner_id=42, published_generation=1)
    add('accounts_accountconfirmation', id='close', owner_id=42, published_generation=2)
    add('accounts_cashpositionrevision', revision_id='first', position_id='cash', confirmation_id='open',
        operation='CREATE', amount_minor=0)
    add('accounts_cashpositionrevision', revision_id='last', previous_revision_id='first', position_id='cash',
        confirmation_id='close', operation='ARCHIVE', amount_minor=0)
    order = backup._import_order(tables, 42)
    ids = [row.get('revision_id', row.get('id')) for _, row in order]
    assert ids.index('first') < ids.index('close') < ids.index('last')


def test_private_archive_accepts_pre_settlement_cashflow_columns():
    from pam.backup import managed_private as backup
    from pam.backup import split_contract

    tables = backup.empty_tables()
    tables['accounts_cashflowevent'] = dict(columns=list(split_contract.LEGACY_CASHFLOW_COLUMNS),
        rows=[[uuid4().hex, 42, 'BASELINE', '2026-11-20', 10000, None, None, None, None, None,
            'legacy-baseline', '2' * 64, 1, '2026-11-20 00:00:00']])
    payload = backup.private_payload(42, tables)
    assert backup.validate_private_payload(payload, expected_user_id=42)[0][1]['kind'] == 'BASELINE'


def test_private_archive_rejects_mismatched_subject_and_foreign_owner():
    from pam.backup import managed_private as backup
    from pam.backup.restore import RestoreInvalid

    payload = backup.private_payload(42, backup.empty_tables())
    with pytest.raises(RestoreInvalid, match='account binding'):
        backup.validate_private_payload(payload, expected_user_id=43)

    payload['tables']['accounts_cashposition']['rows'] = [
        [uuid4().hex, 43, 'BANK', '2026-11-25 00:00:00'],
    ]
    with pytest.raises(RestoreInvalid, match='account ownership'):
        backup.validate_private_payload(payload, expected_user_id=42)


def test_private_archive_rejects_a_reference_to_another_accounts_revision():
    from pam.backup import managed_private as backup
    from pam.backup.restore import RestoreInvalid

    tables = backup.empty_tables()
    tables['history_historicalevidencerelease']['rows'] = [
        [uuid4().hex, uuid4().hex, 'synthetic release', '2026-11-25 00:00:00'],
    ]
    with pytest.raises(RestoreInvalid, match='reference closure'):
        backup.private_payload(42, tables)


def test_private_restore_requires_a_dedicated_postgresql_target(settings, tmp_path):
    from pam.backup import managed_private as backup
    from pam.backup.restore import RestoreInvalid

    settings.PAM_MANAGED_ACCOUNTS = True
    settings.PAM_MANAGED_RESTORE_DATABASE = 'pam_formal_candidate_restore_one'
    with pytest.raises(RestoreInvalid, match='isolated PostgreSQL'):
        backup.restore_private_backup(
            Path(tmp_path) / 'nonexistent.age', identity_path=Path(tmp_path) / 'nonexistent.key',
            expected_user_id=42, username='synthetic-restore', password='synthetic test passphrase 498!',
            database_name=settings.PAM_MANAGED_RESTORE_DATABASE, ciphertext_sha256='a' * 64,
        )


def test_formal_database_refuses_legacy_unscoped_publication(settings, tmp_path):
    from pam.backup.package import BackupInvalid, _require_backup_publication_allowed

    settings.PAM_MANAGED_ACCOUNTS = True
    with pytest.raises(BackupInvalid, match='formal accounts'):
        _require_backup_publication_allowed(tmp_path / 'source.sqlite3')


def test_shared_market_scope_excludes_account_retention_and_runtime_state():
    from pam.backup.managed_shared import MARKET_TABLES

    assert {'market_observation', 'market_rawbody', 'market_bondquoteside'} <= MARKET_TABLES.keys()
    assert not {'market_retentionpin', 'market_activescope', 'market_protectionowner',
                'market_pinrelease', 'market_rawbodywriteintent', 'market_bondenrichmentrequest'} & MARKET_TABLES.keys()
    assert all(table.startswith('market_') for table in MARKET_TABLES)


def _formal_post(client, route, body, *, key=None):
    token = client.get('/auth/csrf/', secure=True).json()['csrfToken']
    headers = {'HTTP_IDEMPOTENCY_KEY': key} if key else {}
    return client.post(route, body, secure=True, content_type='application/json', HTTP_ORIGIN='https://localhost',
                       HTTP_X_CSRFTOKEN=token, **headers)


_SOURCE_PASSWORD = 'Synthetic original investor password 781!'
_RESTORED_PASSWORD = 'Synthetic restored investor credential 615!'


def _formal_login(name, password, expected=200):
    from django.test import Client

    client = Client(enforce_csrf_checks=True, HTTP_HOST='localhost')
    response = _formal_post(client, '/auth/login/', {'username': name, 'password': password})
    assert response.status_code == expected, response.status_code
    if expected == 200:
        client.defaults['HTTP_X_PAM_ACCOUNT_ID'] = str(client.get('/auth/session/', secure=True).json()['account_id'])
    return client


def _formal_book(client, candidate, key):
    from pam.core.transactions import read_generation
    from tests.account_fixtures import commit_body

    preview = _formal_post(client, '/api/v1/manual-confirmations/preview/',
                           {'candidate': candidate, 'base_revisions': {}, 'base_generation': read_generation()})
    assert preview.status_code == 200, preview.content
    commit = _formal_post(client, '/api/v1/manual-confirmations/commit/', commit_body(preview.json()['data']), key=key)
    assert commit.status_code == 201, commit.content


def _formal_strategy(client):
    from tests.strategy_fixtures import changed_candidate

    route = '/api/v1/strategies/'
    current = client.get(route + 'current/', secure=True).json()
    preview = _formal_post(client, route + 'preview/', {'candidate': changed_candidate(),
        'base_version': current['strategy_version_id'], 'base_generation': current['data_generation']})
    assert preview.status_code == 200, preview.content
    body = {key: preview.json()['data'][key] for key in
            ('candidate', 'base_version', 'base_generation', 'preview_id', 'content_hash', 'challenge')}
    committed = _formal_post(client, route, body, key='synthetic-strategy')
    assert committed.status_code == 201, committed.content
    return committed.json()['data']['id']


def _formal_calculate(user_id):
    from django.utils.timezone import now
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate, publish
    from pam.jobs.formal_inputs import managed_input_config
    from pam.market.retention import OwnerRegistry

    owners = OwnerRegistry()
    capture = capture_inputs(owners=owners, **managed_input_config(user_id, at=now()))
    return publish(calculate(capture), owners=owners)


def _native_source(package_root, identity_path, age_executable):
    from django.contrib.auth import get_user_model
    from django.test import Client
    from django.utils.timezone import now
    from pam.authentication.managed_accounts import open_account
    from pam.backup.managed_private import _decrypt, create_private_backup
    from pam.backup.managed_shared import (
        MANAGED_IDENTITY,
        SHARED_MARKET,
        create_identity_backup,
        create_shared_market_backup,
    )
    from pam.accounts.cashflow import record_cashflow
    from pam.core.transactions import read_generation, run_short_write
    from pam.history.models import DailyAssetSnapshot
    from pam.history.snapshots import capture_snapshot
    from pam.managed_accounts.models import ManagedAccount
    from pam.market.evidence import BodyStore
    from pam.market.models import RawBody
    from pam.market.retention import OwnerRegistry
    from tests.account_fixtures import candidate as fund_candidate
    from tests.cash_fixtures import candidate as cash_candidate
    from tests.database.test_cashflow_book import command

    assert not get_user_model().objects.exists(), 'Use a newly initialized synthetic database.'
    users = get_user_model().objects
    admin = users.create_user(username='synthetic-open-admin', password=_SOURCE_PASSWORD)
    ManagedAccount.objects.create(user=admin, role='ACCOUNT_ADMIN', state='ACTIVE', activated_at=now())
    pending = open_account(admin, 'synthetic-pending-account')
    age = Path(age_executable)
    keygen = age.with_name('age-keygen' + age.suffix)
    subprocess.run([keygen, '-o', identity_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    recipient = subprocess.check_output([keygen, '-y', identity_path], text=True).strip()
    Path(identity_path).chmod(0o600)
    results = []
    for number, cash, fund in ((1, '125.49', 'SYNTH-1'), (2, '257.63', 'SYNTH-2')):
        name = f'synthetic-investor-{number}'
        opened = open_account(admin, name)
        user_id = opened['account']['id']
        response = _formal_post(Client(enforce_csrf_checks=True, HTTP_HOST='localhost'), '/auth/activate/',
                                {'token': opened['token'], 'password': _SOURCE_PASSWORD})
        assert response.status_code == 200
        client = _formal_login(name, _SOURCE_PASSWORD)
        _formal_book(client, cash_candidate(amount=cash), 'synthetic-cash')
        record_cashflow(owner=users.get(pk=user_id), value=command(amount=cash, generation=read_generation(),
            key=f'synthetic-baseline-{number}', as_of_date='2026-09-30'))
        _formal_book(client, dict(fund_candidate(code=fund), funding_source={'kind': 'HISTORICAL'}), 'synthetic-fund')
        strategy = _formal_strategy(client)
        run = _formal_calculate(user_id)
        DailyAssetSnapshot.objects.create(owner_id=user_id, business_date=date(2025, 1, 1), total_assets=cash)
        history = capture_snapshot(owner_id=user_id, period='2026-09', owners=OwnerRegistry()).snapshot
        results.append({'user_id': user_id, 'name': name, 'cash': cash, 'fund': fund, 'run_id': str(run.run_id),
                        'strategy_id': strategy, 'history_id': str(history.pk)})
    for row in results:
        package = create_private_backup(row['user_id'], package_root, recipient, age_executable=age)
        data = _decrypt(package.path, identity_path, package.ciphertext_sha256, age)
        plaintext = json.dumps(data)
        other = next(item for item in results if item['user_id'] != row['user_id'])
        assert other['fund'] not in plaintext and other['name'] not in plaintext
        assert pending['token'] not in plaintext
        assert row['name'] not in plaintext and 'argon2' not in plaintext
        assert row['fund'] in plaintext and row['cash'].replace('.', '') in plaintext
        row.update(ciphertext=str(package.path), digest=package.ciphertext_sha256)
    identity_root = Path(package_root).parent / 'account-control'
    identity_root.mkdir(mode=0o700)
    identity_archive = create_identity_backup(identity_root, recipient, age_executable=age)
    account_data = _decrypt(identity_archive.path, identity_path, identity_archive.ciphertext_sha256, age)
    assert account_data['format'] == MANAGED_IDENTITY
    assert {row['username'] for row in account_data['accounts']} == {
        'synthetic-open-admin', 'synthetic-pending-account', 'synthetic-investor-1', 'synthetic-investor-2'}
    assert all(set(row) == {'user_id', 'username', 'role', 'state', 'created_at', 'activated_at'}
               for row in account_data['accounts'])
    account_plaintext = json.dumps(account_data)
    assert pending['token'] not in account_plaintext and 'SYNTH-1' not in account_plaintext
    assert 'argon2' not in account_plaintext and 'activation_digest' not in account_plaintext
    market_root = Path(package_root).parent / 'shared-market'
    market_root.mkdir(mode=0o700)
    body_root = Path(package_root).parent / 'sources'
    store = BodyStore(body_root)
    body = b'Synthetic public market evidence'
    identity = store.write(body)
    run_short_write(lambda: RawBody.objects.create(content_hash=identity, size=len(body)))
    market_archive = create_shared_market_backup(store, market_root, recipient, age_executable=age)
    market_tar = subprocess.check_output([age, '-d', '-i', identity_path, market_archive.path], stderr=subprocess.DEVNULL)
    with tarfile.open(fileobj=io.BytesIO(market_tar), mode='r:') as archive:
        evidence = f'bodies/{identity[:2]}/{identity}'
        assert archive.getnames() == ['market.json', evidence]
        assert archive.extractfile(evidence).read() == body
        shared = json.load(archive.extractfile('market.json'))
        assert shared['format'] == SHARED_MARKET
        assert 'market_retentionpin' not in shared['tables'] and 'auth_user' not in shared['tables']
        assert b'synthetic-investor-' not in market_tar
    print(json.dumps(results))


def _native_target(package_path, identity, age_executable, database_name):
    from unittest.mock import patch

    from django.contrib.auth import get_user_model
    from django.contrib.sessions.models import Session
    from django.core.management import call_command
    from django.utils.timezone import now
    from pam.accounts.models import CashPositionRevision, DCAPlan
    from pam.authentication.models import LoginAttempt
    from pam.backup.managed_private import restore_private_backup
    from pam.backup.restore import RestoreInvalid
    from pam.history.models import DailyAssetSnapshot, MonthlySnapshot
    from pam.history.snapshots import validate_snapshot_integrity
    from pam.managed_accounts.models import ManagedAccount, ManagedAccountEvent

    package = json.loads(package_path)
    assert not get_user_model().objects.exists(), 'Use a newly initialized synthetic restore database.'
    Session.objects.create(session_key='syntheticsourcestalesession', session_data='synthetic', expire_date=now())
    LoginAttempt.objects.create(dimension='ip', identifier='192.0.2.1', failures=1, last_attempt_at=now())
    restore_kwargs = {'identity_path': identity, 'expected_user_id': package['user_id'],
        'username': package['name'], 'password': _RESTORED_PASSWORD, 'database_name': database_name,
        'ciphertext_sha256': package['digest'], 'age_executable': age_executable}
    with pytest.raises(RestoreInvalid, match='account binding'):
        restore_private_backup(package['ciphertext'], **dict(restore_kwargs, expected_user_id=1))
    with pytest.raises(RestoreInvalid, match='ciphertext'):
        restore_private_backup(package['ciphertext'], **dict(restore_kwargs, ciphertext_sha256='0' * 64))
    assert not get_user_model().objects.exists()
    receipt = io.StringIO()
    with patch('getpass.getpass', return_value=_RESTORED_PASSWORD):
        call_command('restore_managed_account', user_id=package['user_id'], username=package['name'],
                     database_name=database_name, ciphertext=package['ciphertext'],
                     ciphertext_sha256=package['digest'], identity_file=identity, age_executable=age_executable,
                     stdout=receipt)
    assert json.loads(receipt.getvalue())['user_id'] == package['user_id']
    assert not Session.objects.exists() and not LoginAttempt.objects.exists()
    with pytest.raises(RestoreInvalid, match='no account data'):
        restore_private_backup(package['ciphertext'], **restore_kwargs)
    account = ManagedAccount.objects.get()
    assert account.pk == package['user_id'] and account.role == 'INVESTOR' and account.state == 'ACTIVE'
    assert account.activation_digest is None and account.activation_expires_at is None
    assert ManagedAccountEvent.objects.get(account_id=account.pk).action == 'RESTORE_CANDIDATE'
    assert CashPositionRevision.objects.get().amount_minor == int(package['cash'].replace('.', ''))
    assert DCAPlan.objects.get().fund.fund_code == package['fund']
    _formal_login(package['name'], _SOURCE_PASSWORD, expected=403)
    client = _formal_login(package['name'], _RESTORED_PASSWORD)
    strategy = client.get('/api/v1/strategies/current/', secure=True).json()['strategy_version_id']
    assert strategy == package['strategy_id']
    assert DailyAssetSnapshot.objects.get(owner_id=account.pk, business_date=date(2025, 1, 1)).total_assets == package['cash']
    history = MonthlySnapshot.objects.get(owner_id=account.pk, pk=package['history_id'])
    assert validate_snapshot_integrity(history, owner_id=account.pk)
    response = client.get('/api/v1/cash/', secure=True)
    assert response.status_code == 200 and response.json()['run_id'] == package['run_id'], response.content
    assert _formal_calculate(package['user_id']).run_id is not None


def test_two_real_age_packages_restore_into_separate_postgresql_candidates(tmp_path):
    source = os.environ.get('PAM_TEST_MANAGED_BACKUP_SOURCE')
    targets = [os.environ.get(f'PAM_TEST_MANAGED_BACKUP_TARGET_{index}') for index in (1, 2)]
    age = os.environ.get('PAM_TEST_AGE_BIN')
    if not source or not all(targets) or not age:
        pytest.skip('Requires three separately initialized synthetic formal PostgreSQL databases and age.')
    assert source.startswith('pam_formal_backup_')
    assert all(target.startswith('pam_formal_restore_backup_') for target in targets)
    assert len({source, *targets}) == 3
    package_root = tmp_path / 'packages'
    package_root.mkdir(mode=0o700)
    identity = tmp_path / 'synthetic-key.txt'
    environment = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'pam.config.formal', 'PAM_ENVIRONMENT': 'formal',
        'PAM_FORMAL_ORIGIN': 'https://localhost', 'PAM_FORMAL_PG_DATABASE': source,
        'PAM_SECRET_KEY': 'synthetic-formal-backup-test-secret-not-valid-for-deployment'}
    environment.pop('PAM_MANAGED_RESTORE_DATABASE', None)
    prelude = 'import django; django.setup(); from tests.backup.test_managed_private_backup import '
    source_run = subprocess.run([sys.executable, '-c', prelude + f'_native_source; _native_source({str(package_root)!r},'
        f' {str(identity)!r}, {age!r})'], env=environment, text=True, capture_output=True, timeout=90, check=False)
    assert source_run.returncode == 0, source_run.stderr
    packages = json.loads(source_run.stdout.splitlines()[-1])
    assert len(list(package_root.iterdir())) == 2
    for target, package in zip(targets, packages, strict=True):
        target_environment = {**environment, 'PAM_FORMAL_PG_DATABASE': target, 'PAM_MANAGED_RESTORE_DATABASE': target,
            'PAM_SECRET_KEY': 'synthetic-target-backup-test-secret-not-valid-for-deployment'}
        if restore_operator := os.environ.get('PAM_TEST_MANAGED_BACKUP_RESTORE_USER'):
            target_environment['PAM_FORMAL_PG_USER'] = restore_operator
            target_environment['PAM_FORMAL_PG_PASSWORD'] = os.environ['PAM_TEST_MANAGED_BACKUP_RESTORE_PASSWORD']
        target_run = subprocess.run([sys.executable, '-c', prelude + f'_native_target; _native_target({json.dumps(package)!r},'
            f' {str(identity)!r}, {age!r}, {target!r})'], env=target_environment, text=True, capture_output=True,
            timeout=90, check=False)
        assert target_run.returncode == 0, target_run.stderr
