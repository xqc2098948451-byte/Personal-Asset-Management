"""Same real snapshot, closed latest NAV projection and guarded combined restore."""
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3

import pytest

from tests.integration.test_split_backup import env, market_template, history_env


@pytest.fixture(autouse=True)
def synthetic_owner_resolver(monkeypatch):
    """Only these isolated tests admit the foundation fixture owner."""
    import pam.backup.split_market_contract as c
    real = c._owner_reference_supported
    monkeypatch.setattr(c, '_owner_reference_supported', lambda owner, reference, tables, personal_tables:
        owner == 'test-owner' or real(owner, reference, tables, personal_tables))


def api():
    assert importlib.util.find_spec('pam.backup.split_market') is not None, 'MARKET_LATEST feature missing'
    from pam.backup.split_market import create_split_backup, attach_latest_market
    return create_split_backup, attach_latest_market


def nav(e, code, day, value='1', *, body=None, required=False):
    from pam.market.funds import NAV_CONTRACTS, SOURCE_REVIEW_SHA256
    from pam.market.registry import register_source
    from pam.market.models import SourceAdmission
    from pam.market.evidence import archive
    from pam.market.observations import accept, record_attempt
    contract = NAV_CONTRACTS[code]
    source = register_source(contract.spec)
    SourceAdmission.objects.get_or_create(source=source, defaults=dict(contract_hash=contract.digest,
        review_sha256=SOURCE_REVIEW_SHA256, reviewed_candidate='0548ce8f3a5417c80543c888fda5f1a92250489e'))
    cumulative = Decimal(value) + 1
    if contract.parser == 'EFUND_HTML':
        text = (f'<script>var fundCode = "{code}";</script>'
            f'<td class="fundcode" data-fundCode="{code}">{code}</td>'
            f'单位净值(元) 累计净值(元)<div id="net-today">{value}</div>'
            f'<div id="net-totsl">{cumulative}</div><span class="nav-update">{day}</span>'
            f'<tbody id="navTBody"><tr><td>{day}</td><td>{value}</td><td>0</td>'
            f'<td>{cumulative}</td><td>0</td></tr></tbody>')
    elif contract.parser == 'MORGAN_XML':
        from pam.market.funds import MORGAN_IDENTITIES
        name, kind = MORGAN_IDENTITIES[code]
        text = f'<Root><Fund FundCode="{code}" FundDate="{day}" FundName="{name}" FundType="{kind}" NetValue="{value}" TotalNetValue="{cumulative}"/></Root>'
    else:
        raise AssertionError('This test helper only constructs HTML/XML offline fixtures.')
    raw = body or text.encode()
    evidence = archive(source, e['store'], raw, fetched_at=datetime(2026, 10, 29, tzinfo=timezone.utc),
        mime_type=contract.spec.mime_types[0], request_path=contract.spec.paths[0],
        parser_version='WU013-NAV-v1', as_of_date=day)
    row = accept(source, evidence, e['c'].NAV(code, contract.share_class, contract.currency,
        day, Decimal(value), cumulative), observed_on=date(2026, 10, 29), body_required=required)
    record_attempt(source, access_success=True, evidence=evidence)
    return row


def roots(tmp_path):
    packages, restores = tmp_path / 'p', tmp_path / 'r'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    return packages, restores


def load(packages, record):
    package = packages / record.package_name
    return json.loads((package / 'manifest.json').read_bytes()), json.loads((package / 'market.json').read_bytes())


def records(payload, table):
    data = payload['tables'][table]
    return [dict(zip(data['columns'], row, strict=True)) for row in data['rows']]


def _measured_bytes(root):
    return sum(p.stat().st_size for p in root.rglob('*') if p.is_file())


def _snapshot_spy(monkeypatch, module, measurements):
    name = '_bounded_snapshot' if hasattr(module, '_bounded_snapshot') else None
    holder = module if name else module.split_export
    name = name or '_snapshot'
    real = getattr(holder, name)
    def capture(source, destination, *args, **kwargs):
        measurements.append(None)
        real(source, destination, *args, **kwargs)
        measurements[-1] = destination.stat().st_size
    monkeypatch.setattr(holder, name, capture)


