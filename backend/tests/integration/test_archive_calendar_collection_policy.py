"""Paired archive policy evidence must never borrow the installed runtime policy."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from threading import Barrier

import pytest

from pam.backup import split_all_sources_contract as contract
from pam.backup import split_contract as personal
from pam.backup.restore import RestoreInvalid
from pam.jobs import calendar_collection_policy as policy


SLOT = datetime(2026, 11, 9, 10, tzinfo=timezone.utc)
CUTOFF = SLOT + timedelta(hours=2)
EFFECTIVE = '2026-11-08T00:00:00+00:00'


@pytest.fixture(autouse=True)
def isolated_live_policy(monkeypatch):
    monkeypatch.setattr(policy, '_value', None)
    monkeypatch.setattr(policy, '_binding', None)


def settings_archive(effective=EFFECTIVE):
    return {'jobs_systemsetting': dict(columns=['key', 'version', 'value', 'updated_at'],
        rows=[[policy.KEY, 1, json.dumps(policy.expected_manifest(effective)),
               '2026-11-08 00:00:00']])}


def market_archive(minutes=20, *, result_minutes=None):
    tables = {table: dict(columns=list(columns), rows=[])
              for table, columns in contract.TABLES.items()}
    tables['market_fundreturnattempt']['rows'] = [
        ['1' * 32, 'eid.csrc.gov.cn/report', SLOT.isoformat(),
         (SLOT + timedelta(minutes=minutes)).isoformat()]]
    if result_minutes is not None:
        tables['market_fundreturnresult']['rows'] = [[
            '2' * 32, '1' * 32, 'UNCHANGED', 'FUND_RETURN_UNCHANGED', None,
            (SLOT + timedelta(minutes=result_minutes)).isoformat(), None]]
    return tables


def validate(tables, paired):
    contract.validate_semantics(tables, CUTOFF.isoformat(), paired)


@pytest.mark.parametrize('paired', [None, {}, {'jobs_systemsetting': {
    'columns': ['key', 'version', 'value', 'updated_at'], 'rows': []}}])
def test_missing_archive_policy_cannot_borrow_live_fifty_minutes(paired):
    policy.install_policy(policy.expected_manifest(EFFECTIVE))
    with pytest.raises(RestoreInvalid):
        validate(market_archive(), paired)


def test_archive_own_fifty_minutes_works_without_live_policy():
    validate(market_archive(result_minutes=49), settings_archive())
    assert not policy.enabled()


def test_archive_effective_from_overrides_mismatching_live_policy():
    policy.install_policy(policy.expected_manifest('2026-11-10T00:00:00+00:00'))
    validate(market_archive(), settings_archive())
    policy._value = policy.expected_manifest(EFFECTIVE)
    with pytest.raises(RestoreInvalid):
        validate(market_archive(), settings_archive('2026-11-10T00:00:00+00:00'))


@pytest.mark.parametrize('live', [None, EFFECTIVE])
def test_historical_short_attempts_remain_valid_without_archive_policy(live):
    if live:
        policy.install_policy(policy.expected_manifest(live))
    validate(market_archive(14), None)


def test_result_deadline_uses_archive_policy_without_live_policy():
    with pytest.raises(RestoreInvalid):
        validate(market_archive(1, result_minutes=50), settings_archive())


@pytest.mark.parametrize('minutes', [1, 20])
@pytest.mark.parametrize('change', ['columns', 'duplicate-row', 'version', 'bool-version',
    'wrong-key', 'json', 'json-object', 'duplicate-json-key', 'updated-after-cutoff',
    'updated-invalid', 'profile', 'rc', 'month', 'extra-field', 'effective'])
def test_invalid_archive_policy_is_rejected(change, minutes):
    paired = settings_archive()
    table = paired['jobs_systemsetting']; row = table['rows'][0]
    if change == 'columns': table['columns'] = ['key', 'version', 'updated_at', 'value']
    elif change == 'duplicate-row': table['rows'].append(deepcopy(row))
    elif change == 'version': row[1] = 2
    elif change == 'bool-version': row[1] = True
    elif change == 'wrong-key': row[0] += '-typo'
    elif change == 'json': row[2] = '{'
    elif change == 'json-object': row[2] = json.loads(row[2])
    elif change == 'duplicate-json-key': row[2] = row[2][:-1] + ', "heavy_seconds":3000}'
    elif change == 'updated-after-cutoff': row[3] = (CUTOFF + timedelta(seconds=1)).isoformat()
    elif change == 'updated-invalid': row[3] = 'invalid'
    else:
        value = json.loads(row[2])
        field = {'profile': 'profile_sha256', 'rc': 'rc_manifest_sha256',
                 'month': 'month_sha256', 'extra-field': 'extra',
                 'effective': 'effective_from_utc'}[change]
        value[field] = 'unreviewed'
        row[2] = json.dumps(value)
    policy.install_policy(policy.expected_manifest(EFFECTIVE))
    if change == 'wrong-key' and minutes == 1:
        # Unrelated system settings cannot activate policy; old short rows stay valid.
        validate(market_archive(minutes), paired)
        return
    with pytest.raises(RestoreInvalid):
        validate(market_archive(minutes), paired)


@pytest.mark.parametrize('status', ['SUCCEEDED', 'UNCHANGED'])
def test_archive_policy_rejects_new_success_at_fifty_minute_boundary(status):
    tables = market_archive(1, result_minutes=50)
    tables['market_fundreturnresult']['rows'][0][2] = status
    with pytest.raises(RestoreInvalid):
        validate(tables, settings_archive())
    assert not policy.enabled()


def test_archive_preserves_failed_audit_completion_after_window():
    tables = market_archive(1, result_minutes=60)
    tables['market_fundreturnresult']['rows'][0][2] = 'FAILED'
    validate(tables, settings_archive())


def test_legacy_result_completion_semantics_do_not_borrow_live_policy():
    policy.install_policy(policy.expected_manifest(EFFECTIVE))
    # Legacy completion had no upper bound; only claims must remain below 900s.
    validate(market_archive(1, result_minutes=60), None)
    validate(market_archive(1, result_minutes=60),
             settings_archive('2026-11-10T00:00:00+00:00'))


def test_raw_sql_personal_projection_preserves_json_text_and_naive_utc():
    with sqlite3.connect(':memory:') as database:
        for table, columns in personal.TABLES.items():
            database.execute('CREATE TABLE "' + table + '" (' +
                             ','.join('"' + column + '" TEXT' for column in columns) + ')')
        # Match Django's real SQLite storage: integer version, JSON text, naive UTC.
        database.execute('DROP TABLE jobs_systemsetting')
        database.execute('CREATE TABLE jobs_systemsetting '
                         '(key TEXT, version INTEGER, value TEXT, updated_at TEXT)')
        database.execute('INSERT INTO jobs_systemsetting VALUES (?, ?, ?, ?)',
                         settings_archive()['jobs_systemsetting']['rows'][0])
        paired = personal.projection(database)
    validate(market_archive(), paired)


def test_archive_context_restores_nested_and_exception_state():
    from pam.backup.fund_returns import archive_policy_context
    policy.install_policy(policy.expected_manifest(EFFECTIVE))
    installed = policy._value
    with archive_policy_context(None, CUTOFF):
        assert policy.window_seconds('fund-returns', SLOT) == 900
        with pytest.raises(RuntimeError):
            with archive_policy_context(settings_archive(), CUTOFF):
                assert policy.window_seconds('fund-returns', SLOT) == 3000
                raise RuntimeError('validation aborted')
        assert policy.window_seconds('fund-returns', SLOT) == 900
    assert policy.window_seconds('fund-returns', SLOT) == 3000
    assert policy._value is installed


def test_concurrent_archive_contexts_are_isolated():
    from pam.backup.fund_returns import archive_policy_context
    barrier = Barrier(2)
    def read(paired):
        with archive_policy_context(paired, CUTOFF):
            barrier.wait(timeout=5)
            return policy.window_seconds('fund-returns', SLOT)
    with ThreadPoolExecutor(max_workers=2) as executor:
        old = executor.submit(read, None)
        new = executor.submit(read, settings_archive())
        assert (old.result(), new.result()) == (900, 3000)
    assert not policy.enabled()


@pytest.mark.parametrize('live,archived,valid', [
    (None, EFFECTIVE, True),
    (EFFECTIVE, None, False),
    ('2026-11-10T00:00:00+00:00', EFFECTIVE, True),
    (EFFECTIVE, '2026-11-10T00:00:00+00:00', False),
])
def test_product_summary_fee_claim_uses_its_archive_policy(live, archived, valid):
    if live:
        policy.install_policy(policy.expected_manifest(live))
    tables = market_archive(1)
    tables['market_fundproductsummaryattempt']['rows'] = [[
        '3' * 32, '017641', '2026-11-09',
        (SLOT + timedelta(minutes=20)).isoformat(), SLOT.isoformat()]]
    tables['market_fundproductsummaryresult']['rows'] = [[
        '4' * 32, '3' * 32, 'FAILED', 'EID_SUMMARY_UNAVAILABLE',
        (SLOT + timedelta(minutes=60)).isoformat(), None]]
    paired = settings_archive(archived) if archived else None
    if valid:
        validate(tables, paired)
    else:
        with pytest.raises(RestoreInvalid):
            validate(tables, paired)


@pytest.mark.parametrize('key',['dividend-metadata/009051','gold-metadata/detail/000307'])
def test_weekly_profile_archive_enforces_original_fifteen_minute_window(key):
    good=market_archive(minutes=2,result_minutes=14)
    good['market_fundreturnattempt']['rows'][0][1]=key
    validate(good,settings_archive())
    late=market_archive(minutes=2,result_minutes=15)
    late['market_fundreturnattempt']['rows'][0][1]=key
    with pytest.raises(RestoreInvalid):
        validate(late,settings_archive())
