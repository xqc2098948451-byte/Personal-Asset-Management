import json
import os
from dataclasses import replace
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest

from pam.calculation.bond_quote_inputs import captured_sell_quote
from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate, ChinaBondQuoteRowCandidate
from pam.market.bond_quotes import DateBindingEvidence, normalize
from pam.market.official_profiles import BANK_PROFILES, registered_profile
from pam.market.quote_capture import (
    OFFICIAL_UI_URL, QUOTE_URL, MatchedQuoteCapture, QuoteCaptureRejected, QuoteUIEvidence, checked_quote_request,
)
from pam.market.registry import source05_raw_evidence_spec, validate_market_source_spec
from tests.collector.test_retention_foundation import env, market_template  # noqa: F401
from tests.integration.test_all_source_market_backup import quote_metadata_fixture


DAY = date(2026, 11, 26)
NOW = datetime(2026, 11, 26, 4, tzinfo=timezone.utc)
BOND = '250001'


@pytest.mark.parametrize(('bank', 'trader', 'source'), [
    ('ICBC', '0001', 'SOURCE05_ICBC'),
    ('ABC', '0002', 'SOURCE05'),
    ('BOC', '0003', 'SOURCE05_BOC'),
    ('CCB', '0004', 'SOURCE05_CCB'),
    ('BOCOM', '0171', 'SOURCE05_BOCOM'),
    ('CMB', '0172', 'SOURCE05_CMB'),
])
def test_exact_bank_profile_request_and_evidence(bank, trader, source):
    profile = BANK_PROFILES[bank]
    assert profile is registered_profile(f'CHINABOND_{bank}_{trader}')
    assert (profile.trader_code, profile.source_id) == (trader, source)
    body = profile.request_body(DAY.isoformat())
    assert body == (b'{"quotationDate":"2026-11-26","traderCode":"' + trader.encode('ascii')
        + b'","bondFeature":"","bondNameAbbr":"","remTerm":"","sortInfoForFirstTab":"","sortInfoForSecondTab":""}')
    request = dict(url=QUOTE_URL, method='POST', postData=body.decode('ascii'))
    assert checked_quote_request(request, DAY, profile_id=profile.profile_id) == body
    wrong_bank = '0002' if bank != 'ABC' else '0001'
    with pytest.raises(QuoteCaptureRejected, match='QUOTE_REQUEST_SCOPE'):
        checked_quote_request(dict(request, postData=json.dumps(dict(json.loads(body), traderCode=wrong_bank))),
                              DAY, profile_id=profile.profile_id)
    spec = source05_raw_evidence_spec(source_id=source)
    assert spec == source05_raw_evidence_spec(profile_id=profile.profile_id)
    assert validate_market_source_spec(spec) == spec
    with pytest.raises(ValueError):
        validate_market_source_spec(dict(spec, identifier='SOURCE05' if bank != 'ABC' else 'SOURCE05_ICBC'))


def test_bank_identity_stays_bound_to_ui_and_quote_candidate():
    profile = BANK_PROFILES['ICBC']
    row = ChinaBondQuoteRowCandidate(BOND, '示例债券', '记账式国债', '2.0', '3年', '101', '100', '5年', '12:00:00')
    candidate = ChinaBondQuoteCandidate(profile.source_id, profile.profile_id, profile.version,
        profile.validator_binding, uuid4(), 'a' * 64, DAY.isoformat(), NOW, (row,))
    binding = DateBindingEvidence(DAY, DAY, 'query', 'query', 'query', candidate.raw_evidence_id,
        candidate.raw_sha256, profile.validator_binding, True, 'CONFLICT_FREE')
    title = '工商银行2026年11月26日柜台流通式债券报价（现券买卖）'
    ui = QuoteUIEvidence('query', 'query', OFFICIAL_UI_URL, title, DAY.isoformat(),
        profile.trader_code, candidate.raw_sha256, NOW, 1, 'network', 'fetch')
    assert MatchedQuoteCapture(candidate, binding, ui).validate(DAY) == DAY
    assert {q.side: q.price for q in normalize(candidate, date_binding=binding, observed_on=DAY).sides} == {
        'CLIENT_BUY': '101', 'CLIENT_SELL': '100',
    }
    with pytest.raises(QuoteCaptureRejected, match='UI_XHR_BINDING'):
        MatchedQuoteCapture(candidate, binding, replace(ui, trader_code='0002')).validate(DAY)
    with pytest.raises(ValueError, match='UNADMITTED_QUOTE_CANDIDATE'):
        normalize(replace(candidate, source_id='SOURCE05'), date_binding=binding, observed_on=DAY)