def test_private_known_snapshot_over_limit_never_starts_copy_and_preserves_good(history_env, tmp_path, monkeypatch):
    import pam.backup.split_market as module
    from pam.backup.package import BackupInvalid
    from pam.backup.models import BackupLease
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    packages, _ = roots(tmp_path)
    good = module.create_split_backup(e['store'], packages, owner=e['owner'])
    before = (packages / good.market_record.package_name / 'market.json').read_bytes()
    existing = _measured_bytes(packages)
    monkeypatch.setattr(module.contract, 'MAX_PRIVATE_BYTES', existing + e['db'].stat().st_size // 2)
    snapshots = []
    _snapshot_spy(monkeypatch, module, snapshots)
    with pytest.raises(BackupInvalid):
        module.create_split_backup(e['store'], packages, owner=e['owner'])
    assert snapshots == [], snapshots
    assert _measured_bytes(packages) == existing
    assert (packages / good.market_record.package_name / 'market.json').read_bytes() == before
    assert not BackupLease.objects.get(pk=1).active


def test_private_component_budget_is_reserved_before_any_component_write(history_env, tmp_path, monkeypatch):
    import pam.backup.split_market as module
    from pam.backup.package import BackupInvalid
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    packages, _ = roots(tmp_path)
    good = module.create_split_backup(e['store'], packages, owner=e['owner'])
    existing = _measured_bytes(packages)
    before = (packages / good.market_record.package_name / 'market.json').read_bytes()
    limit = existing + e['db'].stat().st_size + 1
    monkeypatch.setattr(module.contract, 'MAX_PRIVATE_BYTES', limit)
    writes, snapshots = [], []
    real_write = module._write
    def write(path, data):
        real_write(path, data)
        if path.name != 'source.sqlite3':
            writes.append((path.name, _measured_bytes(packages)))
    monkeypatch.setattr(module, '_write', write)
    _snapshot_spy(monkeypatch, module, snapshots)
    with pytest.raises(BackupInvalid):
        module.create_split_backup(e['store'], packages, owner=e['owner'])
    assert len(snapshots) == 1 and snapshots[0] + existing <= limit
    assert writes == [], writes
    assert (packages / good.market_record.package_name / 'market.json').read_bytes() == before
    assert _measured_bytes(packages) == existing


@pytest.mark.parametrize('wal', [False, True])
def test_private_actual_small_package_fits_tight_limit_at_every_write(history_env, tmp_path, monkeypatch, wal):
    import pam.backup.split_market as module
    from django.db import connection
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    if wal:
        with connection.cursor() as cursor:
            assert cursor.execute('PRAGMA journal_mode=WAL').fetchone() == ('wal',)
    packages, _ = roots(tmp_path)
    real_snapshot = module._bounded_snapshot
    def snapshot(source, destination, reserve):
        real_snapshot(source, destination, reserve)
        with destination.open('rb') as stream:
            assert stream.read(20)[18:20] == bytes([2, 2] if wal else [1, 1])
        assert {p.name for p in destination.parent.iterdir()} == {'source.sqlite3'}
    monkeypatch.setattr(module, '_bounded_snapshot', snapshot)
    first = module.create_split_backup(e['store'], packages, owner=e['owner'])
    existing = _measured_bytes(packages)
    limit = existing + e['db'].stat().st_size + existing + 64 * 1024
    assert limit < module.personal.MAX_PERSONAL_BYTES
    monkeypatch.setattr(module.contract, 'MAX_PRIVATE_BYTES', limit)
    peaks = []
    real_write = module._write
    def write(path, data):
        real_write(path, data)
        peaks.append(_measured_bytes(packages))
        assert peaks[-1] <= limit
        assert not list(packages.rglob('*-wal'))
        assert not list(packages.rglob('*-shm'))
    monkeypatch.setattr(module, '_write', write)
    result = module.create_split_backup(e['store'], packages, owner=e['owner'])
    assert result.personal_record.status == result.market_record.status == 'READY'
    assert peaks and max(peaks) <= limit
    assert (packages / first.personal_record.package_name / 'personal.json').is_file()
    with connection.cursor() as cursor:
        assert cursor.execute('PRAGMA journal_mode').fetchone() == ('wal' if wal else 'delete',)


def test_private_source_wal_growth_during_real_backup_keeps_fixed_view(history_env, tmp_path, monkeypatch):
    import pam.backup.split_market as module
    from django.db import connection
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    with connection.cursor() as cursor:
        assert cursor.execute('PRAGMA journal_mode=WAL').fetchone() == ('wal',)
        initial_image = cursor.execute('PRAGMA page_count').fetchone()[0] * cursor.execute('PRAGMA page_size').fetchone()[0]
    packages, _ = roots(tmp_path)
    limit = initial_image + 512 * 1024
    monkeypatch.setattr(module.contract, 'MAX_PRIVATE_BYTES', limit)
    real_connect = sqlite3.connect
    grown, image_sizes = [], []
    class GrowingConnection(sqlite3.Connection):
        def backup(self, target, *, pages=-1, progress=None, name='main', sleep=0.250):
            def stepped(status, remaining, total):
                image_sizes.append(total * 4096)
                if not grown and remaining:
                    with real_connect(e['db']) as writer:
                        writer.executemany('INSERT INTO auth_user(password,is_superuser,username,first_name,last_name,email,is_staff,is_active,date_joined) VALUES(?,?,?,?,?,?,?,?,?)',
                            [('', 0, f'after-copy-{i}', 'x'*150, 'y'*150, 'fixture@example.invalid', 0, 0, '2026-10-29 00:00:00') for i in range(3000)])
                        writer.commit()
                        grown.append(writer.execute('PRAGMA page_count').fetchone()[0] * 4096)
                    assert grown[0] > limit
                assert _measured_bytes(packages) <= limit
                if progress is not None:
                    progress(status, remaining, total)
            return super().backup(target, pages=pages, progress=stepped, name=name, sleep=sleep)
    def connect(*args, **kwargs):
        kwargs['factory'] = GrowingConnection
        return real_connect(*args, **kwargs)
    monkeypatch.setattr(module.sqlite3, 'connect', connect)
    result = module.create_split_backup(e['store'], packages, owner=e['owner'])
    assert grown and set(image_sizes) == {initial_image}
    payload = json.loads((packages / result.personal_record.package_name / 'personal.json').read_bytes())
    users = payload['tables']['auth_user']
    assert not any(row[users['columns'].index('username')].startswith('after-copy-') for row in users['rows'])
    with real_connect(e['db']) as source:
        assert source.execute("SELECT COUNT(*) FROM auth_user WHERE username LIKE 'after-copy-%'").fetchone() == (3000,)


def test_private_uncheckpointed_wal_image_is_reserved_before_destination_exists(history_env, tmp_path, monkeypatch):
    import pam.backup.split_market as module
    from django.db import connection
    from pam.backup.package import BackupInvalid
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    with connection.cursor() as cursor:
        assert cursor.execute('PRAGMA journal_mode=WAL').fetchone() == ('wal',)
    with sqlite3.connect(e['db']) as writer:
        writer.executemany('INSERT INTO auth_user(password,is_superuser,username,first_name,last_name,email,is_staff,is_active,date_joined) VALUES(?,?,?,?,?,?,?,?,?)',
            [('', 0, f'before-copy-{i}', 'x'*150, 'y'*150, 'fixture@example.invalid', 0, 0, '2026-10-29 00:00:00') for i in range(3000)])
        writer.commit()
        logical = writer.execute('PRAGMA page_count').fetchone()[0] * 4096
        limit = e['db'].stat().st_size + 4096
        assert logical > limit
        packages, _ = roots(tmp_path)
        monkeypatch.setattr(module.contract, 'MAX_PRIVATE_BYTES', limit)
        writes = []
        real = module._write
        def write(path, data):
            writes.append((path.name, len(data)))
            return real(path, data)
        monkeypatch.setattr(module, '_write', write)
        with pytest.raises(BackupInvalid):
            module.create_split_backup(e['store'], packages, owner=e['owner'])
        assert writes == []
        assert _measured_bytes(packages) == 0


@pytest.mark.parametrize('failure', ['deadline', 'backup_error'])
def test_private_snapshot_failure_is_bounded_and_preserves_last_good(history_env, tmp_path, monkeypatch, failure):
    import pam.backup.split_market as module
    from pam.backup.package import BackupInvalid
    from pam.backup.models import BackupLease
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    packages, _ = roots(tmp_path)
    good = module.create_split_backup(e['store'], packages, owner=e['owner'])
    existing = _measured_bytes(packages)
    before = (packages / good.personal_record.package_name / 'personal.json').read_bytes()
    if failure == 'deadline':
        ticks = iter(range(0, 10000, 100))
        monkeypatch.setattr(module.time, 'monotonic', lambda: next(ticks))
    else:
        real_connect = module.sqlite3.connect
        class FailedBackup(sqlite3.Connection):
            def backup(self, *args, **kwargs):
                raise sqlite3.OperationalError('Synthetic backup failure')
        def connect(*args, **kwargs):
            kwargs['factory'] = FailedBackup
            return real_connect(*args, **kwargs)
        monkeypatch.setattr(module.sqlite3, 'connect', connect)
    with pytest.raises(BackupInvalid):
        module.create_split_backup(e['store'], packages, owner=e['owner'])
    assert _measured_bytes(packages) == existing
    assert (packages / good.personal_record.package_name / 'personal.json').read_bytes() == before
    assert not list(packages.glob('.snapshot-*'))
    assert not BackupLease.objects.get(pk=1).active


def test_private_capacity_traversal_does_not_swallow_scandir_error(tmp_path, monkeypatch):
    import pam.backup.split_market as module
    from pam.backup.package import BackupInvalid
    root = tmp_path / 'capacity'
    blocked = root / 'blocked'
    blocked.mkdir(parents=True)
    (blocked / 'retained').write_bytes(b'count this even if traversal fails')
    real = module.os.scandir
    def scandir(path):
        if Path(path) == blocked:
            raise PermissionError('Synthetic capacity enumeration denial')
        return real(path)
    monkeypatch.setattr(module.os, 'scandir', scandir)
    with pytest.raises(BackupInvalid):
        module._root_size(root)


def test_private_capacity_traversal_rejects_linked_directory(tmp_path):
    import pam.backup.split_market as module
    from pam.backup.package import BackupInvalid
    root, other = tmp_path / 'capacity', tmp_path / 'outside'
    root.mkdir()
    other.mkdir()
    (other / 'evidence').write_bytes(b'outside capacity traversal')
    link = root / 'linked'
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(other), str(link))
    else:
        link.symlink_to(other, target_is_directory=True)
    with pytest.raises(BackupInvalid):
        module._root_size(root)


