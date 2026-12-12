"""PERSONAL is an exact personal projection, never a renamed full database."""
from datetime import date, datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

import pytest

from tests.history.helpers import env, market_template, history_env, cash, historical_run, snapshot
from tests.history.test_amendments import fact_preview
from tests.history.test_reports import report, append_strategy


def api():
    assert importlib.util.find_spec('pam.backup.split_export') is not None, 'PERSONAL export feature missing'
    from pam.backup.split_export import create_personal_backup
    return create_personal_backup


@pytest.fixture
def personal_env(history_env):
    """Real accepted events: archive/carry, old strategy, six months and corrections."""
    from django.contrib.sessions.models import Session
    from pam.accounts.models import AccountConfirmation, FundInstrument, Holding, HoldingRevision
    from pam.core.transactions import bump_generation, run_short_write
    from pam.history.amendments import (commit_snapshot_amendment, preview_report_amendment,
        commit_report_amendment)
    from pam.jobs.models import JobDefinition, SchedulerLease, SchedulerHeartbeat
    from tests.collector.test_retention_foundation import add

    e = history_env
    e['cash_revision'] = cash(e)
    historical_run(e)
    original = snapshot(e).snapshot
    proposal = fact_preview(e, original)
    amendment = commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    append_strategy(e, datetime(2026, 11, 1, tzinfo=timezone.utc))
    for period, when in [('2026-11', (2026, 12)), ('2026-12', (2027, 1)),
            ('2027-01', (2027, 2)), ('2027-02', (2027, 3)), ('2027-03', (2027, 4))]:
        snapshot(e, period=period, clock=lambda w=when: datetime(*w, 6, tzinfo=timezone.utc))
    historical_report = report(e, report_start_period='2026-10', report_end_period='2027-03').report
    preview = preview_report_amendment(owner_id=e['owner'].pk, report_id=historical_report.pk,
        snapshot_amendment_ids=(amendment.pk,), reason='Derived explicit correction')
    report_amendment = commit_report_amendment(preview, owner_id=e['owner'].pk, token=preview.token)

    def accepted():
        instrument = FundInstrument.objects.create(fund_code='SPLIT001')
        holding = Holding.objects.create(owner=e['owner'], fund=instrument, module='equity', bucket='sp500')
        previous = None
        parent = next(c for c in e['confirmations'] if c.module == 'equity')
        for month, operation, purpose, carried in [(11, 'CREATE', 'MANUAL_CONFIRMATION_V1', True),
                (12, 'ARCHIVE', 'HOLDING_ARCHIVE_V1', False)]:
            when = datetime(2026, month, 20, tzinfo=timezone.utc)
            confirmation = AccountConfirmation.objects.create(owner=e['owner'], module='equity',
                period=f'2026-{month:02d}', as_of_date=date(2026, month, 20), confirmed_at=when,
                source_kind='USER_CARRY_FORWARD_CONFIRMATION' if carried else 'USER_MANUAL',
                carry_from=parent if carried else None, content_hash='3'*64, preview_id=uuid4(),
                idempotency_key=str(uuid4()), request_hash='4'*64, published_generation=bump_generation(),
                purpose=purpose)
            previous = HoldingRevision.objects.create(holding=holding, confirmation=confirmation,
                logical_entity_type='holding', logical_entity_id=holding.pk, previous_revision=previous,
                created_at=when, as_of_date=confirmation.as_of_date, source_timezone='Asia/Shanghai',
                units_scaled=1000000, total_cost_minor=12345, pending_kind='NONE', conflict_status='CLEAR',
                operation=operation)
        holding.archived_at = when
        holding.save(update_fields=['archived_at'])
        return holding
    e['archived'] = run_short_write(accepted)
    Session.objects.create(session_key='synthetic-personal-session', session_data='synthetic',
        expire_date=datetime(2027, 4, 1, tzinfo=timezone.utc))
    JobDefinition.objects.create(job_key='personal-fixture', handler_key='fixture', enabled=True,
        config_version=7, config={'fixture': True}, start_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
        interval_seconds=300)
    lease = SchedulerLease.objects.create(owner='fixture-worker', generation=5,
        expires_at=datetime(2027, 4, 1, tzinfo=timezone.utc))
    SchedulerHeartbeat.objects.create(lease=lease, owner=lease.owner, generation=lease.generation,
        observed_at=datetime(2026, 10, 29, tzinfo=timezone.utc))
    add(e, body=b'NEVER-IN-PERSONAL-MARKET-RAW', value='9')
    e.update(original=original, amendment=amendment, historical_report=historical_report,
        report_amendment=report_amendment)
    return e


