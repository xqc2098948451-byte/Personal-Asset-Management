"""Exact dividend NAV publication on the migrated market database."""
from datetime import datetime, timezone
from datetime import timedelta
import sqlite3
import pytest

from pam.backup import split_all_sources_contract as backup_contract
from pam.backup.split_contract import projection as personal_projection
from pam.market.dividend_live_collection import run_collection
from pam.market.dividend_live_nav import catalog, new_codes, resolve_contract
from pam.market.http import PublicResponse
from pam.market.observations import select_latest
from tests.collector.test_retention_foundation import env, market_template


SLOT = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)


def detail(parent, value='1.2345'):
    identity = catalog()
    name = identity['parents'][parent]['fund_name']
    sections = []
    for number, (code, row) in enumerate(sorted(identity['shares'].items()), 1):
        if row['parent_code'] != parent:
            continue
        sections.append(
            f'<div id="isShowClassification{number}"><table>'
            f'<tr><td>净值日报{row["share_name"]}({code})</td><td>'
            f'<a href="list_net_classification.do?fundCode={parent}&amp;classification={row["classification"]}">更多</a>'
            '</td></tr><tr><td>估值日期</td><td>单位净值</td><td>累计净值</td></tr>'
            f'<tr><td>2026-11-06</td><td>{value}</td><td>1.5000</td></tr></table></div>')
    return (f'<span id="sp_fundCode">{parent}</span><span id="sp_fundName">{name}</span>'
            + ''.join(sections)).encode()


class Reader:
    blocked = False

    def __init__(self, body, at=SLOT):
        self.body = body
        self.at = at
        self.calls = 0

    def get(self, request, *, guard):
        guard()
        self.calls += 1
        return PublicResponse(self.body, {'content-type': 'text/html'},
                              request.url.replace('https://', 'http://', 1), self.at)


def test_parent_fetch_publishes_exact_shares_and_preserves_conflict(env, monkeypatch):
    from pam.market import dividend_live_scope
    from pam.market.models import Observation, RetentionPin

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    from pam.market import dividend_live_collection
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    first = Reader(detail('009051'))
    outcome = run_collection(slot=SLOT, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=first)
    assert outcome['attempted'] == 1 and outcome['accepted'] == 3 and outcome['failed'] == 0
    assert first.calls == 1 and Observation.objects.count() == 3
    for code in ('009051', '009052', '022925'):
        contract = resolve_contract(code)
        row = Observation.objects.get(source__identifier=contract.spec.identifier)
        row.clean()
        selected = select_latest(row.source_id, contract.key)
        assert selected.status == 'ACCEPTED' and selected.rows[0].pk == row.pk
    assert RetentionPin.objects.filter(owner_id='wu013-fund-nav').count() >= 3

    cutoff = (SLOT + timedelta(days=1)).isoformat()
    with sqlite3.connect(env['db']) as db:
        personal = personal_projection(db)
        tables = backup_contract.select_projection(db, cutoff, personal)[0]
    backup_contract.validate_semantics(tables, cutoff, personal)
    backup_contract.validate_body_provenance(tables, env['store'].read, cutoff)

    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: later)
    changed = Reader(detail('009051', '1.3333'), at=later)
    outcome = run_collection(slot=later, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=changed)
    assert outcome['failed'] == 1
    contract = resolve_contract('009051')
    row = Observation.objects.get(source__identifier=contract.spec.identifier, payload__unit_nav='1.2345')
    assert select_latest(row.source_id, contract.key).status == 'CONFLICT'


def test_publication_keeps_wire_guard_outside_short_write(env, monkeypatch):
    """The real job's wire guard checks its fence in an outermost short write."""
    from django.db import connection
    from pam.core.transactions import run_short_write, require_short_write_transaction
    from pam.market import dividend_live_collection, dividend_live_scope
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.models import Observation

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    checks = []

    def wire_guard():
        assert not connection.in_atomic_block, 'Wire checks must precede publication.'
        run_short_write(lambda: checks.append('wire'))

    def writing():
        require_short_write_transaction()
        checks.append('write')

    outcome = run_collection(slot=SLOT, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=wire_guard, write_guard=writing,
        transport=Reader(detail('009051')))
    assert outcome['failed'] == 0 and outcome['accepted'] == 3
    assert DividendDataRevision.objects.filter(kind='PROFILE').count() == 1
    assert Observation.objects.count() == 3
    assert FundReturnResult.objects.get().status == 'SUCCEEDED'
    assert 'wire' in checks and 'write' in checks