def test_pair_uses_one_real_snapshot_and_combined_restore(history_env, tmp_path, monkeypatch):
    create, attach = api()
    import pam.backup.split_market as module
    from pam.backup.split_restore import restore_personal
    from pam.backup.models import BackupLease
    e = history_env
    old = nav(e, '000307', date(2026, 10, 27))
    latest = nav(e, '000307', date(2026, 10, 28), '2')
    packages, restores = roots(tmp_path)
    calls = []
    real = module._bounded_snapshot
    def capture(source, destination, reserve):
        assert BackupLease.objects.get(pk=1).active
        calls.append(str(destination))
        real(source, destination, reserve)
        # The source may change after Online Backup. Projection must continue
        # using that file; the body writer itself remains locked until release.
        from django.contrib.auth import get_user_model
        get_user_model().objects.create(username='post-snapshot-only')
    monkeypatch.setattr(module, '_bounded_snapshot', capture)
    result = create(e['store'], packages, owner=e['owner'])
    assert len(calls) == 1
    pm = json.loads((packages / result.personal_record.package_name / 'manifest.json').read_bytes())
    mm, payload = load(packages, result.market_record)
    assert mm['snapshot_id'] == pm['snapshot_id'] == result.snapshot_id
    assert mm['source_snapshot_sha256'] == pm['source_snapshot_sha256']
    assert mm['personal_hash'] == pm['personal_hash'] == result.personal_hash
    assert {r['id'] for r in records(payload, 'market_observation')} == {latest.pk.hex}
    assert mm['projection']['omitted_counts']['market_observation'] == 1
    assert mm['date_vector'][0]['date'] == '2026-10-28'
    assert old.evidence.body_id not in mm['bodies']
    personal_payload = json.loads((packages / result.personal_record.package_name / 'personal.json').read_bytes())
    users = personal_payload['tables']['auth_user']
    assert 'post-snapshot-only' not in {r[users['columns'].index('username')] for r in users['rows']}
    assert not list(packages.glob('.snapshot-*'))
    assert BackupLease.objects.get(pk=1).active is False
    receipt = restore_personal(result.personal_record, packages, restores, 'combo', owner=e['owner'])
    attached = attach(result.market_record, packages, restores, 'combo',
        personal_record=result.personal_record, owner=e['owner'])
    assert attached.status == 'PASS' and attached.integrity['market_state'] == 'ATTACHED'
    assert attached.integrity['personal_restored_table_hashes'] == receipt.integrity['restored_table_hashes']
    with sqlite3.connect(restores / 'combo' / 'database.sqlite3') as db:
        assert db.execute('SELECT id FROM market_observation').fetchall() == [(latest.pk.hex,)]
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        assert db.execute('SELECT enabled FROM market_sourcerefreshpolicy').fetchall() == [(0,), (0,)]
    marker = json.loads((restores / 'combo' / 'RESTORE_DISABLED.json').read_bytes())
    assert marker['market_state'] == 'ATTACHED' and marker['backup_publication'] is False
    assert attached.integrity['execution_disabled'] is True