def test_captured_prices_for_the_same_bond_are_isolated_by_bank():
    abc = dict(model='bond_quote_side', source_identifier='SOURCE05', source_version='2',
        data=dict(instrument_code=BOND, side='CLIENT_SELL', price='98'))
    icbc = dict(abc, source_identifier='SOURCE05_ICBC', data=dict(abc['data'], price='101'))
    leaves = [abc, icbc]
    assert captured_sell_quote(dict(bond_code=BOND, bank_code='ABC'), leaves) is abc
    assert captured_sell_quote(dict(bond_code=BOND, bank_code='ICBC'), leaves) is icbc
    assert captured_sell_quote(dict(bond_code=BOND, bank_code='CMB'), leaves) is None
    assert captured_sell_quote(dict(bond_code=BOND, bank_code='ICBC'), [abc]) is None
    historical = {key: value for key, value in abc.items() if key != 'source_identifier'}
    assert captured_sell_quote(dict(bond_code=BOND), [historical]) is historical
    assert captured_sell_quote(dict(bond_code=BOND, bank_code='ICBC'), [historical]) is None


def test_bond_holding_identity_is_unique_per_owner_instrument_and_bank(owner):
    from django.core.exceptions import ValidationError
    from pam.accounts.models import BondHolding, BondInstrument

    bond = BondInstrument.objects.create(bond_code=BOND)
    abc = BondHolding.objects.create(owner=owner, instrument=bond)
    icbc = BondHolding.objects.create(owner=owner, instrument=bond, bank_code='ICBC')
    assert abc.bank_code == 'ABC'
    assert icbc.bank_code == 'ICBC'
    with pytest.raises(ValidationError):
        BondHolding.objects.create(owner=owner, instrument=bond, bank_code='ICBC')
    with pytest.raises(ValidationError):
        BondHolding.objects.create(owner=owner, instrument=bond, bank_code='UNKNOWN')


def test_bank_quote_current(env):
    from pam.jobs.formal_inputs import holding_sell_quotes
    from pam.market.bond_quote_store import BondQuoteStore

    result = quote_metadata_fixture(env, code=BOND)
    snapshot = result.snapshot
    abc_sell = snapshot.sides.get(side='CLIENT_SELL')
    at = snapshot.created_at
    day = snapshot.quote_date
    assert holding_sell_quotes({('SOURCE05', BOND), ('SOURCE05_ICBC', BOND)}, at=at, day=day) == {
        abc_sell.pk: day,
    }
    assert holding_sell_quotes({('SOURCE05_ICBC', BOND)}, at=at, day=day) == {}
    store = BondQuoteStore(env['store'], env['owners'])
    assert store.view(BOND, now=at)['CLIENT_SELL']['price'] == abc_sell.price
    assert store.view(BOND, now=at, source_id='SOURCE05_ICBC')['CLIENT_SELL']['availability'] == 'MISSING'


def test_bank_quote_binding_validates_registered_profile_and_rejects_cross_bank():
    from pam.market.source05_security import validate_source05_response

    body = b'{"cashBondList":[],"newIssueBondList":[]}'
    for profile in BANK_PROFILES.values():
        request = json.loads(profile.request_body(DAY.isoformat()))
        kwargs = dict(endpoint=QUOTE_URL, method='POST', request=request,
                      mime='application/json', schema_version=profile.validator_binding)
        assert validate_source05_response(body, profile_id=profile.profile_id, **kwargs).accepted
        wrong_bank = next(other for other in BANK_PROFILES.values() if other != profile)
        assert not validate_source05_response(body, profile_id=wrong_bank.profile_id, **kwargs).accepted