@pytest.mark.parametrize('phase', ('begin', 'commit'))
def test_transient_sqlite_lock_after_response_retries_save_without_refetch(env, monkeypatch, phase):
    from django.db import OperationalError, connection
    from pam.market import dividend_data_store, dividend_live_collection, dividend_live_scope
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    from pam.market.models import Observation

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    holder = sqlite3.connect(env['db'])
    lock_errors = []

    class LockedResponse(Reader):
        def get(self, request, *, guard):
            response = super().get(request, guard=guard)
            if phase == 'begin':
                holder.execute('BEGIN IMMEDIATE')
            return response

    def release_after_busy(execute, sql, params, many, context):
        try:
            return execute(sql, params, many, context)
        except OperationalError as exc:
            if holder.in_transaction and sql == 'BEGIN IMMEDIATE':
                lock_errors.append(exc.__cause__.sqlite_errorcode)
                holder.rollback()
            raise

    if phase == 'commit':
        publish = dividend_data_store.publish_revision
        commit = connection.commit

        def hold_shared_read(*args, **kwargs):
            holder.execute('BEGIN')
            holder.execute('SELECT id FROM market_dividenddatarevision').fetchone()
            return publish(*args, **kwargs)

        def release_after_commit_busy():
            try:
                return commit()
            except OperationalError as exc:
                if holder.in_transaction:
                    lock_errors.append(exc.__cause__.sqlite_errorcode)
                    holder.rollback()
                raise

        monkeypatch.setattr(dividend_data_store, 'publish_revision', hold_shared_read)
        monkeypatch.setattr(connection, 'commit', release_after_commit_busy)

    reader = LockedResponse(detail('009051'))
    with connection.cursor() as cursor:
        previous_timeout = cursor.execute('PRAGMA busy_timeout').fetchone()[0]
        cursor.execute('PRAGMA busy_timeout=5')
    try:
        with connection.execute_wrapper(release_after_busy):
            outcome = run_collection(slot=SLOT, codes=new_codes(), store=env['store'],
                owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=reader)
    finally:
        holder.close()
        with connection.cursor() as cursor:
            cursor.execute(f'PRAGMA busy_timeout={previous_timeout}')
    assert lock_errors == [sqlite3.SQLITE_BUSY]
    assert outcome['accepted'] == 3 and outcome['failed'] == 0
    assert reader.calls == FundReturnAttempt.objects.count() == FundReturnResult.objects.count() == 1
    assert FundReturnResult.objects.get().status == 'SUCCEEDED'
    assert Observation.objects.count() == 3
    assert DividendDataRevision.objects.filter(kind='PROFILE').count() == 1


def test_nav_evidence_save_rechecks_fence_after_database_contention(env, monkeypatch):
    from django.db import OperationalError, connection
    from pam.market import dividend_live_collection as collector, dividend_live_scope
    from pam.market.fund_return_models import FundReturnEvidence
    from pam.market.models import Observation, RawMarketEvidence

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT)
    holder = sqlite3.connect(env['db'])
    archive, revoked = collector.archive, False

    def hold_before_archive(*args, **kwargs):
        holder.execute('BEGIN IMMEDIATE')
        return archive(*args, **kwargs)

    def revoke_after_busy(execute, sql, params, many, context):
        nonlocal revoked
        try:
            return execute(sql, params, many, context)
        except OperationalError as exc:
            if holder.in_transaction and sql == 'BEGIN IMMEDIATE':
                assert exc.__cause__.sqlite_errorcode == sqlite3.SQLITE_BUSY
                holder.rollback()
                revoked = True
            raise

    def writing():
        if revoked:
            raise ValueError('TEST_DATABASE_FENCE_LOST')

    monkeypatch.setattr(collector, 'archive', hold_before_archive)
    reader = Reader(detail('009051'))
    with connection.cursor() as cursor:
        previous_timeout = cursor.execute('PRAGMA busy_timeout').fetchone()[0]
        cursor.execute('PRAGMA busy_timeout=5')
    try:
        with connection.execute_wrapper(revoke_after_busy), pytest.raises(ValueError, match='TEST_DATABASE_FENCE_LOST'):
            run_collection(slot=SLOT, codes=new_codes(), store=env['store'], owners=env['owners'],
                guard=lambda: None, write_guard=writing, transport=reader)
    finally:
        holder.close()
        with connection.cursor() as cursor:
            cursor.execute(f'PRAGMA busy_timeout={previous_timeout}')
    assert revoked and reader.calls == FundReturnEvidence.objects.count() == 1
    assert not RawMarketEvidence.objects.exists() and not Observation.objects.exists()


