"""Synthetic source projection over the admitted raw-storage path."""
from copy import deepcopy
from dataclasses import asdict, FrozenInstanceError, replace
from datetime import date, timedelta
import hashlib
import importlib.util
import json
import socket

import pytest

from pam.market.official_transport import GenericOfficialSourceTransport
from tests.collector.test_body_write_intents import wire, assert_zero
from tests.collector.test_retention_foundation import env, market_template, NOW
from tests.collector.test_source05_security import synthetic

DAY = '2026-10-12'
PROFILE = 'CHINABOND_ABC_0002'
VERSION = 'S05-REAL-OBSERVED-STRICT-v2'
CATEGORIES = ('记账式国债', '地方政府债', '国开债', '农发债', '进出口债')


def feature():
    assert importlib.util.find_spec('pam.market.adapters.chinabond_abc'), 'ChinaBondABCAdapter capability missing'
    from pam.market.adapters import chinabond_abc
    return chinabond_abc


def payload(count=1, category='记账式国债'):
    row = synthetic()['cashBondList'][0]
    row.update(bondCode='999001', bondNameAbbr='合成测试国债', bondFeature=category,
               couponIntrstRate='2.3500', remTerm='9.5000', buyDirtyPrice='99.125',
               sellDirtyPrice='101.25', bondMaturityStr='10年', curTimeStr='15:04:05')
    rows = []
    for index in range(count):
        current = deepcopy(row)
        current['bondCode'] = str(999000 + index)
        rows.append(current)
    return {'cashBondList': rows, 'newIssueBondList': []}