@pytest.mark.parametrize(('retry_after', 'retry_seconds'), [(None, 0), ('60', 60)])
def test_rejected_http_200_quote_preserves_feedback(strategy_disk, monkeypatch, retry_after, retry_seconds):
    from pam.market import quote_navigation
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    from pam.market.official_transport import GenericOfficialSourceTransport, TransportRejected
    from pam.market.quote_capture import SandboxedQuoteCapture
    from pam.market.source_policy import ClockSample, SourceCoordinator, configure_policy

    profile = BANK_PROFILES['ICBC']
    body = '{}'
    response_headers = [
        {'name': 'Content-Type', 'value': 'application/json'},
        {'name': 'Content-Length', 'value': str(len(body))},
    ]
    if retry_after is not None:
        response_headers.append({'name': 'Retry-After', 'value': retry_after})

    class CDP:
        def command(self, method, params, **kwargs):
            if method == 'Fetch.takeResponseBodyAsStream':
                return {'stream': 'quote-body'}
            if method == 'IO.read':
                return {'data': body, 'eof': True}
            if method in ('Fetch.continueRequest', 'IO.close'):
                return {}
            pytest.fail(f'Rejected quote must not reach the page: {method}')

        def close(self):
            pass

    def run_to_quote_response(runner):
        runner.session = 'session'
        runner.selected = True
        request = dict(url=QUOTE_URL, method='POST', postData=profile.request_body(DAY.isoformat()).decode('ascii'))
        runner.paused(dict(requestId='quote-xhr', networkId='quote-network', request=request))
        return runner.paused(dict(requestId='quote-xhr', request=request,
                                  responseStatusCode=200, responseHeaders=response_headers))

    monkeypatch.setattr(quote_navigation, 'capture_run', run_to_quote_response)
    configure_policy('bond_refresh', expected_version=1, enabled=True)
    coordinator = SourceCoordinator(clock=lambda: ClockSample(NOW, 1000.0))
    transport = GenericOfficialSourceTransport(coordinator)
    capture = SandboxedQuoteCapture(None, transport=transport, profile_id=profile.profile_id,
                                    cdp_factory=lambda binary, temporary_root: CDP())
    monkeypatch.setattr(capture, '_profile_parent', lambda: strategy_disk.parent)

    with pytest.raises(TransportRejected) as error:
        transport.request_captured(profile.profile_id, quotation_date=DAY.isoformat(),
            capture=lambda before_send: capture._browser(DAY, before_send), request_guard=lambda: None)

    assert capture.last_failure['reason'] == 'QUOTE_SCHEMA_SECURITY'
    states = SourceRefreshState.objects.filter(pk__in=(
        'host:www.chinabond.com.cn:443', 'policy:bond_refresh:SOURCE05_ICBC', 'source:SOURCE05_ICBC',
    ))
    assert {state.scope: state.status for state in states} == {'host': 'READY', 'policy': 'READY', 'source': 'READY'}
    assert {state.payload['retry_seconds'] for state in states} == {retry_seconds}
    attempt = SourceRefreshAttempt.objects.get(profile_id=profile.profile_id)
    assert (attempt.phase, attempt.outcome, str(error.value)) == ('COMPLETED', 'VALIDATION', 'VALIDATION')


def test_blocked_policy_reason_is_visible_in_quote_diagnostics():
    from pam.market.quote_diagnostics import classify_failure
    from pam.market.source_policy import PolicyRejected

    assert classify_failure(PolicyRejected('BLOCKED'))['reason'] == 'SOURCE05_BLOCKED'


