"""Historical originals and correction records survive local package recovery."""

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from tests.history.helpers import env, market_template, history_env, cash, historical_run, snapshot
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report


@pytest.mark.parametrize(('kind', 'fault'), [
    ('snapshot', 'extra_field'), ('snapshot', 'missing_account'),
    ('published_snapshot', 'coverage'), ('report', 'extra_field')])
def test_restore_rejects_rebound_historical_payload_without_semantic_binding(
        history_env, tmp_path, kind, fault):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    if kind == 'snapshot':
        prepared(e)
        table = 'history_monthlysnapshot'
    elif kind == 'published_snapshot':
        cash(e)
        historical_run(e)
        snapshot(e)
        table = 'history_monthlysnapshot'
    else:
        report(e)
        table = 'history_historicalreport'
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    database = package / 'database.sqlite3'
    with sqlite3.connect(database) as copied:
        guards = list(copied.execute('SELECT sql,name FROM sqlite_master WHERE type="trigger" '
            'AND tbl_name=? AND name LIKE "%update%"', (table,)))
        for _, name in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        row_id, payload, input_manifest = copied.execute(
            f'SELECT id,payload,input_manifest FROM "{table}" LIMIT 1').fetchone()
        changed = json.loads(payload)
        if fault == 'missing_account':
            assert changed['accounts']
            changed['accounts'] = []
        elif fault == 'coverage':
            coverage = changed['publication']['coverage']
            changed['publication']['coverage'] = {**coverage, 'complete': not coverage['complete']}
        else:
            changed['tampered_after_backup'] = True
        content = json.dumps(changed, sort_keys=True, separators=(',', ':'))
        payload_hash = hashlib.sha256(content.encode()).hexdigest()
        rebound_input = json.loads(input_manifest)
        rebound_input['payload_hash'] = payload_hash
        rebound_manifest = json.dumps(rebound_input, sort_keys=True, separators=(',', ':'))
        copied.execute(f'UPDATE "{table}" SET payload=?,payload_hash=?,input_manifest=?,manifest_hash=? '
            'WHERE id=?', (content, payload_hash, rebound_manifest,
                hashlib.sha256(rebound_manifest.encode()).hexdigest(), row_id))
        for sql, _ in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root,
            'rebound-' + kind.replace('_', '-') + '-' + fault.replace('_', '-'),
            owner=e['owner'])