@pytest.mark.parametrize('failure', ('expired', 'fence_lost'))
def test_profile_save_rechecks_window_and_database_fence(env, monkeypatch, failure):
    from pam.market import dividend_live_collection as c, dividend_live_scope, dividend_data_store as d
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.models import Observation

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    clock, revoked = [SLOT], [False]
    monkeypatch.setattr(c, 'utc_now', lambda: clock[0])
    publish = d.publish_revision

    def change_after_precheck(*args, **kwargs):
        if failure == 'expired':
            clock[0] = SLOT + timedelta(minutes=15)
        else:
            revoked[0] = True
        return publish(*args, **kwargs)

    def writing():
        if revoked[0]:
            raise ValueError('TEST_DATABASE_FENCE_LOST')

    monkeypatch.setattr(d, 'publish_revision', change_after_precheck)
    run = lambda: run_collection(slot=SLOT, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=lambda: None, write_guard=writing,
        transport=Reader(detail('009051')))
    if failure == 'fence_lost':
        with pytest.raises(ValueError, match='TEST_DATABASE_FENCE_LOST'):
            run()
    else:
        assert run()['failed'] == 1
    assert not DividendDataRevision.objects.exists()
    assert not Observation.objects.exists()


def test_daily_plan_excludes_inactive_parents_even_if_profile_is_due():
    from datetime import datetime, timedelta, timezone
    from pam.market.nav_collection_scope import parent_nav_plan

    slot = datetime(2026, 11, 14, 10, tzinfo=timezone.utc)
    parents = ['010000', '010001', '010002', '010003', '010004']
    shares = {p: {'parent_code': p} for p in parents}
    checks = {parents[0]: (slot - timedelta(hours=1), False),
              parents[1]: (slot - timedelta(days=1), True),
              parents[2]: (slot - timedelta(days=7), True),
              parents[3]: (slot - timedelta(days=1), False)}
    assert parent_nav_plan(parents, shares, {parents[1]}, checks, slot) == {
        parents[1]: {parents[1]}}


def test_empty_nav_scope_skips_profile_then_fetches_only_the_selected_share(env, monkeypatch):
    from pam.market import dividend_live_collection, dividend_live_scope
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.models import Observation

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    now = SLOT
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: now)

    def run(selected):
        # The first (inactive) share is malformed, while the selected one is valid.
        reader = Reader(detail('009051').replace(b'<td>1.2345</td>', b'<td>bad NAV</td>', 1), at=now)
        result = run_collection(slot=now, codes=new_codes(), store=env['store'],
            owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=reader,
            selected_codes=selected)
        return result, reader.calls

    initial, calls = run(set())
    assert initial['profiles'] == calls == 0 and initial['accepted'] == 0
    assert DividendDataRevision.objects.filter(kind='PROFILE').count() == 0
    assert Observation.objects.count() == 0
    now += timedelta(hours=1)
    skipped, calls = run(set())
    assert skipped['targets'] == skipped['profiles'] == calls == 0
    now += timedelta(hours=1)
    active, calls = run({'009052'})
    assert active['targets'] == active['accepted'] == calls == 1
    assert Observation.objects.get().payload['instrument'] == '009052'


