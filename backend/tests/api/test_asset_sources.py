"""Offline accepted source planes must never masquerade as valuation inputs."""
import json
from datetime import date, datetime, timezone

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.collector.test_purchase_constraints import publish as publish_constraints
from tests.integration.test_wu017_bond_quotes import publish as publish_quotes
from .test_asset_contracts import url


@pytest.fixture
def accepted_pool(asset_publication):
    return publish_constraints(asset_publication)


def test_pool_preserves_accepted_coverage_and_owner_evidence(accepted_pool, asset_browser):
    with CaptureQueriesContext(connection) as queries:
        body = asset_browser.get(url('equity/fund-pool') + '?limit=100').json()
    assert all('django_session' in q['sql'] for q in queries if q['sql'].lstrip().upper().startswith(
        ('INSERT ', 'UPDATE ', 'DELETE ', 'REPLACE ')))
    data = body['data']
    assert data['coverage']['complete'] is True and data['coverage']['state'] == 'COMPLETE'
    assert data['constraint_source']['coverage'] == 'COMPLETE'
    assert data['constraint_source']['coverage_basis'] == 'ACCEPTED_WU016_PAYLOAD_MANIFEST'
    assert data['snapshot_version'] and data['manifest_hash'] and data['official_dates']
    assert data['evaluated_at'] is None
    assert data['evaluated_at_reason'] == 'EVALUATION_TIMESTAMP_NOT_PERSISTED'
    assert data['source_snapshot_created_at'] == '2026-10-19T18:00:00+00:00'
    assert data['assessment_cutoff'] == data['publication_version_date'] == '2026-10-18'
    assert body['pagination']['count'] == 55
    rows = data['members']
    assert len(rows) == 55
    policy = [m for m in rows if m['direct_sales_evidence_basis'] == 'OWNER_POLICY_DEFAULT']
    assert len(policy) == 13
    assert all(m['policy_id'] == 'OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1' for m in policy)
    assert all(m['official_source_claim'] is False for m in policy)
    assert all(m['used_in_current_run'] is False for m in rows)
    assert all(m['candidate_nav']['value'] is None and m['candidate_nav']['used_in_current_run'] is False for m in rows)
    assert all(m['candidate_nav']['status'] == 'NOT_AVAILABLE' for m in rows if m['currency'] != 'CNY')
    assert sum(m['purchase_status'] == 'LIMITED' for m in rows) == 23
    assert all(m['business_state'] != 'INELIGIBLE' for m in rows if m['purchase_status'] == 'LIMITED')
    assert all(m['purchase_status'] == 'SUSPENDED' for m in rows if m['business_state'] == 'TEMPORARY_CURRENT_EXCLUSION')
    required = {'share_code', 'parent_code', 'share_class', 'currency', 'target_index', 'business_state',
        'direct_sales_eligibility', 'direct_sales_evidence_basis', 'availability_evidence_basis',
        'purchase_status', 'limit_text', 'limit_unit', 'effective_date', 'source_date', 'checked_at',
        'fetched_at', 'policy_id', 'policy_version', 'provenance_category', 'valuation_input_binding', 'candidate_nav'}
    assert all(required <= row.keys() for row in rows)
    for forbidden in ('raw_body', 'private-bodies', 'source_record_json', 'source_metadata_json', 'issuerAcct'):
        assert forbidden not in json.dumps(body)


@pytest.mark.parametrize('bucket', ['sp500', 'nasdaq100'])
def test_pool_stable_pages_and_bucket_selection(accepted_pool, asset_browser, bucket):
    first = asset_browser.get(url('equity/fund-pool') + '?bucket=' + bucket + '&limit=1').json()
    second = asset_browser.get(url('equity/fund-pool') + '?bucket=' + bucket + '&limit=1&offset=1').json()
    assert first['data']['members'][0]['share_code'] < second['data']['members'][0]['share_code']
    assert first['data']['members'][0]['target_index'] == bucket
    assert first['pagination']['count'] > 1


def test_unavailable_pool_never_claims_complete(asset_publication, asset_browser):
    data = asset_browser.get(url('equity/fund-pool')).json()['data']
    assert data['coverage']['complete'] is False
    assert data['coverage']['state'] == 'NOT_EVALUATED'


def test_partial_pool_never_claims_complete(accepted_pool, asset_browser, monkeypatch):
    from pam.market.models import FundUniverseSnapshot
    original = FundUniverseSnapshot.from_db.__func__
    def partial(cls, db, field_names, values):
        row = original(cls, db, field_names, values)
        row.coverage_state = 'PARTIAL'
        return row
    monkeypatch.setattr(FundUniverseSnapshot, 'from_db', classmethod(partial))
    response = asset_browser.get(url('equity/fund-pool'))
    assert response.status_code == 200
    assert response.json()['data']['coverage']['complete'] is False


