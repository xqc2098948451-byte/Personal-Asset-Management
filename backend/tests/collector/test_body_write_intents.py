"""V19 durable prewrite boundary; every body here is synthetic."""
from dataclasses import replace
from datetime import timezone, timedelta
import hashlib
import importlib.util
import json
from uuid import uuid4

import pytest
from django.db import connection, IntegrityError
from pam.core.errors import ImmutableRecord
from tests.collector.test_retention_foundation import env, market_template, NOW

BODY = b'{"cashBondList":[],"newIssueBondList":[]}'


def api():
    assert importlib.util.find_spec('pam.market.body_intents'), 'V19 durable body-intent capability missing'
    from pam.market import body_intents, source05_evidence
    return body_intents, source05_evidence


def wire(body=BODY):
    from pam.market.official_transport import WireResponse
    return WireResponse('CHINABOND_ABC_0002','1','S05-REAL-OBSERVED-STRICT-v1',200,
                        body,'application/json',hashlib.sha256(body).hexdigest(),NOW)


def context(day='2026-10-12'):
    from pam.market.official_profiles import CHINABOND_ABC_0002 as profile
    request = profile.request_body(day)
    return dict(quotation_date=day,request_bytes=request,request_sha256=hashlib.sha256(request).hexdigest(),
                method=profile.method,host=profile.host,path=profile.path)


def prepared(env, day='2026-10-12', **kwargs):
    _, facade = api()
    return facade.prepare_source05(wire(), **context(day), **kwargs)


@pytest.mark.parametrize('field,value', [('profile_id','OTHER'),('profile_version','2'),
    ('validator_binding','OTHER'),('status',500),('sha256','0'*64),('mime_type','text/html'),
    ('captured_at',NOW.replace(tzinfo=None)),('captured_at',NOW.astimezone(timezone(timedelta(hours=8))))])
def test_prewrite_invalid_wire_has_zero_effect(env, field, value):
    mod, facade = api()
    with pytest.raises(ValueError):
        facade.store_source05(replace(wire(), **{field:value}), store=env['store'], **context())
    assert_zero(env)


@pytest.mark.parametrize('field,value', [('method','GET'),('host','other.example.com'),('path','/other'),
    ('request_bytes',b'{}'),('request_sha256','0'*64),('quotation_date','2026-99-99'),
    ('quotation_date','2026-10-13')])
def test_prewrite_invalid_request_has_zero_effect(env, field, value):
    _, facade = api()
    request = context(); request[field] = value
    with pytest.raises(ValueError):
        facade.store_source05(wire(), store=env['store'], **request)
    assert_zero(env)


@pytest.mark.parametrize('body', [b'bad', b'\xff', b'{"cashBondList":[],"cashBondList":[],"newIssueBondList":[]}',
    b'{"cashBondList":[],"newIssueBondList":[],"unknown":1}', b'{"cashBondList":NaN,"newIssueBondList":[]}',
    b'{"cashBondList":Infinity,"newIssueBondList":[]}', b'{"cashBondList":{}}',
    b'{"cashBondList":[],"newIssueBondList":[],"token":"secret"}', b' '*2097153])
def test_prewrite_invalid_schema_has_zero_effect(env, body):
    _, facade = api()
    with pytest.raises(ValueError):
        facade.store_source05(wire(body),store=env['store'],**context())
    assert_zero(env)


def assert_zero(env):
    from pam.market.models import RawBodyWriteIntent
    assert RawBodyWriteIntent.objects.count() == 0
    assert env['m'].RawBody.objects.count() == env['m'].RawMarketEvidence.objects.count() == 0
    assert env['m'].RetentionPin.objects.count() == env['m'].Observation.objects.count() == 0
    assert env['m'].MarketSource.objects.filter(identifier='SOURCE05').count() == 0
    assert list(env['store'].root.iterdir()) == []


def test_prepared_is_durable_immutable_provenance_before_any_body_file(env):
    api()
    from pam.market.models import RawBodyWriteIntent, MarketState
    before = MarketState.objects.get(pk=1).protection_generation
    intent = prepared(env)
    assert intent.state == 'PREPARED' and intent.published_evidence_id is None
    assert intent.request_context == {'quotationDate':'2026-10-12'}
    assert intent.request_sha256 == context()['request_sha256']
    assert intent.captured_at == NOW and intent.response_sha256 == wire().sha256
    assert MarketState.objects.get(pk=1).protection_generation > before
    assert list(env['store'].root.iterdir()) == []
    with pytest.raises(ImmutableRecord):
        RawBodyWriteIntent.objects.filter(pk=intent.pk).update(state='PUBLISHED')
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('UPDATE market_rawbodywriteintent SET state=%s WHERE id=%s',['CLOSED_NO_BODY',intent.pk.hex])
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('DELETE FROM market_rawbodywriteintent WHERE id=%s',[intent.pk.hex])


def test_prepare_failed_commit_cannot_write_and_ambiguous_commit_resolves_identity(env,monkeypatch):
    mod, facade = api()
    original = mod.run_short_write
    def failed(callback, **kwargs):
        raise RuntimeError('synthetic commit failed')
    monkeypatch.setattr(mod,'run_short_write',failed)
    with pytest.raises(RuntimeError):
        facade.store_source05(wire(),store=env['store'],**context())
    assert_zero(env)
    def unknown(callback, **kwargs):
        original(callback, **kwargs)
        raise RuntimeError('synthetic lost commit acknowledgement')
    monkeypatch.setattr(mod,'run_short_write',unknown)
    identity = uuid4()
    intent = facade.prepare_source05(wire(),intent_id=identity,**context())
    assert intent.pk == identity and intent.state == 'PREPARED'
    monkeypatch.setattr(mod,'run_short_write',original)
    same = facade.prepare_source05(wire(),intent_id=identity,**context())
    assert same.pk == intent.pk
    with pytest.raises(ValueError):
        facade.prepare_source05(wire(),intent_id=identity,**context('2026-10-13'))
