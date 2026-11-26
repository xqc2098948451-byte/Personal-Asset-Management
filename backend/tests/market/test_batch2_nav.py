from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json
from unittest.mock import patch

import pytest

from pam.jobs.collection_context import worker_context
from pam.market import dividend_live_nav, gold_catalog, nav_collection_scope


def test_active_shares_stay_in_scope_on_weekends_and_holidays(strategy_disk):
    gold = next(code for code, share in gold_catalog.catalog()['shares'].items()
                if share['group'] == 'gold_qdii')
    active = {'021707', '016452', gold}
    with (patch.object(nav_collection_scope, 'collection_nav_codes', return_value=active),
          patch('pam.jobs.scheduler._check_context'),
          patch('pam.jobs.scheduler.commit_batch')):
        for day in (3, 7, 8):
            slot = datetime(2026, 10, day, 12, tzinfo=timezone.utc)
            with worker_context('gold-nav', slot, slot + timedelta(minutes=15), lambda: None):
                assert nav_collection_scope.scheduled_nav_codes(None, owner_ids=(1,), slot=slot) == active, slot.date()


def test_t1_and_t2_use_different_deadlines_after_holidays():
    from pam.market import nav_disclosure_policy
    from pam.market.funds import NAV_CONTRACTS

    latest = date(2026, 9, 29)
    at = datetime(2026, 10, 8, 16, tzinfo=timezone.utc) - timedelta(seconds=1)
    domestic = nav_disclosure_policy.evaluate(NAV_CONTRACTS['021707'], latest, at)
    qdii = nav_disclosure_policy.evaluate(NAV_CONTRACTS['016452'], latest, at)
    assert (domestic.status, domestic.reason) == ('STALE', 'NAV_DISCLOSURE_OVERDUE')
    assert (qdii.status, qdii.reason) == ('FRESH', 'NAV_DISCLOSURE_PENDING')
    overdue = nav_disclosure_policy.evaluate(NAV_CONTRACTS['016452'], latest, at + timedelta(days=2))
    assert (overdue.status, overdue.reason) == ('STALE', 'NAV_DISCLOSURE_OVERDUE')


def test_explicit_qdii_t1_disclosure_expires_before_t2():
    from pam.market import nav_disclosure_policy
    from pam.market.funds import NAV_CONTRACTS

    t2 = NAV_CONTRACTS['016452']
    t1 = replace(t2, metadata={'disclosure_cycle': {'rule': 'disclose open-day class NAV within T+1'}})
    latest = date(2026, 9, 29)
    at = datetime(2026, 10, 9, 10, tzinfo=timezone.utc)
    assert nav_disclosure_policy.evaluate(t1, latest, at).reason == 'NAV_DISCLOSURE_OVERDUE'
    assert nav_disclosure_policy.evaluate(t2, latest, at).reason == 'NAV_DISCLOSURE_PENDING'


def test_gold_qdii_unknown_policy_keeps_captured_date():
    from pam.market import gold_nav, nav_disclosure_policy

    code = next(code for code, share in gold_catalog.catalog()['shares'].items() if share['group'] == 'gold_qdii')
    captured = date(2026, 10, 8)
    result = nav_disclosure_policy.evaluate(gold_nav.resolve_contract(code), captured,
                                            datetime(2026, 10, 9, tzinfo=timezone.utc))
    assert (result.status, result.reason, result.as_of_date) == ('STALE', 'NAV_DISCLOSURE_POLICY_UNKNOWN', captured)


def test_dividend_parser_rejects_conflicting_rows_for_one_date():
    body = '''
    <span id="sp_fundCode">123456</span><span id="sp_fundName">红利基金</span>
    <section id="isShowClassification1">
      A类(123456)<span><a href="list_net_classification.do?fundCode=123456&amp;classification=2030-0001">历史</a></span>
      <table>
        <tr><th>估值日期</th><th>单位净值</th><th>累计净值</th></tr>
        <tr><td>2026-11-20</td><td>1.2</td><td>1.4</td></tr>
        <tr><td>2026-11-20</td><td>1.3</td><td>1.4</td></tr>
      </table>
    </section>'''.encode()
    with pytest.raises(ValueError, match='DIVIDEND_DETAIL_NAV_CONFLICT'):
        dividend_live_nav.parse_detail(body, parent='123456', fund_id='1', observed_on=date(2026, 11, 21))


def test_older_response_never_reports_latest_advance(strategy_disk, tmp_path):
    from pam.core.transactions import run_short_write
    from pam.market.confirmed_funds import catalog, parse_eid_nav
    from pam.market.evidence import BodyStore, archive
    from pam.market.fund_live_collectors import LiveFundCollectors
    from pam.market.fund_live_nav import resolve_live_nav_contract
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.models import SourceValidationRecord
    from pam.market.observations import select_latest
    from pam.market.registry import register_source
    from pam.market.retention import OwnerRegistry, Policy, configure_policy

    configure_policy(Policy(version='UDR004-v1'))
    scope = catalog()
    code = next(code for code in scope['required_cny_nav_codes'] if code not in NAV_CONTRACTS)
    contract = resolve_live_nav_contract(code)
    binding = scope['shares'][code]['nav']
    source = run_short_write(lambda: register_source(contract.spec))
    cutoff = date(2026, 11, 20)
    older = date(2026, 11, 19)
    store = BodyStore(tmp_path / 'raw-bodies')
    collector = LiveFundCollectors(store, OwnerRegistry(), scope_checker=lambda *_: None,
                                   clock=lambda: datetime(2026, 11, 20, 12, tzinfo=timezone.utc))

    def publish(day):
        body = json.dumps({'aaData': [{
            'code': code, 'valuationDate': day.isoformat(), 'shareNetValue': '1.2',
            'totalNetValue': '1.3', 'fund': {'idStr': binding['eid_fund_id']},
            'classification': {'code': binding['eid_classification']},
            'shortName': binding['eid_raw_share_name'],
        }]}).encode()
        nav = parse_eid_nav(code, body, start=older, end=cutoff, observed_on=cutoff)
        raw = archive(source, store, body, fetched_at=datetime(2026, 11, 20, 12, tzinfo=timezone.utc),
                      mime_type='application/json', request_path=contract.spec.paths[0],
                      parser_version=contract.parser, as_of_date=day)
        return collector._publish_nav(None, contract, nav, source, raw)[1]

    with patch.object(collector, '_batch', side_effect=lambda _ctx, _key, _source, operation, **_:
                      run_short_write(operation)):
        assert publish(cutoff) == 'NAV_LATEST_ADVANCED'
        assert publish(older) == 'NAV_HISTORICAL_BACKFILL'
        assert publish(older) == 'NAV_OLDER_DATE_RETURNED'
        assert publish(cutoff) == 'NAV_UNCHANGED_RECHECK'
    assert select_latest(source.pk, contract.key).rows[0].as_of_date == cutoff
    advances = SourceValidationRecord.objects.filter(source=source, new_data_date__isnull=False)
    assert list(advances.values_list('new_data_date', flat=True)) == [cutoff]
