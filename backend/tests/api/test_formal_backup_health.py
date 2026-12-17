import json
import os
from datetime import datetime

import pytest


NOW = datetime.fromisoformat('2026-11-26T08:00:00+08:00')
DIGEST = 'a' * 64
BINDING = {'origin': 'https://formal.example.test', 'database': 'pam_formal_published'}
INITIAL = {
    'captured_at': '2026-11-25T19:41:47+08:00',
    'ciphertext_bytes': 1276526,
    'ciphertext_sha256': DIGEST,
    'retrieval_source': 'independent-operator-disk',
    'ciphertext_verified_at_each_transfer': True,
    'native_pg_restore_verified_at': '2026-11-25T19:43:26+08:00',
    'restored_tables_exact': 139,
    'database_guards': 691,
    'restricted_runtime_preflight_passed': True,
    'cutover_at': '2026-11-25T19:51:54+08:00',
}
DAILY = {
    'status': 'VERIFIED', 'scheduled_for': '2026-11-26T03:10:00+08:00',
    'started_at': '2026-11-26T03:10:11+08:00', 'finished_at': '2026-11-26T03:14:12+08:00',
    'ciphertext_sha256': 'b' * 64, 'ciphertext_bytes': 1278392,
}
INDEPENDENT = {
    'status': 'VERIFIED', 'finished_at': '2026-11-26T06:00:00+08:00',
    'ciphertext_sha256': DAILY['ciphertext_sha256'], 'retrieval_source': 'independent-operator-disk',
    'ciphertext_verified_at_each_transfer': True,
}
RESTORE = {
    'status': 'VERIFIED', 'finished_at': '2026-11-26T06:05:00+08:00',
    'ciphertext_sha256': DAILY['ciphertext_sha256'], 'restored_tables_exact': 139,
    'database_guards': 691, 'restricted_runtime_preflight_passed': True,
}


def write_receipt(root, **evidence):
    root.chmod(0o700)
    receipt = root / 'formal-backup-evidence.json'
    receipt.write_text(json.dumps({'schema_version': 1, 'kind': 'PAMFormalBackupEvidenceV1', 'binding': BINDING, **evidence}),
                       encoding='utf-8')
    receipt.chmod(0o600)
    return receipt


def read(root, *, now=NOW):
    from pam.api.formal_backup_health import read_formal_backup

    return read_formal_backup(root, **BINDING, now=now)


def test_cutover_recovery_is_historical_and_lanes_are_pending(tmp_path):
    write_receipt(tmp_path, initial=INITIAL)
    result = read(tmp_path)

    assert result['initial'] == {'status': 'VERIFIED', 'captured_at': '2026-11-25T19:41:47+08:00',
                                 'restored_at': '2026-11-25T19:43:26+08:00', 'restored_tables': 139,
                                 'database_guards': 691}
    for lane in ('daily', 'restore', 'independent'):
        assert result[lane] == {'status': 'PENDING', 'checked_at': None}
    assert DIGEST not in json.dumps(result)


def test_absent_report_has_no_verified_claims(tmp_path):
    for root in (None, tmp_path):
        assert all(row['status'] == 'PENDING' for row in read(root).values())


@pytest.mark.parametrize('change', [
    {'retrieval_source': 'same-server'}, {'ciphertext_verified_at_each_transfer': False},
    {'cutover_at': '2026-11-25T19:43:00+08:00'}, {'restored_tables_exact': True},
    {'captured_at': '2026-11-25T19:41:47'}, {'ciphertext_sha256': '0' * 64},
    {'private_path': '/private/identity'},
])
def test_initial_requires_closed_valid_proof(tmp_path, change):
    write_receipt(tmp_path, initial={**INITIAL, **change})
    result = read(tmp_path)
    assert result['initial']['status'] == 'UNKNOWN'
    assert result['initial']['restored_at'] is None
    assert result['daily']['status'] == 'PENDING'


def test_routine_lanes_only_report_actual_digest_bound_receipts(tmp_path):
    write_receipt(tmp_path, initial=INITIAL, daily=DAILY, restore=RESTORE, independent=INDEPENDENT)
    result = read(tmp_path)
    assert result['daily'] == {'status': 'VERIFIED', 'checked_at': '2026-11-26T03:14:12+08:00'}
    assert result['restore'] == {'status': 'VERIFIED', 'checked_at': '2026-11-26T06:05:00+08:00'}
    assert result['independent'] == {'status': 'VERIFIED', 'checked_at': '2026-11-26T06:00:00+08:00'}