def test_pool_coverage_recognizes_scope_correction_of_legacy_pending_notice(accepted_pool, asset_browser, monkeypatch):
    from types import SimpleNamespace
    from django.db.models import F
    from pam.core.transactions import run_short_write
    from pam.market import fund_disclosure_store as store
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION, DUAL_CHANNEL_PARSER_VERSION
    from pam.market.models import MarketState

    payload = dict(parent_code='006479', instance_id='scope-fixture', source_date='2026-11-30', events=[])
    records = [SimpleNamespace(pk='older', observed_at=datetime(2026, 11, 30, tzinfo=timezone.utc), payload_hash='a'*64, clean=lambda: None,
        payload={**payload, 'parser_version': DUAL_CHANNEL_PARSER_VERSION, 'parse_status': 'PENDING'})]
    monkeypatch.setattr(store, 'current_events', lambda **_: records)
    assert asset_browser.get(url('equity/fund-pool')).json()['data']['constraint_source']['coverage'] == (
        'PARTIAL_OR_UNAVAILABLE')
    records.append(SimpleNamespace(pk='corrected', observed_at=datetime(2026, 12, 1, tzinfo=timezone.utc), payload_hash='b'*64, clean=lambda: None,
        payload={**payload, 'parser_version': CURRENT_PARSER_VERSION, 'parse_status': 'IRRELEVANT',
                 'reason': 'OUTSIDE_CNY_QUERY_SCOPE'}))
    # The synthetic publication bypasses database triggers, so advance its generation explicitly.
    run_short_write(lambda: MarketState.objects.filter(pk=1).update(data_generation=F('data_generation') + 1))
    assert asset_browser.get(url('equity/fund-pool')).json()['data']['constraint_source']['coverage'] == 'COMPLETE'


def test_constraint_count_alone_cannot_certify_checkpoint_coverage(accepted_pool, asset_browser, monkeypatch):
    from pam.market.models import PurchaseConstraintObservation
    original = PurchaseConstraintObservation.from_db.__func__
    def altered(cls, db, field_names, values):
        row = original(cls, db, field_names, values)
        if 'payload' in row.__dict__:
            row.payload = row.payload | {'revision': 'f' * 64}
        return row
    monkeypatch.setattr(PurchaseConstraintObservation, 'from_db', classmethod(altered))
    response = asset_browser.get(url('equity/fund-pool') + '?limit=100')
    assert response.status_code == 200
    data = response.json()['data']
    assert len(data['members']) == 55
    assert data['constraint_source']['coverage'] == 'PARTIAL_OR_UNAVAILABLE'


def test_quotes_keep_sides_ytm_and_exact_identity_binding(asset_publication, asset_browser):
    e = asset_publication
    first = publish_quotes(e, buy='101.25', sell='99.125')
    with CaptureQueriesContext(connection) as queries:
        response = asset_browser.get(url('bonds/quotes'))
    assert all('django_session' in q['sql'] for q in queries if q['sql'].lstrip().upper().startswith(
        ('INSERT ', 'UPDATE ', 'DELETE ', 'REPLACE ')))
    assert response.status_code == 200
    row = response.json()['data'][0]
    assert row['instrument_code'] == '999000'
    assert row['coverage'] == {'scope': 'ADMITTED_CURRENT_QUOTE_SIDES',
        'available_sides': ['CLIENT_BUY', 'CLIENT_SELL'], 'full_market_coverage': 'NOT_ASSERTED'}
    assert row['client_buy_price']['value'] == '101.25'
    assert row['client_sell_price']['value'] == '99.125'
    for side in ('client_buy', 'client_sell'):
        assert row[side + '_ytm']['value'] is None
        assert row[side + '_ytm']['origin'] == 'SYSTEM_CALCULATED'
        assert row[side + '_ytm']['status'] == 'NOT_EVALUATED'
        assert row[side + '_ytm']['reason'] == 'CURRENT_CONVENTIONS_UNPROVEN'
        assert row[side + '_price']['used_in_current_run'] is False
    assert row['used_in_current_run'] is False
    serialized = json.dumps(response.json())
    for forbidden in ('issuerAcct', 'trade_url', 'buy_action', 'sell_action', 'executable', 'raw_body', 'private-bodies'):
        assert forbidden not in serialized
    from tests.calculation.test_publication import calculate_publish
    identities = tuple(first.snapshot.sides.values_list('pk', flat=True))
    calculate_publish(e, observation_ids=(e['nav'].pk,), bond_quote_ids=identities)
    bound = asset_browser.get(url('bonds/quotes')).json()['data'][0]
    assert bound['used_in_current_run'] is True
    publish_quotes(e, day=date(2026, 10, 13), buy='102', sell='98')
    unbound = asset_browser.get(url('bonds/quotes')).json()['data'][0]
    assert unbound['used_in_current_run'] is False
    portfolio = asset_browser.get(url('bonds')).json()['data']['holdings'][0]
    assert portfolio['market_value']['value'] == '991.25'


def test_quote_pages_and_fallback_dates_stay_separate(asset_publication, asset_browser):
    e = asset_publication
    publish_quotes(e, count=2)
    publish_quotes(e, day=date(2026, 10, 13), buy='102', sell='')
    first = asset_browser.get(url('bonds/quotes') + '?limit=1').json()
    second = asset_browser.get(url('bonds/quotes') + '?limit=1&offset=1').json()
    assert first['pagination']['count'] == 2
    assert first['data'][0]['instrument_code'] < second['data'][0]['instrument_code']
    row = first['data'][0]
    assert row['client_buy_price']['quote_date'] == '2026-10-13'
    assert row['client_sell_price']['quote_date'] == '2026-10-12'
    assert row['client_sell_price']['availability'] == 'FALLBACK'