def test_all_registered_bank_quotes_publish_to_independent_sources(env):
    from pam.market.bond_quote_store import BondQuoteStore
    from pam.market.bond_reference_job import sync_scope
    from pam.market.models import BondEnrichmentRequest, BondQuoteCurrent, BondQuoteRefreshState, RawBodyWriteIntent

    store = BondQuoteStore(env['store'], env['owners'])
    for index, profile in enumerate(BANK_PROFILES.values()):
        price = f'101.{index + 11}'
        result = quote_metadata_fixture(env, profile_id=profile.profile_id, code=BOND, buy=price,
                                        physical_archive=os.name == 'posix')
        snapshot = result.snapshot
        intent = RawBodyWriteIntent.objects.get(published_evidence=snapshot.raw_evidence)
        assert (snapshot.source.identifier, intent.source_id, intent.profile_id) == (
            profile.source_id, snapshot.source_id, profile.profile_id)
        assert store.view(BOND, now=snapshot.created_at, source_id=profile.source_id)['CLIENT_BUY']['price'] == price

    expected = {profile.source_id for profile in BANK_PROFILES.values()}
    assert set(BondQuoteCurrent.objects.values_list('source__identifier', flat=True)) == expected
    assert set(BondQuoteRefreshState.objects.values_list('source__identifier', flat=True)) == expected
    assert sync_scope(env['store'], env['owners'], as_of=snapshot.quote_date, owner_ids=()) == (BOND,)
    assert BondEnrichmentRequest.objects.filter(origin='ABC_QUOTE', code=BOND).count() == len(expected)


def test_reference_scope_accepts_2430_current_quote_sides_across_six_banks(env, monkeypatch):
    from pam.market.bond_reference_job import sync_scope
    from pam.market.models import BondEnrichmentRequest, BondQuoteCurrent
    from tests.collector import test_chinabond_abc_adapter as quote_fixtures

    value = quote_fixtures.payload(405)
    for row in value['cashBondList']:
        row['buyDirtyPrice'] = ''
    codes = tuple(row['bondCode'] for row in value['cashBondList'])
    monkeypatch.setattr(quote_fixtures, 'payload', lambda _: value)

    for profile in BANK_PROFILES.values():
        quote_metadata_fixture(env, profile_id=profile.profile_id)

    assert BondQuoteCurrent.objects.count() == 2430
    assert sync_scope(env['store'], env['owners'], as_of=DAY, owner_ids=()) == codes
    assert BondEnrichmentRequest.objects.filter(origin='ABC_QUOTE').count() == 2430


def test_non_abc_quote_manifest_cannot_claim_another_bank(env):
    from django.db import IntegrityError, connection, transaction
    from pam.market.bond_quote_store import digest
    from pam.market.guards import _permit
    from pam.market.official_profiles import QUOTE_SOURCE_VERSION

    icbc = BANK_PROFILES['ICBC']
    snapshot = quote_metadata_fixture(env, profile_id=icbc.profile_id).snapshot
    manifest = {**snapshot.manifest,
        'source_binding': ['SOURCE05', QUOTE_SOURCE_VERSION, icbc.validator_binding]}
    identity = digest(manifest)
    manifest_json = connection.ops.adapt_json_value(manifest, None)
    with pytest.raises(IntegrityError, match='INVALID_WU017_SNAPSHOT'):
        with transaction.atomic(), _permit(('bond-quote-stage', identity)), connection.cursor() as cursor:
            new_id = uuid4()
            cursor.execute("""
                INSERT INTO market_bondquotesnapshot
                    (id, source_id, raw_evidence_id, validator_binding, request_context_date,
                     quote_date, date_binding, manifest, snapshot_hash, created_at)
                SELECT %s, source_id, raw_evidence_id, validator_binding, request_context_date,
                       quote_date, date_binding, %s, %s, created_at
                FROM market_bondquotesnapshot WHERE id=%s
                """, [
                    (new_id if connection.vendor == 'postgresql' else new_id.hex), manifest_json, identity,
                    (snapshot.pk if connection.vendor == 'postgresql' else snapshot.pk.hex),
                ])