def test_restore_preserves_snapshot_report_and_correction_chain(history_env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup
    from pam.history.amendments import (commit_snapshot_amendment, preview_report_amendment,
        commit_report_amendment)

    e = history_env
    original = prepared(e)
    proposal = fact_preview(e, original)
    amendment = commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    historical_report = report(e).report
    report_proposal = preview_report_amendment(owner_id=e['owner'].pk, report_id=historical_report.pk,
        snapshot_amendment_ids=(amendment.pk,), reason='Explicit derived correction')
    report_amendment = commit_report_amendment(report_proposal, owner_id=e['owner'].pk,
        token=report_proposal.token)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    result = restore_local_backup(backup, packages, root, 'history-restore', owner=e['owner'])
    assert result.status == 'PASS'
    assert result.integrity['history_verified'] is True
    with sqlite3.connect(root / 'history-restore' / 'database.sqlite3') as restored:
        assert restored.execute('SELECT COUNT(*) FROM history_monthlysnapshot WHERE id=?',
            (original.pk.hex,)).fetchone()[0] == 1
        assert restored.execute('SELECT COUNT(*) FROM history_snapshotamendment WHERE id=?',
            (amendment.pk.hex,)).fetchone()[0] == 1
        assert restored.execute('SELECT COUNT(*) FROM history_historicalreport WHERE id=?',
            (historical_report.pk.hex,)).fetchone()[0] == 1
        assert restored.execute('SELECT COUNT(*) FROM history_reportamendment WHERE id=?',
            (report_amendment.pk.hex,)).fetchone()[0] == 1
        assert restored.execute('SELECT strategy_hash FROM history_monthlysnapshot WHERE id=?',
            (original.pk.hex,)).fetchone()[0] == original.strategy_hash


def test_restore_rejects_history_payload_tamper_even_when_package_hashes_are_rebound(history_env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid

    e = history_env
    original = prepared(e)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    database = package / 'database.sqlite3'
    with sqlite3.connect(database) as copied:
        guards = [name for (name,) in copied.execute("SELECT name FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name='history_monthlysnapshot' AND name LIKE '%update%'")]
        for guard in guards:
            copied.execute(f'DROP TRIGGER "{guard}"')
        copied.execute('UPDATE history_monthlysnapshot SET payload=? WHERE id=?',
            ('{"tampered":true}', original.pk.hex))
    manifest_file = package / 'manifest.json'
    manifest = json.loads(manifest_file.read_bytes())
    manifest['files']['database.sqlite3'] = hashlib.sha256(database.read_bytes()).hexdigest()
    raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    manifest_file.write_bytes(raw)
    backup.manifest_sha256 = hashlib.sha256(raw).hexdigest()
    backup.save(update_fields=['manifest_sha256'])
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'tampered-history', owner=e['owner'])


def test_restore_rejects_correction_chain_tamper_with_rebound_package_hashes(history_env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from pam.history.amendments import commit_snapshot_amendment

    e = history_env
    original = prepared(e)
    proposal = fact_preview(e, original)
    amendment = commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    database = package / 'database.sqlite3'
    with sqlite3.connect(database) as copied:
        for (guard,) in copied.execute("SELECT name FROM sqlite_master WHERE type='trigger' "
                "AND tbl_name='history_snapshotamendment' AND name LIKE '%update%'"):
            copied.execute(f'DROP TRIGGER "{guard}"')
        copied.execute('UPDATE history_snapshotamendment SET original_value_hash=? WHERE id=?',
            ('0' * 64, amendment.pk.hex))
    manifest_file = package / 'manifest.json'
    manifest = json.loads(manifest_file.read_bytes())
    manifest['files']['database.sqlite3'] = hashlib.sha256(database.read_bytes()).hexdigest()
    raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    manifest_file.write_bytes(raw)
    backup.manifest_sha256 = hashlib.sha256(raw).hexdigest()
    backup.save(update_fields=['manifest_sha256'])
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'broken-chain', owner=e['owner'])


@pytest.mark.parametrize('fault', ['corrected_payload', 'input_evidence', 'fact_rebound',
    'noncanonical_input'])
def test_restore_rejects_rebound_correction_semantics(history_env, tmp_path, fault):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from pam.history.amendments import commit_snapshot_amendment
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    original = prepared(e)
    proposal = fact_preview(e, original)
    amendment = commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    with sqlite3.connect(package / 'database.sqlite3') as copied:
        tables = ('history_snapshotamendment', 'history_historycorrectionrun')
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            f"AND tbl_name IN ({','.join('?' for _ in tables)}) AND name LIKE '%update%'", tables))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        if fault == 'corrected_payload':
            corrected = json.loads(amendment.corrected_payload)
            corrected['accounts'][0]['data']['amount_minor'] += 1
            content = json.dumps(corrected, sort_keys=True, separators=(',', ':'))
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            manifest = json.loads(amendment.correction_manifest)
            manifest['corrected_payload_hash'] = content_hash
            output = json.dumps(manifest, sort_keys=True, separators=(',', ':'))
            output_hash = hashlib.sha256(output.encode()).hexdigest()
            copied.execute('UPDATE history_snapshotamendment SET corrected_payload=?,corrected_payload_hash=?, '
                'correction_manifest=?,manifest_hash=? WHERE id=?',
                (content, content_hash, output, output_hash, amendment.pk.hex))
            copied.execute('UPDATE history_historycorrectionrun SET output_manifest=?,output_hash=? WHERE id=?',
                (output, output_hash, amendment.correction_run_id.hex))
        elif fault == 'noncanonical_input':
            content = proposal.correction_input_manifest + ' '
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            manifest = json.loads(amendment.correction_manifest)
            manifest['correction_input_hash'] = content_hash
            output = json.dumps(manifest, sort_keys=True, separators=(',', ':'))
            output_hash = hashlib.sha256(output.encode()).hexdigest()
            copied.execute('UPDATE history_historycorrectionrun SET input_manifest=?,input_hash=?, '
                'output_manifest=?,output_hash=? WHERE id=?',
                (content, content_hash, output, output_hash, amendment.correction_run_id.hex))
            copied.execute('UPDATE history_snapshotamendment SET correction_manifest=?,manifest_hash=? WHERE id=?',
                (output, output_hash, amendment.pk.hex))
        else:
            evidence = json.loads(proposal.correction_input_manifest)
            evidence['patches'][0]['value'] += 1
            content = json.dumps(evidence, sort_keys=True, separators=(',', ':'))
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            copied.execute('UPDATE history_historycorrectionrun SET input_manifest=?,input_hash=? WHERE id=?',
                (content, content_hash, amendment.correction_run_id.hex))
            if fault == 'fact_rebound':
                corrected = json.loads(amendment.corrected_payload)
                corrected['accounts'][0]['data']['amount_minor'] += 1
                corrected_text = json.dumps(corrected, sort_keys=True, separators=(',', ':'))
                corrected_hash = hashlib.sha256(corrected_text.encode()).hexdigest()
                manifest = json.loads(amendment.correction_manifest)
                manifest['evidence'] = evidence
                manifest['correction_input_hash'] = content_hash
                manifest['corrected_payload_hash'] = corrected_hash
                output = json.dumps(manifest, sort_keys=True, separators=(',', ':'))
                output_hash = hashlib.sha256(output.encode()).hexdigest()
                copied.execute('UPDATE history_snapshotamendment SET corrected_payload=?,corrected_payload_hash=?, '
                    'correction_manifest=?,manifest_hash=? WHERE id=?',
                    (corrected_text, corrected_hash, output, output_hash, amendment.pk.hex))
                copied.execute('UPDATE history_historycorrectionrun SET output_manifest=?,output_hash=? WHERE id=?',
                    (output, output_hash, amendment.correction_run_id.hex))
        for _, sql in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'rebound-' + fault.replace('_', '-'), owner=e['owner'])