def test_bad_routine_proofs_leave_valid_lanes_readable(tmp_path):
    write_receipt(tmp_path, initial=INITIAL, daily=DAILY, restore={**RESTORE, 'ciphertext_sha256': DIGEST},
                  independent={**INDEPENDENT, 'finished_at': '2026-11-26T03:11:01+08:00'})
    result = read(tmp_path)
    assert result['initial']['status'] == 'VERIFIED'
    assert result['daily']['status'] == 'VERIFIED'
    assert result['restore'] == {'status': 'UNKNOWN', 'checked_at': None}
    assert result['independent'] == {'status': 'UNKNOWN', 'checked_at': None}


def test_outdated_and_failed_daily_runs_have_separate_states(tmp_path):
    write_receipt(tmp_path, initial=INITIAL, daily=DAILY, restore=RESTORE, independent=INDEPENDENT)
    later = datetime.fromisoformat('2026-11-27T05:00:00+08:00')
    result = read(tmp_path, now=later)
    assert result['daily'] == {'status': 'OVERDUE', 'checked_at': '2026-11-26T03:14:12+08:00'}
    assert result['restore']['status'] == result['independent']['status'] == 'PREVIOUS_VERIFIED'

    failed = {**DAILY, 'status': 'FAILED', 'ciphertext_sha256': None, 'ciphertext_bytes': None}
    write_receipt(tmp_path, initial=INITIAL, daily=failed, restore=RESTORE, independent=INDEPENDENT)
    result = read(tmp_path)
    assert result['daily']['status'] == 'FAILED'
    assert result['restore']['status'] == result['independent']['status'] == 'UNKNOWN'


def test_routine_requires_verified_formal_cutover_and_instance_binding(tmp_path):
    write_receipt(tmp_path, daily=DAILY, restore=RESTORE, independent=INDEPENDENT)
    assert read(tmp_path)['daily']['status'] == 'UNKNOWN'
    write_receipt(tmp_path, initial=INITIAL, daily=DAILY, binding={**BINDING, 'database': 'pam_formal_other'})
    assert all(row['status'] == 'UNKNOWN' for row in read(tmp_path).values())


@pytest.mark.parametrize('raw', [b'{"schema_version":1,"schema_version":1}', b'x' * 16385])
def test_bounded_strict_journal_leaves_all_lanes_unknown(tmp_path, raw):
    receipt = write_receipt(tmp_path, initial=INITIAL)
    receipt.write_bytes(raw)
    assert all(row['status'] == 'UNKNOWN' for row in read(tmp_path).values())


@pytest.mark.skipif(os.name != 'posix', reason='POSIX permissions and file types')
@pytest.mark.parametrize('unsafe', ['world-readable', 'writable-root', 'symlink', 'hardlink', 'fifo'])
def test_unprotected_report_cannot_be_treated_as_proof(tmp_path, unsafe):
    receipt = write_receipt(tmp_path, initial=INITIAL)
    if unsafe == 'world-readable':
        receipt.chmod(0o644)
    elif unsafe == 'writable-root':
        tmp_path.chmod(0o777)
    else:
        alternate = receipt.rename(tmp_path / 'alternate.json')
        if unsafe == 'symlink':
            receipt.symlink_to(alternate)
        elif unsafe == 'hardlink':
            receipt.hardlink_to(alternate)
        else:
            os.mkfifo(receipt, 0o600)
    assert all(row['status'] == 'UNKNOWN' for row in read(tmp_path).values())


@pytest.mark.parametrize('stage', ['export', 'encrypt', 'publish', 'restore', 'verify'])
def test_failure_stage_bound_to_failed_lane_and_round(tmp_path, stage):
    lane = 'restore' if stage in ('restore', 'verify') else 'daily'
    if lane == 'daily':
        write_receipt(tmp_path, initial=INITIAL, daily=dict(DAILY, status='FAILED',
                      ciphertext_sha256=None, ciphertext_bytes=None))
    else:
        write_receipt(tmp_path, initial=INITIAL, daily=DAILY, restore=dict(status='FAILED',
                      finished_at=RESTORE['finished_at'], ciphertext_sha256=DAILY['ciphertext_sha256']))
    failure = tmp_path / 'formal-backup-failure.json'
    for value, started, expected in [(stage, DAILY['started_at'], stage), (stage, 'stale', None),
            ('private /path', DAILY['started_at'], None),
            ('export' if lane == 'restore' else 'verify', DAILY['started_at'], None)]:
        failure.write_text(json.dumps(dict(stage=value, started_at=started, stderr='private')))
        failure.chmod(0o600)
        result = read(tmp_path)
        assert result[lane]['status'] == 'FAILED' and result[lane].get('failure_stage') == expected
        assert 'private' not in str(result)
    failure.write_text('{')
    assert read(tmp_path)[lane]['status'] == 'FAILED'