def raw(value=None):
    return json.dumps(payload() if value is None else value, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def adapter(env, monkeypatch, response=None):
    client = GenericOfficialSourceTransport(None)
    calls = []
    def request(profile_id, *, quotation_date):
        calls.append((profile_id, quotation_date))
        return wire(raw()) if response is None else response
    monkeypatch.setattr(client, 'request', request)
    return feature().ChinaBondABCAdapter(client, env['store']), calls


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Collector fixture attempted network IO')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


def test_adapter_capability_exists():
    assert feature().ChinaBondABCAdapter


def test_projection_is_immutable_source_strings_with_safe_names_and_direction(env, monkeypatch, caplog):
    client, calls = adapter(env, monkeypatch)
    result = client.fetch(quotation_date=DAY)
    assert calls == [(PROFILE, DAY)]
    assert type(result.rows) is tuple and len(result.rows) == 1
    row = result.rows[0]
    assert asdict(row) == dict(bond_code='999000', bond_name='合成测试国债', bond_type='记账式国债',
        coupon_rate='2.3500', remaining_maturity='9.5000', client_buy_full_price='101.25',
        client_sell_full_price='99.125', original_tenor='10年', raw_quote_time='15:04:05', raw_row_quote_date=None)
    assert set(asdict(result)) == {'source_id','profile_id','profile_version','validator_version',
        'raw_evidence_id','raw_sha256','request_context_date','captured_at','rows'}
    assert 'issuerAcct' not in repr(result) and 'A0000000000' not in repr(result)
    assert 'issuerAcct' not in caplog.text and 'A0000000000' not in caplog.text
    assert not ({'buyDirtyPrice','sellDirtyPrice','couponIntrstRate','issuerAcct','curTimeStr','bondMaturityStr'} & set(asdict(row)))
    with pytest.raises(FrozenInstanceError): row.bond_code = 'changed'
    with pytest.raises(FrozenInstanceError): result.rows = ()
    assert env['m'].Observation.objects.count() == 0


@pytest.mark.parametrize('category', CATEGORIES + ('企业债',))
def test_all_five_categories_and_future_category_preserve_source_fact(env, monkeypatch, category):
    client, _ = adapter(env, monkeypatch, wire(raw(payload(category=category))))
    assert client.fetch(quotation_date=DAY).rows[0].bond_type == category


def test_233_rows_preserve_order_and_codes_without_six_code_whitelist(env, monkeypatch):
    value = payload(233)
    for index, row in enumerate(value['cashBondList']): row['bondFeature'] = CATEGORIES[index % 5]
    client, _ = adapter(env, monkeypatch, wire(raw(value)))
    rows = client.fetch(quotation_date=DAY).rows
    assert len(rows) == 233 and rows[0].bond_code == '999000' and rows[-1].bond_code == '999232'
    assert tuple(row.bond_type for row in rows[:5]) == CATEGORIES


def test_empty_cash_is_empty_success_with_raw_evidence_and_no_fake_row(env, monkeypatch):
    client, _ = adapter(env, monkeypatch, wire(raw(payload(0))))
    result = client.fetch(quotation_date=DAY)
    assert result.rows == () and result.request_context_date == DAY
    assert env['m'].RawMarketEvidence.objects.filter(pk=result.raw_evidence_id).exists()
    assert env['m'].Observation.objects.count() == 0


def test_linkage_binds_exact_published_evidence_intent_and_request_context(env, monkeypatch):
    from pam.market.models import RawBodyWriteIntent
    client, _ = adapter(env, monkeypatch)
    result = client.fetch(quotation_date=DAY)
    evidence = env['m'].RawMarketEvidence.objects.get(pk=result.raw_evidence_id)
    intent = RawBodyWriteIntent.objects.get(published_evidence=evidence)
    assert (result.source_id,result.profile_id,result.profile_version,result.validator_version) == ('SOURCE05',PROFILE,'1',VERSION)
    assert result.raw_sha256 == evidence.content_hash == hashlib.sha256(raw()).hexdigest()
    assert result.captured_at == evidence.fetched_at == NOW
    assert result.request_context_date == DAY and evidence.as_of_date is None
    assert intent.request_context == {'quotationDate':DAY} and intent.state == 'PUBLISHED'
    assert intent.request_sha256 == hashlib.sha256(b'{"quotationDate":"2026-10-12","traderCode":"0002","bondFeature":"","bondNameAbbr":"","remTerm":"","sortInfoForFirstTab":"","sortInfoForSecondTab":""}').hexdigest()
    assert env['store'].read(result.raw_sha256) == raw()


def test_same_body_two_queries_keep_separate_request_provenance(env, monkeypatch):
    from pam.market.models import RawBodyWriteIntent
    client, calls = adapter(env, monkeypatch)
    first = client.fetch(quotation_date=DAY)
    second = client.fetch(quotation_date='2026-10-13')
    assert first.raw_sha256 == second.raw_sha256 and first.raw_evidence_id != second.raw_evidence_id
    assert (first.request_context_date,second.request_context_date) == (DAY,'2026-10-13')
    assert first.rows[0].raw_row_quote_date is second.rows[0].raw_row_quote_date is None
    assert env['m'].RawBody.objects.count() == 1 and env['m'].RawMarketEvidence.objects.count() == 2
    assert RawBodyWriteIntent.objects.count() == env['m'].RetentionPin.objects.count() == 2
    assert calls == [(PROFILE,DAY),(PROFILE,'2026-10-13')]


@pytest.mark.parametrize('day', [None, 20261012, '', '2026-1-2', '2026-02-30', '2026-10-12&traderCode=0001'])
def test_invalid_request_date_fails_before_transport_or_storage(env, monkeypatch, day):
    client, calls = adapter(env, monkeypatch)
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date=day)
    assert calls == []
    assert_zero(env)


@pytest.mark.parametrize('override', ['profile_id','profile_version','url','host','path','method','headers','proxy','tls','traderCode','validator'])
def test_caller_cannot_override_fixed_wire_contract(env, monkeypatch, override):
    client, calls = adapter(env, monkeypatch)
    with pytest.raises(TypeError): client.fetch(quotation_date=DAY, **{override:'forbidden'})
    assert not calls
    assert_zero(env)


@pytest.mark.parametrize('field,value', [('profile_id','OTHER'),('profile_version','2'),('validator_binding','OTHER'),
    ('sha256','0'*64),('status',500),('mime_type','text/html'),('captured_at',NOW.replace(tzinfo=None))])
def test_mismatched_wire_fails_closed_with_zero_raw_effects(env, monkeypatch, field, value):
    client, _ = adapter(env, monkeypatch, replace(wire(raw()), **{field:value}))
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date=DAY)
    assert_zero(env)