def test_active_protection_shared_body_and_current_metadata_are_explicit_exceptions(history_env, tmp_path):
    create, _ = api()
    from pam.market.models import FundMetadataRevision, SourceAdmission
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.contracts import canonical
    e = history_env
    old = nav(e, '000307', date(2026, 10, 26))
    window = nav(e, '000307', date(2026, 10, 27))
    latest = nav(e, '000307', date(2026, 10, 28))
    e['r'].pin_inputs('test-owner', 'formal validation', [old.pk], pin_class='SOURCE_VALIDATION',
        reason='Existing formal source evidence', durable=True, require_body=True)
    e['r'].declare_window('test-owner', 'replay window', latest.source_id, latest.semantic_key,
        date(2026, 10, 27), date(2026, 10, 27), latest.calendar_id, [window.pk], required_complete=True)
    contract = NAV_CONTRACTS['000307']
    metadata = FundMetadataRevision.objects.create(source=old.source, admission=SourceAdmission.objects.get(source=old.source),
        evidence=old.evidence, code=contract.code, share_class=contract.share_class, currency=contract.currency,
        payload=contract.metadata, payload_hash=hashlib.sha256(canonical(contract.metadata).encode()).hexdigest())
    packages, _ = roots(tmp_path)
    result = create(e['store'], packages, owner=e['owner'])
    manifest, payload = load(packages, result.market_record)
    assert {r['id'] for r in records(payload, 'market_observation')} == {old.pk.hex, window.pk.hex, latest.pk.hex}
    assert records(payload, 'market_fundmetadatarevision')[0]['id'] == metadata.pk.hex
    assert 'SOURCE_VALIDATION' in {x['reason'] for x in manifest['exceptions']}
    assert 'REQUIRED_HISTORY_WINDOW' in {x['reason'] for x in manifest['exceptions']}
    assert manifest['retention_state'] == 'PARTIAL_PROTECTED'