def test_personal_archive_excludes_market_and_full_sqlite_but_preserves_frozen_rows(personal_env, tmp_path):
    create = api()
    e = personal_env
    packages = tmp_path / 'packages'
    packages.mkdir(mode=0o700)
    result = create(e['store'], packages, owner=e['owner'])
    package = packages / result.package_name
    assert {p.name for p in package.iterdir()} == {'manifest.json', 'personal.json'}
    raw = (package / 'personal.json').read_bytes()
    payload = json.loads(raw)
    manifest_raw = (package / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw)
    assert manifest['component'] == 'PERSONAL' and manifest['format'] == 'pam-split-backup-v2'
    assert hashlib.sha256(raw).hexdigest() == manifest['personal_hash']
    assert hashlib.sha256(manifest_raw).hexdigest() == result.manifest_sha256
    assert raw == json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
        allow_nan=False).encode()
    assert not any(t.startswith('market_') for t in payload['tables'])
    assert b'NEVER-IN-PERSONAL-MARKET-RAW' not in raw
    assert b'synthetic-personal-session' not in raw
    assert payload['tables']['django_session']['rows'] == []
    assert len(payload['tables']['history_monthlysnapshot']['rows']) == 6
    with sqlite3.connect(e['db']) as source:
        for table, value in payload['tables'].items():
            columns = value['columns']
            rows = list(source.execute('SELECT ' + ','.join('"'+c+'"' for c in columns) + ' FROM "'+table+'"'))
            if table == 'django_session':
                assert rows and manifest['row_counts'][table] == 0
                continue
            if table == 'backup_backuplease':
                # The Online Backup captures active protection; publication releases it.
                assert value['rows'][0][columns.index('active')] == 1
                assert rows[0][columns.index('active')] == 0
            elif table == 'backup_backuprecord':
                own = next(row for row in value['rows'] if row[columns.index('id')] == result.pk.hex)
                assert own[columns.index('status')] == 'RUNNING' and result.status == 'READY'
            else:
                assert sorted(value['rows'], key=repr) == sorted(map(list, rows), key=repr)
            assert manifest['row_counts'][table] == len(rows)


def test_export_holds_existing_backup_protection_and_releases_lease(personal_env, tmp_path):
    from pam.backup.models import BackupLease
    create = api()
    packages = tmp_path / 'packages'
    packages.mkdir(mode=0o700)
    result = create(personal_env['store'], packages, owner=personal_env['owner'])
    assert result.status == 'READY'
    assert BackupLease.objects.get(pk=1).active is False