@pytest.mark.parametrize('body', [b'bad', b'\xff', b'{"cashBondList":[],"cashBondList":[],"newIssueBondList":[]}',
    b'{"cashBondList":[],"newIssueBondList":[],"unknown":1}', b'{"cashBondList":NaN,"newIssueBondList":[]}',
    b'{"cashBondList":[],"newIssueBondList":[{}]}'])
def test_bad_json_duplicate_unknown_schema_and_new_issues_fail_closed(env, monkeypatch, body):
    client, _ = adapter(env, monkeypatch, wire(body))
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date=DAY)
    assert_zero(env)


def test_invalid_later_row_rejects_entire_response_without_partial_acceptance(env, monkeypatch):
    value = payload(2)
    value['cashBondList'][1]['couponIntrstRate'] = 2.35
    client, _ = adapter(env, monkeypatch, wire(raw(value)))
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date=DAY)
    assert_zero(env)


def test_source_numeric_strings_are_not_float_decimal_scaled_or_rounded(env, monkeypatch):
    value = payload()
    value['cashBondList'][0].update(couponIntrstRate='N/A', sellDirtyPrice='000.01', buyDirtyPrice='--')
    client, _ = adapter(env, monkeypatch, wire(raw(value)))
    row = client.fetch(quotation_date=DAY).rows[0]
    assert (row.coupon_rate,row.client_buy_full_price,row.client_sell_full_price) == ('N/A','000.01','--')


@pytest.mark.parametrize('layer', ['transport','body_store','strict_validator'])
def test_dependency_failure_never_returns_success_or_leaks_exception_text(env, monkeypatch, caplog, layer):
    from pam.market import source05_evidence
    client, _ = adapter(env, monkeypatch)
    def fail(*args, **kwargs): raise RuntimeError('issuerAcct=A0000000000')
    if layer == 'transport': monkeypatch.setattr(client._transport, 'request', fail)
    elif layer == 'body_store': monkeypatch.setattr(env['store'], 'write', fail)
    else: monkeypatch.setattr(source05_evidence, 'validate_source05_response', fail)
    with pytest.raises(feature().ChinaBondAdapterRejected) as error: client.fetch(quotation_date=DAY)
    assert str(error.value) == 'SOURCE05_ADAPTER_FAILED'
    assert error.value.__suppress_context__ and 'A0000000000' not in repr(error.value) + caplog.text
    assert env['m'].RawMarketEvidence.objects.count() == env['m'].Observation.objects.count() == 0


@pytest.mark.parametrize('field,value', [('content_hash','0'*64),('size',1),('fetched_at',NOW+timedelta(seconds=1)),
    ('parser_version','other'),('mime_type','text/html'),('request_path','/other'),('as_of_date',date(2026,10,12))])
def test_storage_return_provenance_mismatch_never_yields_candidate(env, monkeypatch, field, value):
    from pam.market import source05_evidence
    client, _ = adapter(env, monkeypatch)
    first = client.fetch(quotation_date=DAY)
    evidence = env['m'].RawMarketEvidence.objects.get(pk=first.raw_evidence_id)
    setattr(evidence,field,value)
    monkeypatch.setattr(source05_evidence,'store_source05',lambda *a,**kw:evidence)
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date=DAY)


def test_returned_evidence_from_different_query_context_is_rejected(env, monkeypatch):
    from pam.market import source05_evidence
    client, _ = adapter(env, monkeypatch)
    first = client.fetch(quotation_date=DAY)
    evidence = env['m'].RawMarketEvidence.objects.get(pk=first.raw_evidence_id)
    monkeypatch.setattr(source05_evidence,'store_source05',lambda *a,**kw:evidence)
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date='2026-10-13')


def test_no_old_rows_returned_after_transport_failure(env, monkeypatch):
    client, _ = adapter(env, monkeypatch)
    first = client.fetch(quotation_date=DAY)
    def fail(*a, **kw): raise OSError('synthetic outage')
    monkeypatch.setattr(client._transport,'request',fail)
    with pytest.raises(feature().ChinaBondAdapterRejected): client.fetch(quotation_date='2026-10-13')
    assert env['m'].RawMarketEvidence.objects.count() == 1 and first.request_context_date == DAY