def test_all_unreleased_protections_body_reference_and_shared_body_survive(history_env, tmp_path):
    create, attach = api()
    from pam.market.models import PIN_CLASSES, RetentionPin
    from pam.backup.split_restore import restore_personal
    e = history_env
    expected = set()
    for number, pin_class in enumerate(PIN_CLASSES, 10):
        row = nav(e, '000307', date(2026, 10, number), str(number))
        expected.add(row.pk.hex)
        e['r'].pin_inputs('test-owner', pin_class, [row.pk], pin_class=pin_class,
            reason='Explicit protection matrix', durable=True, require_body=True)
    required = nav(e, '000307', date(2026, 10, 21), required=True)
    shared = ('<Root><Fund FundCode="019172" FundDate="2026-10-27" FundName="摩根纳斯达克100人民币A" FundType="QDII" NetValue="1" TotalNetValue="2"/>'
        '<Fund FundCode="017641" FundDate="2026-10-28" FundName="摩根标普500人民币" FundType="QDII" NetValue="1" TotalNetValue="2"/></Root>').encode()
    shared_old = nav(e, '019172', date(2026, 10, 27), body=shared)
    shared_new = nav(e, '017641', date(2026, 10, 28), body=shared)
    shared_later = nav(e, '019172', date(2026, 10, 28), '3')
    latest = nav(e, '000307', date(2026, 10, 28), '8')
    expected.update(r.pk.hex for r in (required, shared_old, shared_new, shared_later, latest))
    packages, restores = roots(tmp_path)
    result = create(e['store'], packages, owner=e['owner'])
    manifest, payload = load(packages, result.market_record)
    assert {r['id'] for r in records(payload, 'market_observation')} == expected
    assert {p['reason'] for p in manifest['exceptions']}.issuperset(PIN_CLASSES)
    assert 'BODY_REFERENCE' in {p['reason'] for p in manifest['exceptions']}
    assert 'SHARED_BODY_OR_LOW_FREQUENCY_CLOSURE' in {p['reason'] for p in manifest['exceptions']}
    restore_personal(result.personal_record, packages, restores, 'protected', owner=e['owner'])
    receipt = attach(result.market_record, packages, restores, 'protected', personal_record=result.personal_record, owner=e['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(restores / 'protected' / 'database.sqlite3') as db:
        assert db.execute('SELECT COUNT(*) FROM market_retentionpin').fetchone() == (RetentionPin.objects.count(),)


@pytest.mark.parametrize('fault', ['unknown_owner', 'unknown_coverage', 'unknown_reference'])
def test_unknown_protection_is_rejected_without_archiving_full_history(history_env, tmp_path, fault):
    create, _ = api()
    from pam.market.models import ProtectionOwner, MarketState
    from pam.backup.package import BackupInvalid
    e = history_env
    old = nav(e, '000307', date(2026, 10, 27))
    nav(e, '000307', date(2026, 10, 28), '2')
    if fault == 'unknown_coverage':
        MarketState.objects.filter(pk=1).update(protection_complete=False)
    else:
        owner = 'unknown-owner' if fault == 'unknown_owner' else 'wu013-fund-nav'
        ProtectionOwner.objects.create(name=owner, version='owner-protocol-v1')
        e['r'].pin_inputs(owner, 'unresolved-reference', [old.pk], pin_class='CURRENT_CALCULATION',
            reason='Must fail closed', durable=True)
    packages, _ = roots(tmp_path)
    with pytest.raises(BackupInvalid): create(e['store'], packages, owner=e['owner'])
    assert not [p for p in packages.iterdir() if not p.name.startswith('.')]


def test_released_old_provenance_is_summary_not_raw_history(history_env, tmp_path):
    create, _ = api()
    e = history_env
    old = nav(e, '000307', date(2026, 10, 27))
    group = e['r'].pin_inputs('test-owner', 'retired', [old.pk], pin_class='CURRENT_CALCULATION',
        reason='Old calculation', durable=True, require_body=True)
    e['r'].release_pin_group(group, 'test-owner', 'Normal supersession', e['owners'])
    latest = nav(e, '000307', date(2026, 10, 28), '2')
    packages, _ = roots(tmp_path)
    result = create(e['store'], packages, owner=e['owner'])
    manifest, payload = load(packages, result.market_record)
    assert {r['id'] for r in records(payload, 'market_observation')} == {latest.pk.hex}
    assert records(payload, 'market_retentionpin') == []
    assert manifest['projection']['audit_only']['market_pinrelease']['count'] == 1
    assert old.evidence.body_id not in manifest['bodies']


def test_real_source01_validation_owner_keeps_original_protected_evidence(history_env, tmp_path):
    create, attach = api()
    from pam.market.adapters.fund_nav import FundNAVAdapter
    from pam.market.models import ActiveScope
    from pam.backup.split_restore import restore_personal
    e = history_env
    old = nav(e, '000307', date(2026, 10, 27))
    latest = nav(e, '000307', date(2026, 10, 28), '2')
    FundNAVAdapter(e['store'], e['owners'])  # Register the real owner; never call its HTTP refresh.
    e['r'].pin_inputs('wu013-fund-nav', f'SOURCE01_VALIDATION:{old.source_id}', [old.pk],
        pin_class='SOURCE_VALIDATION', reason='Original formal evidence', durable=True, require_body=True)
    ActiveScope.objects.create(owner_id='wu013-fund-nav', source=latest.source,
        semantic_key=latest.semantic_key, reference=f'NAV_SCOPE:{latest.source_id}:{latest.semantic_key}')
    packages, restores = roots(tmp_path)
    result = create(e['store'], packages, owner=e['owner'])
    _, payload = load(packages, result.market_record)
    assert {r['id'] for r in records(payload, 'market_observation')} == {old.pk.hex, latest.pk.hex}
    restore_personal(result.personal_record, packages, restores, 'formal', owner=e['owner'])
    assert attach(result.market_record, packages, restores, 'formal',
        personal_record=result.personal_record, owner=e['owner']).status == 'PASS'


def test_required_missing_body_and_capacity_failure_keep_last_good(history_env, tmp_path, monkeypatch):
    create, _ = api()
    from pam.backup.package import BackupInvalid
    from pam.backup.models import BackupLease
    import pam.backup.split_market_contract as contract
    e = history_env
    row = nav(e, '000307', date(2026, 10, 28), required=True)
    packages, _ = roots(tmp_path)
    good = create(e['store'], packages, owner=e['owner'])
    before = (packages / good.market_record.package_name / 'market.json').read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(contract, 'MAX_MARKET_BYTES', 64)
        with pytest.raises(BackupInvalid): create(e['store'], packages, owner=e['owner'])
    e['store'].path(row.evidence.body_id).unlink()
    with pytest.raises(BackupInvalid): create(e['store'], packages, owner=e['owner'])
    assert (packages / good.market_record.package_name / 'market.json').read_bytes() == before
    assert BackupLease.objects.get(pk=1).active is False


def test_closed_legacy_binding_rejects_same_name_modified_spec_or_identity():
    from pam.backup import split_market_contract as c
    from pam.backup.restore import RestoreInvalid
    source = dict(id=c.LEGACY_SOURCE_ID, identifier='WU040-SYNTHETIC', version='v1',
        spec=json.dumps(c.LEGACY_SPEC), validation_status='NOT_VALIDATED')
    assert c._source_contract(source) is c.LEGACY
    with pytest.raises(RestoreInvalid): c._source_contract(dict(source, id='0'*32))
    with pytest.raises(RestoreInvalid): c._source_contract(dict(source, spec=json.dumps(dict(c.LEGACY_SPEC, host='other.invalid'))))


def test_legally_pruned_old_body_is_omitted_and_declared_as_projection(history_env, tmp_path):
    create, attach = api()
    from pam.backup.split_restore import restore_personal
    e = history_env
    old = nav(e, '000307', date(2020, 1, 2))
    latest = nav(e, '000307', date(2026, 10, 28), '2')
    decision = e['service'].body_candidate(old.evidence.body_id, datetime(2027, 10, 29, tzinfo=timezone.utc))
    assert decision.eligible
    assert e['service'].prune_body(decision)
    assert not e['store'].path(old.evidence.body_id).exists()
    packages, restores = roots(tmp_path)
    result = create(e['store'], packages, owner=e['owner'])
    manifest, payload = load(packages, result.market_record)
    assert old.evidence.body_id not in manifest['bodies']
    assert {r['id'] for r in records(payload, 'market_observation')} == {latest.pk.hex}
    assert manifest['projection']['omitted_counts']['market_rawbody'] == 1
    restore_personal(result.personal_record, packages, restores, 'pruned', owner=e['owner'])
    assert attach(result.market_record, packages, restores, 'pruned',
        personal_record=result.personal_record, owner=e['owner']).status == 'PASS'


def test_attach_reads_live_source_only_and_keeps_native_import_guards(history_env, tmp_path, monkeypatch):
    create, attach = api()
    from django.db import connection
    from pam.backup.split_restore import restore_personal
    import pam.backup.split_market as module
    nav(history_env, '000307', date(2026, 10, 28))
    packages, restores = roots(tmp_path)
    result = create(history_env['store'], packages, owner=history_env['owner'])
    restore_personal(result.personal_record, packages, restores, 'guards', owner=history_env['owner'])
    real = module.contract.read_tables
    checked = []
    def guarded_read(db, *args, **kwargs):
        for statement in ('DROP TRIGGER market_observation_no_update',
                'PRAGMA foreign_keys=OFF', 'PRAGMA recursive_triggers=OFF',
                'ALTER TABLE market_observation ADD COLUMN injected TEXT'):
            with pytest.raises(sqlite3.DatabaseError, match='not authorized'):
                db.execute(statement)
        checked.append(True)
        return real(db, *args, **kwargs)
    monkeypatch.setattr(module.contract, 'read_tables', guarded_read)
    def read_only_source(action, table, column, database, origin):
        if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
            return sqlite3.SQLITE_OK if table == 'backup_restoretestrecord' else sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    connection.connection.set_authorizer(read_only_source)
    try:
        receipt = attach(result.market_record, packages, restores, 'guards',
            personal_record=result.personal_record, owner=history_env['owner'])
    finally:
        connection.connection.set_authorizer(None)
    assert receipt.status == 'PASS' and checked
    with sqlite3.connect(restores / 'guards' / 'database.sqlite3') as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA recursive_triggers=ON')
        db.create_function('pam_market_allowed', 2, lambda operation, identity: 0)
        for statement in ('UPDATE market_observation SET payload=payload',
                'DELETE FROM market_observation', 'INSERT OR REPLACE INTO market_observation SELECT * FROM market_observation',
                "UPDATE market_rawbody SET availability='PRUNED'"):
            with pytest.raises(sqlite3.IntegrityError): db.execute(statement)


def test_unknown_high_frequency_and_missing_required_body_fail_closed(history_env, tmp_path):
    create, _ = api()
    from pam.backup.package import BackupInvalid
    from tests.collector.test_retention_foundation import add
    e = history_env
    add(e)
    packages, _ = roots(tmp_path)
    with pytest.raises(BackupInvalid):
        create(e['store'], packages, owner=e['owner'])
    assert not [p for p in packages.iterdir() if not p.name.startswith('.')]


@pytest.mark.parametrize('fault', ['cross_snapshot', 'wrong_owner', 'missing_body', 'extra_file',
    'future', 'extra_column', 'date_vector', 'file_scalar', 'version', 'raw_payload', 'state_bounds', 'state_policy'])
def test_attach_rejects_invalid_pair_and_preserves_personal(history_env, tmp_path, fault):
    create, attach = api()
    from pam.backup.split_restore import restore_personal
    from pam.backup.restore import RestoreInvalid
    e = history_env
    nav(e, '000307', date(2026, 10, 28))
    packages, restores = roots(tmp_path)
    result = create(e['store'], packages, owner=e['owner'])
    restore_personal(result.personal_record, packages, restores, 'safe', owner=e['owner'])
    database = restores / 'safe' / 'database.sqlite3'
    before = database.read_bytes()
    package = packages / result.market_record.package_name
    manifest, payload = load(packages, result.market_record)
    personal = result.personal_record
    if fault == 'cross_snapshot':
        personal = create(e['store'], packages, owner=e['owner']).personal_record
    elif fault == 'missing_body':
        (package / next(name for name in manifest['files'] if name.startswith('bodies/'))).unlink()
    elif fault == 'extra_file':
        (package / 'extra.sql').write_text('DROP TABLE auth_user')
    elif fault in ('date_vector', 'file_scalar', 'version', 'state_bounds', 'state_policy'):
        if fault == 'date_vector': manifest['date_vector'][0]['date'] = '2020-01-01'
        elif fault == 'file_scalar': manifest['files']['market.json']['size'] = float(manifest['files']['market.json']['size'])
        elif fault == 'state_bounds': manifest['projection']['source_state']['data_generation'] = 2**100
        elif fault == 'state_policy': manifest['projection']['source_state']['policy_id'] = '0'*32
        else: manifest['schema_version'] = 999
        raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
        (package / 'manifest.json').write_bytes(raw)
        result.market_record.manifest_sha256 = hashlib.sha256(raw).hexdigest()
        result.market_record.save(update_fields=['manifest_sha256'])
    elif fault in ('future', 'extra_column', 'raw_payload'):
        if fault == 'future':
            t = payload['tables']['market_observation']
            t['rows'][0][t['columns'].index('as_of_date')] = '2099-01-01'
        elif fault == 'raw_payload':
            from pam.market.contracts import canonical
            t = payload['tables']['market_observation']
            value = json.loads(t['rows'][0][t['columns'].index('payload')])
            value['unit_nav'] = '99'
            text = canonical(value)
            t['rows'][0][t['columns'].index('payload')] = text
            t['rows'][0][t['columns'].index('payload_hash')] = hashlib.sha256(text.encode()).hexdigest()
        else:
            payload['tables']['market_observation']['columns'].append('sql')
        raw = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
        (package / 'market.json').write_bytes(raw)
        manifest['market_hash'] = hashlib.sha256(raw).hexdigest()
        manifest['files']['market.json'] = dict(sha256=manifest['market_hash'], size=len(raw))
        from pam.backup.split_contract import table_hashes
        manifest['table_hashes'] = table_hashes(payload['tables'])
        raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
        (package / 'manifest.json').write_bytes(raw)
        result.market_record.manifest_sha256 = hashlib.sha256(raw).hexdigest()
        result.market_record.save(update_fields=['manifest_sha256'])
    with pytest.raises(RestoreInvalid):
        attach(result.market_record, packages, restores, 'safe', personal_record=personal,
            owner=None if fault == 'wrong_owner' else e['owner'])
    assert database.read_bytes() == before