@pytest.mark.parametrize('fault', ['parameter', 'goal'])
def test_restore_rejects_rebound_strategy_configuration(history_env, tmp_path, fault):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    prepared(e)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    with sqlite3.connect(package / 'database.sqlite3') as copied:
        table = 'strategy_strategyparameter' if fault == 'parameter' else 'strategy_goaldefinition'
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name=? AND name LIKE '%update%'", (table,)))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        if fault == 'parameter':
            original = json.loads(copied.execute('SELECT canonical_value FROM strategy_strategyparameter '
                "WHERE strategy_version_id=? AND key='rebalance.interval_months'",
                (e['strategy'].pk.hex,)).fetchone()[0])
            copied.execute('UPDATE strategy_strategyparameter SET canonical_value=? '
                "WHERE strategy_version_id=? AND key='rebalance.interval_months'",
                (json.dumps(2 if original == 1 else 1), e['strategy'].pk.hex))
        else:
            copied.execute('UPDATE strategy_goaldefinition SET enabled=1-enabled WHERE strategy_version_id=?',
                (e['strategy'].pk.hex,))
        for _, sql in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'rebound-strategy-' + fault, owner=e['owner'])


def test_restore_rejects_rebound_correction_time_inversion(history_env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from pam.history.amendments import commit_snapshot_amendment
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    original = prepared(e)
    first_preview = fact_preview(e, original)
    first = commit_snapshot_amendment(first_preview, owner_id=e['owner'].pk,
        token=first_preview.token)
    second_preview = fact_preview(e, original, amount=140000)
    second = commit_snapshot_amendment(second_preview, owner_id=e['owner'].pk,
        token=second_preview.token)
    assert second.previous_amendment_id == first.pk
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    with sqlite3.connect(package / 'database.sqlite3') as copied:
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name IN ('history_snapshotamendment','history_historycorrectionrun') "
            "AND name LIKE '%update%'"))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        new_time = (datetime.fromisoformat(second.corrected_at.isoformat()) +
            timedelta(days=1)).isoformat()
        manifest = json.loads(first.correction_manifest)
        manifest['corrected_at'] = new_time
        content = json.dumps(manifest, sort_keys=True, separators=(',', ':'))
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        copied.execute('UPDATE history_snapshotamendment SET corrected_at=?, '
            'correction_manifest=?,manifest_hash=? WHERE id=?',
            (new_time, content, content_hash, first.pk.hex))
        copied.execute('UPDATE history_historycorrectionrun SET output_manifest=?,output_hash=? WHERE id=?',
            (content, content_hash, first.correction_run_id.hex))
        for _, sql in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid, match='Historical correction chain time differs'):
        restore_local_backup(backup, packages, root, 'inverted-correction-time', owner=e['owner'])