def test_daily_asset_peaks_round_trip(personal_env, tmp_path):
    from datetime import date
    from pam.history.models import DailyAssetSnapshot
    from pam.backup.split_restore import restore_personal

    e = personal_env
    for day, amount in enumerate(('1000.001', '500.00', None), 1):
        DailyAssetSnapshot.objects.update_or_create(owner=e['owner'], business_date=date(2026, 1, day),
                                                    defaults=dict(total_assets=amount))
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    record = api()(e['store'], packages, owner=e['owner'])
    package = packages / record.package_name
    manifest = json.loads((package / 'manifest.json').read_bytes())
    assert manifest['capabilities'] == {'daily_asset_snapshots': True}
    receipt = restore_personal(record, packages, restores, 'daily', owner=e['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(restores / 'daily' / 'database.sqlite3') as restored:
        rows = restored.execute("SELECT total_assets FROM history_dailyassetsnapshot WHERE owner_id=? "
                                "AND business_date BETWEEN '2026-01-01' AND '2026-01-03' ORDER BY business_date",
                                (e['owner'].pk,)).fetchall()
        assert rows == [('1000.001',), ('500.00',), (None,)]

    from pam.backup import split_contract as contract
    from pam.backup.bundle import file_receipt
    from pam.backup.split_restore import _load

    payload = json.loads((package / 'personal.json').read_bytes())
    del payload['tables'][contract.DAILY_TABLE]
    raw = contract.canonical(payload)
    (package / 'personal.json').write_bytes(raw)
    manifest['files']['personal.json'] = file_receipt(raw)
    manifest['personal_hash'] = hashlib.sha256(raw).hexdigest()
    for key in ('row_counts', 'table_hashes'):
        del manifest[key][contract.DAILY_TABLE]

    def load():
        data = contract.canonical(manifest)
        (package / 'manifest.json').write_bytes(data)
        record.manifest_sha256 = hashlib.sha256(data).hexdigest()
        return _load(record, package)

    with pytest.raises(contract.RestoreInvalid, match='daily_asset_snapshots'):
        load()
    del manifest['capabilities']
    with pytest.warns(RuntimeWarning, match='historical asset peaks'):
        load()


def test_unheld_dca_plan_survives_personal_backup_and_restore(personal_env, tmp_path):
    from pam.accounts.models import DCAPlan, DCAPlanRevision, FundInstrument
    from pam.backup.split_restore import restore_personal
    from pam.core.transactions import run_short_write

    e = personal_env
    confirmation = next(c for c in e['confirmations'] if c.module == 'gold')

    def accepted():
        fund = FundInstrument.objects.create(fund_code='UNHELD001')
        plan = DCAPlan.objects.create(owner=e['owner'], module='gold', fund=fund)
        DCAPlanRevision.objects.create(plan=plan, confirmation=confirmation,
            logical_entity_type='dca_plan', logical_entity_id=plan.pk,
            created_at=confirmation.confirmed_at, as_of_date=confirmation.as_of_date,
            source_timezone='Asia/Shanghai', amount_minor=50000,
            frequency_kind='MONTHLY', active=True, effective_date=confirmation.as_of_date)
        return plan

    plan = run_short_write(accepted)
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    record = api()(e['store'], packages, owner=e['owner'])
    payload = json.loads((packages / record.package_name / 'personal.json').read_bytes())
    dca = payload['tables']['accounts_dcaplan']
    assert dca['columns'] == ['id', 'holding_id', 'owner_id', 'module', 'fund_id', 'created_at']
    row = next(row for row in dca['rows'] if row[0] == plan.pk.hex)
    assert row[1] is None and row[2] == e['owner'].pk and row[3] == 'gold'
    receipt = restore_personal(record, packages, restores, 'unheld-dca', owner=e['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(restores / 'unheld-dca' / 'database.sqlite3') as restored:
        assert restored.execute('SELECT holding_id,owner_id,module,fund_id FROM accounts_dcaplan WHERE id=?',
            (plan.pk.hex,)).fetchone() == (None, e['owner'].pk, 'gold', row[4])


@pytest.mark.parametrize('sale_kind', ['CLOSE', 'REDUCE'])
def test_personal_restore_keeps_asset_removal_and_settlement_chains(personal_env, tmp_path, sale_kind):
    from copy import deepcopy
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.confirmation import ARCHIVE, serialize_confirmation
    from pam.accounts.investment_settlement import build_candidate, cash_account_receipt
    from pam.accounts.models import InvestmentSettlement
    from pam.backup.restore import RestoreInvalid
    from pam.backup.split_contract import projection, validate_tables
    from pam.core.transactions import read_generation
    from tests.account_fixtures import money
    from tests.database.test_cashflow_book import command
    from pam.backup.split_restore import restore_personal
    from tests.account_fixtures import candidate as fund_candidate
    from tests.cash_fixtures import candidate as cash_candidate
    from tests.database.test_account_atomicity import service_commit, service_preview

    owner = personal_env['owner']
    owner.username = 'owner'
    owner.save(update_fields=['username'])

    def confirm(value, key, bases=None, purpose=None):
        binding = service_preview(owner, value, bases, purpose)
        return serialize_confirmation(service_commit(owner, binding, key, purpose).confirmation)

    cash_request = cash_candidate(amount='0')
    first = confirm(cash_request, 'archive-cash-create')['cash_positions'][0]
    position_id = first['position_id']
    archived = confirm({**cash_request, 'changes': [{'operation': 'ARCHIVE', 'position_id': position_id}]},
        'archive-cash-confirm', {position_id: {'cash_revision': first['revision_id']}}, ARCHIVE)['cash_positions'][0]
    record_cashflow(owner=owner, value=command(amount='10000', generation=read_generation()))
    fund_request = dict(fund_candidate('gold', code='REMOVE001'), funding_source={'kind': 'HISTORICAL'})
    plan = confirm(fund_request, 'remove-plan-create')['dca_plans'][0]
    plan_id = plan['plan_id']
    removed = confirm({**fund_request, 'changes': [], 'dca_changes': [{'operation': 'REMOVE', 'plan_id': plan_id}]},
        'remove-plan-confirm', {plan_id: {'holding_revision': None, 'dca_revision': plan['revision_id']}})['dca_plans'][0]

    target = confirm(cash_candidate(amount='80'), 'close-target-create')['cash_positions'][0]
    holding = dict(fund_candidate('equity', code='FULLCLOSE001', dca=False), funding_source={'kind': 'HISTORICAL'})
    close = confirm(holding, 'close-holding-create')['holdings'][0]
    sale, sale_bases = build_candidate(dict(module='equity', holding_id=close['holding_id'], instrument_code=None,
        bucket=None, kind=sale_kind, quantity=None if sale_kind == 'CLOSE' else {
            'value': '1', 'unit': 'fund_units', 'scale': 6}, amount=money('123.09'), as_of='2026-11-03',
        base_generation=read_generation(), cash_position_id=target['position_id']), owner)
    accepted_sale = confirm(sale, 'close-holding-confirm', sale_bases)
    receipt = cash_account_receipt(InvestmentSettlement.objects.get(confirmation_id=accepted_sale['id']))
    sale_receipt = receipt['full_close' if sale_kind == 'CLOSE' else 'reduction']

    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    record = api()(personal_env['store'], packages, owner=owner)
    name = 'asset-removal'
    assert restore_personal(record, packages, restores, name, owner=owner).status == 'PASS'
    with sqlite3.connect(restores / name / 'database.sqlite3') as restored:
        assert restored.execute(
            'SELECT operation, previous_revision_id FROM accounts_cashpositionrevision WHERE revision_id=?',
            (archived['revision_id'].replace('-', ''),),
        ).fetchone() == ('ARCHIVE', first['revision_id'].replace('-', ''))
        assert restored.execute(
            'SELECT active, removed, previous_revision_id FROM accounts_dcaplanrevision WHERE revision_id=?',
            (removed['revision_id'].replace('-', ''),),
        ).fetchone() == (0, 1, plan['revision_id'].replace('-', ''))
        cash_revision = sale_receipt['cash_revision_id'].replace('-', '')
        assert restored.execute(
            'SELECT cash_position_revision_id, amount_minor FROM accounts_investmentsettlement WHERE cash_position_revision_id=?',
            (cash_revision,),
        ).fetchone() == (cash_revision, 12309)
        assert restored.execute(
            'SELECT amount_minor FROM accounts_cashpositionrevision WHERE revision_id=?', (cash_revision,),
        ).fetchone() == (20309,)
        tables = projection(restored)

    altered = deepcopy(tables)
    settlement_table = altered['accounts_investmentsettlement']
    destination_column = settlement_table['columns'].index('cash_position_revision_id')
    next(row for row in settlement_table['rows'] if row[destination_column] == cash_revision)[destination_column] = None
    with pytest.raises(RestoreInvalid, match='investment settlement'):
        validate_tables(altered)


def test_export_size_failure_keeps_previous_good_and_releases_protection(personal_env, tmp_path, monkeypatch):
    from pam.backup.models import BackupLease, BackupRecord
    from pam.backup.package import BackupInvalid
    from pam.backup import split_contract
    create = api()
    packages = tmp_path / 'packages'
    packages.mkdir(mode=0o700)
    good = create(personal_env['store'], packages, owner=personal_env['owner'])
    before = (packages / good.package_name / 'personal.json').read_bytes()
    monkeypatch.setattr(split_contract, 'MAX_PERSONAL_BYTES', 64)
    with pytest.raises(BackupInvalid):
        create(personal_env['store'], packages, owner=personal_env['owner'])
    assert (packages / good.package_name / 'personal.json').read_bytes() == before
    assert BackupRecord.objects.filter(status='FAILED').count() == 1
    assert BackupLease.objects.get(pk=1).active is False
    assert len(list(packages.glob('.partial-*'))) == 1


@pytest.mark.parametrize('publisher', ['v1', 'personal'])
@pytest.mark.parametrize('marker_kind', ['inconsistent', 'malformed', 'unreadable', 'dangling', 'directory'])
def test_pub_fence(history_env, tmp_path, monkeypatch, publisher, marker_kind):
    """Any marker identity or inability to inspect it forbids both publishers."""
    from pam.backup.models import BackupLease, BackupRecord
    from pam.backup.package import BackupInvalid, create_local_backup
    marker = history_env['db'].parent / 'RESTORE_DISABLED.json'
    if marker_kind == 'inconsistent':
        marker.write_text('{"backup_publication":true}', encoding='utf-8')
    elif marker_kind == 'malformed':
        marker.write_bytes(b'not-json')
    elif marker_kind == 'unreadable':
        marker.write_bytes(b'not-readable')
        original_stat = Path.stat
        def inaccessible(path, *args, **kwargs):
            if path == marker:
                raise PermissionError('synthetic marker access denial')
            return original_stat(path, *args, **kwargs)
        monkeypatch.setattr(Path, 'stat', inaccessible)
    elif marker_kind == 'dangling':
        target = marker.parent / 'missing-marker-target'
        if os.name == 'nt':
            # Windows symlink creation needs a privilege absent on this runner.
            # A real dangling junction has the same exists=False reparse boundary.
            import _winapi
            target.mkdir()
            _winapi.CreateJunction(str(target), str(marker))
            target.rmdir()
            assert marker.is_junction()
        else:
            marker.symlink_to(target)
            assert marker.is_symlink()
        assert not marker.exists()
    else:
        marker.mkdir()
    packages = tmp_path / 'blocked'
    packages.mkdir(mode=0o700)
    before = list(BackupRecord.objects.order_by('pk').values())
    before_lease = list(BackupLease.objects.order_by('pk').values())
    create = create_local_backup if publisher == 'v1' else api()
    with pytest.raises(BackupInvalid, match='disabled'):
        create(history_env['store'], packages, owner=history_env['owner'])
    assert list(BackupRecord.objects.order_by('pk').values()) == before
    assert list(BackupLease.objects.order_by('pk').values()) == before_lease
    assert list(packages.iterdir()) == []


@pytest.mark.parametrize('publisher,expected_format', [('v1', 'pam-local-backup-v1'),
    ('personal', 'pam-split-backup-v2')])
def test_live_pub(history_env, tmp_path, publisher, expected_format):
    from pam.backup.models import BackupLease
    from pam.backup.package import create_local_backup
    packages = tmp_path / 'ordinary'
    packages.mkdir(mode=0o700)
    create = create_local_backup if publisher == 'v1' else api()
    record = create(history_env['store'], packages, owner=history_env['owner'])
    assert record.status == 'READY'
    assert BackupLease.objects.get(pk=1).active is False
    assert json.loads((packages / record.package_name / 'manifest.json').read_bytes())['format'] == expected_format
