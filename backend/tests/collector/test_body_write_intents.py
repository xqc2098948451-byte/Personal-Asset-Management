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


@pytest.mark.parametrize('case', ['missing','type','sensitive_key','sensitive_value',
    'issuer_path','issuer_shape','depth','nodes','array'])
def test_strict_row_and_resource_rejection_has_zero_storage_effect(env,monkeypatch,case):
    from tests.collector.test_source05_security import synthetic
    from pam.market import source05_security
    value=synthetic()
    row=value['cashBondList'][0]
    if case=='missing':del row['issuerAcct']
    elif case=='type':row['issuerAcct']=False
    elif case=='sensitive_key':row['token']='synthetic'
    elif case=='sensitive_value':row['bondFeatureEn']='Bearer synthetic'
    elif case=='issuer_path':value['issuerAcct']=row.pop('issuerAcct')
    elif case=='issuer_shape':row['issuerAcct']='00000000000'
    elif case=='nodes':monkeypatch.setattr(source05_security,'_MAX_NODES',4)
    elif case=='array':value['cashBondList']=[{}]*10001
    body=b'['*40+b']'*40 if case=='depth' else json.dumps(value).encode()
    with pytest.raises(ValueError):api()[1].store_source05(wire(body),store=env['store'],**context())
    assert_zero(env)


def test_unrepresentable_mime_is_rejected_before_intent_or_file(env):
    # Strict transport accepts padding up to 128; legacy evidence stores 64.
    # Storage must fail closed before acquiring any write authority.
    mime='application/json'+' '*64
    from pam.market.registry import raw_evidence_json_mime
    assert raw_evidence_json_mime(mime)
    with pytest.raises(ValueError):
        api()[1].store_source05(replace(wire(),mime_type=mime),store=env['store'],**context())
    assert_zero(env)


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


def test_prepare_establishes_extra_durability_before_granting_write_authority(env):
    with connection.cursor() as cursor:cursor.execute('PRAGMA synchronous=OFF')
    intent=prepared(env)
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA synchronous');assert cursor.fetchone()[0]==3
    assert intent.state=='PREPARED' and not list(env['store'].root.iterdir())


@pytest.mark.parametrize('setting',['journal','foreign_keys','ignored_extra'])
def test_unprovable_db_durability_rejects_before_intent_and_files(env,setting):
    with connection.cursor() as cursor:
        if setting=='journal':cursor.execute('PRAGMA journal_mode=MEMORY')
        elif setting=='foreign_keys':cursor.execute('PRAGMA foreign_keys=OFF')
        else:cursor.execute('PRAGMA synchronous=OFF')
    def ignored_extra(execute,sql,params,many,context):
        if setting=='ignored_extra' and sql.strip().upper()=='PRAGMA SYNCHRONOUS=EXTRA':return None
        return execute(sql,params,many,context)
    with connection.execute_wrapper(ignored_extra),pytest.raises(ValueError):
        api()[1].store_source05(wire(),store=env['store'],**context())
    assert_zero(env)


def test_publication_reestablishes_durability_on_fresh_connection(env,monkeypatch):
    mod,_=api();intent=prepared(env);connection.close();original=mod.run_short_write;seen=[]
    def checked(callback,**kwargs):
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA synchronous');seen.append(cursor.fetchone()[0])
        assert seen[-1]==3
        return original(callback,**kwargs)
    monkeypatch.setattr(mod,'run_short_write',checked)
    mod.publish_intent(intent.pk,env['store'],BODY)
    assert seen