@pytest.mark.parametrize('fault', ['strategy_owner', 'run_owner', 'run_date'])
def test_restore_rejects_rebound_snapshot_cross_table_binding(history_env, tmp_path, fault):
    from django.contrib.auth import get_user_model
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    other = get_user_model().objects.create(username='wu039-other-owner')
    cash(e)
    run = historical_run(e)
    snapshot(e)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    table = 'strategy_strategyversion' if fault == 'strategy_owner' else 'calculation_valuationrun'
    with sqlite3.connect(package / 'database.sqlite3') as copied:
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name=? AND name LIKE '%update%'", (table,)))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        if fault == 'strategy_owner':
            copied.execute('UPDATE strategy_strategyversion SET created_by_id=? WHERE id=?',
                (other.pk, e['strategy'].pk.hex))
        elif fault == 'run_owner':
            copied.execute('UPDATE calculation_valuationrun SET owner_id=? WHERE id=?',
                (other.pk, run.pk.hex))
        else:
            copied.execute('UPDATE calculation_valuationrun SET valuation_date=? WHERE id=?',
                ('2026-10-30', run.pk.hex))
        for _, sql in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    expected = ('Historical strategy binding differs' if fault == 'strategy_owner'
        else 'Historical snapshot cross-table binding differs')
    with pytest.raises(RestoreInvalid, match=expected):
        restore_local_backup(backup, packages, root, 'cross-' + fault.replace('_', '-'),
            owner=e['owner'])


def test_restore_rejects_rebound_report_correction_payload(history_env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from pam.history.amendments import (commit_snapshot_amendment, preview_report_amendment,
        commit_report_amendment)
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    original = prepared(e)
    proposal = fact_preview(e, original)
    amendment = commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    historical_report = report(e).report
    report_proposal = preview_report_amendment(owner_id=e['owner'].pk, report_id=historical_report.pk,
        snapshot_amendment_ids=(amendment.pk,), reason='Explicit derived correction')
    report_amendment = commit_report_amendment(report_proposal, owner_id=e['owner'].pk,
        token=report_proposal.token)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    with sqlite3.connect(package / 'database.sqlite3') as copied:
        tables = ('history_reportamendment', 'history_historycorrectionrun')
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            f"AND tbl_name IN ({','.join('?' for _ in tables)}) AND name LIKE '%update%'", tables))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        corrected = json.loads(report_amendment.corrected_payload)
        corrected['coverage_status'] = 'COMPLETE' if corrected['coverage_status'] != 'COMPLETE' else 'INCOMPLETE'
        content = json.dumps(corrected, sort_keys=True, separators=(',', ':'))
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        manifest = json.loads(report_amendment.correction_manifest)
        manifest['corrected_payload_hash'] = content_hash
        output = json.dumps(manifest, sort_keys=True, separators=(',', ':'))
        output_hash = hashlib.sha256(output.encode()).hexdigest()
        copied.execute('UPDATE history_reportamendment SET corrected_payload=?,corrected_payload_hash=?, '
            'correction_manifest=?,manifest_hash=? WHERE id=?',
            (content, content_hash, output, output_hash, report_amendment.pk.hex))
        copied.execute('UPDATE history_historycorrectionrun SET output_manifest=?,output_hash=? WHERE id=?',
            (output, output_hash, report_amendment.correction_run_id.hex))
        for _, sql in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'rebound-report-correction', owner=e['owner'])