def test_weekly_profile_and_scoped_nav_publish_independently(env, monkeypatch):
    from pam.market import dividend_live_collection, dividend_live_scope
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.models import Observation

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    reader = Reader(detail('009051'), at=SLOT)
    args = dict(slot=SLOT, codes=new_codes(), store=env['store'], owners=env['owners'],
                guard=lambda: None, write_guard=lambda: None, transport=reader)
    empty = run_collection(**args, work='nav', selected_codes=set())
    assert empty['attempted'] == reader.calls == 0
    active = run_collection(**args, work='nav', selected_codes={'009052'})
    assert active['accepted'] == 1 and not DividendDataRevision.objects.exists()
    weekly = run_collection(**args, work='metadata')
    assert weekly['profiles'] == 1 and weekly['attempted'] == 0 and reader.calls == 1
    assert DividendDataRevision.objects.filter(kind='PROFILE').count() == 1
    assert Observation.objects.count() == 1


@pytest.mark.parametrize('newer', [False, True])
def test_offline_shifted_profile_replay_preserves_failure_and_newer_details(env, monkeypatch, newer):
    from pam.market import archive_replay, dividend_live_scope, dividend_fee_scope, dividend_live_collection
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    from pam.market.models import Observation
    from tests.unit.test_dividend_live_pipeline import shifted_detail

    body = shifted_detail().encode()
    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('007466',))
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    args = dict(slot=SLOT, codes=new_codes(), store=env['store'], owners=env['owners'],
                guard=lambda: None, write_guard=lambda: None, work='metadata', transport=Reader(body))
    with monkeypatch.context() as old:
        def reject(*args, **kwargs):
            raise ValueError('DIVIDEND_SHARE_IDENTITY_CHANGED')
        old.setattr('pam.market.dividend_live_nav.verified_detail', reject)
        assert run_collection(**args)['failed'] == 1
    failure = FundReturnResult.objects.get(status='FAILED')
    assert failure.reason == 'FUND_RETURN_DIVIDEND_PARSE_FAILED'
    if newer:
        later = SLOT + timedelta(hours=1)
        monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: later)
        assert run_collection(**dict(args, slot=later, transport=Reader(detail('007466'), later)))['profiles'] == 1
    for scope in (dividend_live_scope, dividend_fee_scope):
        monkeypatch.setattr(scope, 'enabled', lambda: True)
        monkeypatch.setattr(scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(archive_replay.dividend, 'utc_now', lambda: SLOT + timedelta(hours=2))
    monkeypatch.setattr('pam.market.eid_transport.EIDHTTP.get', lambda *a, **kw: pytest.fail('unexpected HTTP'))
    for count in (0 if newer else 1, 0):
        result = archive_replay.replay_archived_parses(store=env['store'], guard=lambda: None)
        assert result['dividend']['published'] == count
    saved = DividendDataRevision.objects.get(kind='PROFILE', key='007466')
    saved.clean()
    assert saved.payload['unadmitted_share_codes'] == ([] if newer else ['032123'])
    assert (saved.evidence_id == failure.evidence_id) == (not newer)
    assert not Observation.objects.exists()
    assert FundReturnAttempt.objects.count() == 1 + int(newer)
    failure.refresh_from_db()
    assert failure.status == 'FAILED' and env['store'].read(failure.evidence.body_id) == body


def test_split_nav_keeps_valid_sibling_when_another_exact_share_is_malformed(env,monkeypatch):
    from pam.market import dividend_live_collection as collector, dividend_live_scope
    from pam.market.models import Observation
    monkeypatch.setattr(dividend_live_scope,'slot_parents',lambda slot:('009051',))
    monkeypatch.setattr(collector,'utc_now',lambda:SLOT)
    reader=Reader(detail('009051').replace(b'<td>1.2345</td>',b'<td>invalid</td>',1),at=SLOT)
    result=run_collection(slot=SLOT,codes=new_codes(),store=env['store'],owners=env['owners'],
        guard=lambda:None,write_guard=lambda:None,transport=reader,work='nav',selected_codes={'009051','009052'})
    assert result['failed']==result['accepted']==reader.calls==1
    assert Observation.objects.get().payload['instrument']=='009052'