def test_restore_rejects_rebound_correction_revision_metadata(history_env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from pam.history.amendments import commit_snapshot_amendment
    from tests.integration.test_backup_restore import rebind_manifest, write_rebound_manifest

    e = history_env
    original = prepared(e)
    proposal = fact_preview(e, original)
    commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    revision_id = json.loads(proposal.correction_input_manifest)['specs'][0]['revision_id']
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    with sqlite3.connect(package / 'database.sqlite3') as copied:
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name='accounts_cashpositionrevision' AND name LIKE '%update%'"))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        copied.execute('UPDATE accounts_cashpositionrevision SET created_at=? WHERE revision_id=?',
            ('2026-11-07 04:00:00', revision_id.replace('-', '')))
        for _, sql in guards:
            copied.execute(sql)
    write_rebound_manifest(backup, package, rebind_manifest(backup, package))
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'rebound-revision-metadata', owner=e['owner'])


@pytest.mark.parametrize('fault', ['run_kind', 'manifest_kind'])
def test_restore_rejects_rebound_correction_artifact_kind(history_env, tmp_path, fault):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    from pam.history.amendments import commit_snapshot_amendment

    e = history_env
    original = prepared(e)
    proposal = fact_preview(e, original)
    amendment = commit_snapshot_amendment(proposal, owner_id=e['owner'].pk, token=proposal.token)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    backup = create_local_backup(e['store'], packages, owner=e['owner'])
    package = packages / backup.package_name
    database = package / 'database.sqlite3'
    with sqlite3.connect(database) as copied:
        tables = ('history_historycorrectionrun',) if fault == 'run_kind' else (
            'history_historycorrectionrun', 'history_snapshotamendment')
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
            f"AND tbl_name IN ({','.join('?' for _ in tables)}) AND name LIKE '%update%'", tables))
        for name, _ in guards:
            copied.execute(f'DROP TRIGGER "{name}"')
        if fault == 'run_kind':
            copied.execute('UPDATE history_historycorrectionrun SET artifact_kind=? WHERE id=?',
                ('REPORT', amendment.correction_run_id.hex))
        else:
            manifest = json.loads(amendment.correction_manifest)
            manifest['artifact_kind'] = 'REPORT'
            content = json.dumps(manifest, sort_keys=True, separators=(',', ':'))
            digest = hashlib.sha256(content.encode('utf-8')).hexdigest()
            copied.execute('UPDATE history_snapshotamendment SET correction_manifest=?,manifest_hash=? WHERE id=?',
                (content, digest, amendment.pk.hex))
            copied.execute('UPDATE history_historycorrectionrun SET output_manifest=?,output_hash=? WHERE id=?',
                (content, digest, amendment.correction_run_id.hex))
        for _, sql in guards:
            copied.execute(sql)
    manifest_file = package / 'manifest.json'
    package_manifest = json.loads(manifest_file.read_bytes())
    package_manifest['files']['database.sqlite3'] = hashlib.sha256(database.read_bytes()).hexdigest()
    raw = json.dumps(package_manifest, sort_keys=True, separators=(',', ':')).encode()
    manifest_file.write_bytes(raw)
    backup.manifest_sha256 = hashlib.sha256(raw).hexdigest()
    backup.save(update_fields=['manifest_sha256'])
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, 'wrong-kind-' + fault.replace('_', '-'), owner=e['owner'])
