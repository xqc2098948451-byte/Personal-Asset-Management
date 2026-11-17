"""Offline SOURCE05 publication on migrated disk SQLite, never adapter.fetch."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import importlib.util
import socket
from uuid import uuid4

import pytest
from django.db import connection, IntegrityError

from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_chinabond_abc_adapter import payload, raw
from tests.collector.test_body_write_intents import wire

DAY = date(2026, 10, 12)
NOW = datetime(2026, 10, 12, 9, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter
    def forbidden(*args, **kwargs):
        raise AssertionError('WU017 must never request live source data')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(ChinaBondABCAdapter, 'fetch', forbidden)


def feature():
    assert importlib.util.find_spec('pam.market.bond_quote_store'), 'WU017 publisher missing'
    from pam.market import bond_quote_store
    return bond_quote_store


def admitted(env, *, day=DAY, buy='101.25', sell='99.125', count=1, code='999000', category='记账式国债', newissue=False):
    from pam.market.source05_evidence import store_source05
    from pam.market.official_profiles import registered_profile
    from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate, ChinaBondQuoteRowCandidate
    from pam.market.bond_quotes import DateBindingEvidence
    value = payload(count, category)
    if newissue:
        from tests.collector.test_source05_strict_v2 import synthetic_v2
        value['newIssueBondList'] = synthetic_v2()['newIssueBondList']
    for i, row in enumerate(value['cashBondList']):
        row.update(bondCode=str(int(code)+i), sellDirtyPrice=buy, buyDirtyPrice=sell)
    profile = registered_profile('CHINABOND_ABC_0002')
    request = profile.request_body(day.isoformat())
    response = replace(wire(raw(value)), captured_at=datetime.combine(day, NOW.timetz()))
    evidence = store_source05(response, store=env['store'], quotation_date=day.isoformat(),
        request_bytes=request, request_sha256=sha256(request).hexdigest(), method=profile.method,
        host=profile.host, path=profile.path)
    rows = tuple(ChinaBondQuoteRowCandidate(r['bondCode'],r['bondNameAbbr'],r['bondFeature'],r['couponIntrstRate'],
        r['remTerm'],r['sellDirtyPrice'],r['buyDirtyPrice'],r['bondMaturityStr'],r['curTimeStr']) for r in value['cashBondList'])
    c = ChinaBondQuoteCandidate('SOURCE05',profile.profile_id,profile.version,profile.validator_binding,
        evidence.pk,evidence.content_hash,day.isoformat(),response.captured_at,rows)
    binding = DateBindingEvidence(day,day,str(evidence.pk),str(evidence.pk),str(evidence.pk),
        evidence.pk,evidence.content_hash,profile.validator_binding,True,'CONFLICT_FREE')
    return c, binding


def publish(env, **kwargs):
    c, binding = admitted(env, **kwargs)
    return feature().BondQuoteStore(env['store'], env['owners']).publish(c, date_binding=binding,
        created_at=c.captured_at)

def test_explicit_empty_query_preserves_current_quotes(env):
 from pam.market.quote_capture import EmptyQuoteUIEvidence,MatchedEmptyQuoteCapture,OFFICIAL_UI_URL
 original=publish(env)
 candidate,_=admitted(env,count=0)
 ui=EmptyQuoteUIEvidence('q-empty','q-empty',OFFICIAL_UI_URL,DAY.isoformat(),'0002',candidate.raw_sha256,candidate.captured_at,0,'network-empty','fetch-empty',True)
 result=feature().BondQuoteStore(env['store'],env['owners']).record_empty(MatchedEmptyQuoteCapture(candidate,ui),created_at=NOW)
 from pam.market.models import BondQuoteCurrent
 assert result.snapshot is None and result.outcome=='NO_NEW_QUOTE_FOR_QUERY_CONTEXT'
 assert set(BondQuoteCurrent.objects.values_list('quote__snapshot_id',flat=True))=={original.snapshot.pk}

def test_quote_diagnostic_semantic_comparison_catches_same_day_price_change(env):
 store=feature().BondQuoteStore(env['store'],env['owners']);publish(env)
 candidate,binding=admitted(env)
 assert store.update_state(candidate,date_binding=binding,created_at=NOW)=='UNCHANGED'
 changed,binding=admitted(env,buy='101.26')
 assert store.update_state(changed,date_binding=binding,created_at=NOW)=='CHANGED'


def test_atomic_snapshot_two_sides_and_body_pin(env):
    result = publish(env)
    from pam.market.models import BondQuoteSide, BondQuoteCurrent, BondQuotePublication, RetentionPin
    assert result.outcome == 'PUBLISHED'
    assert result.snapshot.raw_evidence.as_of_date is None
    assert result.snapshot.quote_date == DAY
    assert BondQuoteSide.objects.count() == BondQuoteCurrent.objects.count() == 2
    assert BondQuotePublication.objects.count() == 1
    assert RetentionPin.objects.filter(owner_id='WU017_BOND_QUOTE', pin_class='LATEST_ACCEPTED_FALLBACK',
        target_identity=result.snapshot.raw_evidence.body_id).exists()


@pytest.mark.skipif(__import__('os').name!='posix',reason='Linux-only isolated raw publication; no native PASS inferred from the entry graph')
def test_independent_unchanged_raw_reuses_current_business_snapshot(env):
    from pam.jobs.collection_context import worker_context
    # Other codes may retain a different accepted fallback snapshot.
    publish(env,code='888000')
    first=publish(env)
    c,b=admitted(env)
    with worker_context('abc-bond',NOW,NOW+timedelta(minutes=15),lambda:None):
        again=feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW)
    assert again.snapshot.pk==first.snapshot.pk and again.changed is False


def test_new_current_empty_failure_and_one_side_preserve_original_fallback(env):
    first = publish(env)
    store = feature().BondQuoteStore(env['store'], env['owners'])
    second = publish(env, day=date(2026,10,13), buy='102', sell='')
    rows = store.view('999000', now=datetime(2026,10,14,tzinfo=timezone.utc), refresh=second)
    assert rows['CLIENT_BUY']['price'] == '102' and rows['CLIENT_BUY']['quote_date'] == date(2026,10,13)
    assert rows['CLIENT_SELL']['price'] == '99.125' and rows['CLIENT_SELL']['quote_date'] == DAY
    assert rows['CLIENT_SELL']['availability'] == 'FALLBACK'
    assert rows['CLIENT_SELL']['fallback_reason'] == 'NO_CURRENT_NEW_QUOTE_FOR_SIDE'
    empty = publish(env, day=date(2026,10,14), count=0)
    assert empty.outcome == 'NO_NEW_QUOTE_FOR_QUERY_CONTEXT' and empty.snapshot is None
    old = store.view('999000', now=datetime(2026,10,14,tzinfo=timezone.utc), refresh=empty)
    assert old['CLIENT_BUY']['price'] == '102' and old['CLIENT_BUY']['availability'] == 'FALLBACK'
    assert store.view('999000',now=datetime(2026,10,14,tzinfo=timezone.utc))['CLIENT_BUY']['availability'] == 'FALLBACK'
    failed = store.failed_refresh()
    assert store.view('999000', now=NOW, refresh=failed)['CLIENT_SELL']['quote_date'] == DAY
    assert store.view('888888', now=NOW, refresh=failed)['CLIENT_BUY']['availability'] == 'MISSING'


def test_quote_replacement_reads_previous_pointers_once_without_snapshot_manifest(env, monkeypatch):
    from django.test.utils import CaptureQueriesContext
    from pam.market import body_intents
    from pam.market.models import BondQuoteCurrent

    # This regression measures the guarded DB publication path. On Windows
    # the synthetic fixture supplies the body bytes without POSIX storage IO.
    if __import__('os').name != 'posix':
        bodies = {}
        store_type = type(env['store'])

        def archive(intent_id, store, body):
            from pam.market.models import RawBodyWriteIntent
            intent = RawBodyWriteIntent.objects.get(pk=intent_id)
            bodies[intent.response_sha256] = body
            return body_intents._finalize_locked(intent, store)

        monkeypatch.setattr(body_intents, 'publish_intent', archive)
        monkeypatch.setattr(body_intents, '_audit_locked', lambda store: {'ok': True})
        monkeypatch.setattr(store_type, 'require_private_root', lambda self: None)
        monkeypatch.setattr(store_type, 'inspect', lambda self, identity, **kwargs: bodies.get(identity))
        monkeypatch.setattr(store_type, 'read', lambda self, identity: bodies[identity])

    first = publish(env, count=3)
    candidate, binding = admitted(env, count=3, day=date(2026, 10, 13), buy='102')
    with CaptureQueriesContext(connection) as queries:
        second = feature().BondQuoteStore(env['store'], env['owners']).publish(
            candidate, date_binding=binding, created_at=candidate.captured_at)
    pointer_reads = [q['sql'] for q in queries if q['sql'].startswith('SELECT')
                     and 'FROM "market_bondquotecurrent"' in q['sql']]
    assert len(pointer_reads) == 1
    assert '"market_bondquotesnapshot"."manifest"' not in pointer_reads[0]
    assert BondQuoteCurrent.objects.filter(quote__snapshot=second.snapshot, previous_quote__snapshot=first.snapshot).count() == 6


def test_fetch_failure_provenance_survives_new_reader(env):
    publish(env)
    feature().BondQuoteStore(env['store'],env['owners']).failed_refresh()
    another = feature().BondQuoteStore(env['store'],env['owners'])
    view = another.view('999000',now=NOW)
    assert view['CLIENT_BUY']['availability'] == 'FALLBACK'
    assert view['CLIENT_BUY']['fallback_reason'] == 'FETCH_FAILED_NO_NEW_QUOTE'


@pytest.mark.parametrize('stage', ['side','pin','publication','pointer','refresh'])
def test_partial_failure_rolls_back_business_only(env, monkeypatch, stage):
    first = publish(env)
    from pam.market import models as m
    c, binding = admitted(env, day=date(2026,10,13), buy='102')
    model = dict(side=m.BondQuoteSide,pin=m.RetentionPin,publication=m.BondQuotePublication,
        pointer=m.BondQuoteCurrent,refresh=m.BondQuoteRefreshState)[stage]
    original = model.save
    def fail(self,*args,**kwargs):
        original(self,*args,**kwargs)
        raise RuntimeError('injected publication failure')
    monkeypatch.setattr(model,'save',fail)
    with pytest.raises(RuntimeError):
        feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=binding,created_at=c.captured_at)
    assert m.BondQuoteSnapshot.objects.count() == m.BondQuotePublication.objects.count() == 1
    assert m.BondQuoteCurrent.objects.filter(quote__snapshot=first.snapshot).count() == 2
    assert m.BondQuoteRefreshState.objects.get().snapshot_id == first.snapshot.pk
    assert m.RawMarketEvidence.objects.filter(pk=c.raw_evidence_id).exists()


@pytest.mark.parametrize('mutation', ['hash','evidence','validator','source','projection','captured','request'])
def test_wrong_evidence_or_forged_projection_rejected(env, mutation):
    c, b = admitted(env)
    changes = dict(hash=dict(raw_sha256='b'*64),evidence=dict(raw_evidence_id=uuid4()),
        validator=dict(validator_version='S05-REAL-OBSERVED-STRICT-v1'),source=dict(source_id='fixture'),
        projection=dict(rows=(replace(c.rows[0],client_buy_full_price='1'),)),
        captured=dict(captured_at=c.captured_at+timedelta(seconds=1)),request=dict(request_context_date='2026-10-11'))
    c = replace(c,**changes[mutation])
    with pytest.raises(ValueError):
        feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW)


def test_current_and_fallback_bodies_protected_and_immutable(env):
    first = publish(env)
    publish(env,day=date(2026,10,13),buy='102',sell='')
    store = feature().BondQuoteStore(env['store'],env['owners'])
    assert store.resolve(str(first.snapshot.pk)) is True
    decision = env['service'].body_candidate(first.snapshot.raw_evidence.body_id,datetime(2030,1,1,tzinfo=timezone.utc))
    assert not decision.eligible
    from pam.market.models import BondQuoteSide
    row = BondQuoteSide.objects.first()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('UPDATE market_bondquoteside SET price=%s WHERE id=%s',['1',row.pk.hex])


def test_enrichment_bridge_accepts_only_published_wu017_identity(env):
    result = publish(env)
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.models import BondEnrichmentRequest, BondQuoteSide
    adapter = BondContractAdapter(env['store'],env['owners'])
    identity = BondQuoteSide.objects.filter(snapshot=result.snapshot).first().pk
    adapter.enrich_quote_snapshot([identity],protected_codes=[],reference='wu017-test',as_of=DAY,collect=False)
    assert BondEnrichmentRequest.objects.get(origin='ABC_QUOTE').quote_identities == [str(identity)]
    with pytest.raises(ValueError):
        adapter.enrich_quote_snapshot([uuid4()],protected_codes=[],reference='bad',as_of=DAY,collect=False)


def test_business_pin_is_effective_after_independent_source_validation_release(env):
    first = publish(env)
    from pam.market.retention import release_pin_group
    from pam.market.models import RetentionPin
    store = feature().BondQuoteStore(env['store'],env['owners'])
    assert store.resolve('__protection_scope__') is True
    # Synthetic explicit owner closure, through the existing audited path.
    env['owners'].register('SOURCE05_SOURCE_VALIDATION',lambda reference: False)
    for group in RetentionPin.objects.filter(owner_id='SOURCE05_SOURCE_VALIDATION').values_list('group',flat=True):
        release_pin_group(group,'SOURCE05_SOURCE_VALIDATION','synthetic completed source validation',env['owners'])
    decision = env['service'].body_candidate(first.snapshot.raw_evidence.body_id,datetime(2030,1,1,tzinfo=timezone.utc))
    assert not decision.eligible and decision.reason == 'LATEST_ACCEPTED_FALLBACK'


def test_ui_query_identity_cannot_be_reused_for_another_response(env):
    publish(env)
    from pam.market.models import BondQuoteSnapshot
    original = BondQuoteSnapshot.objects.get().date_binding['query_identity']
    c, b = admitted(env,day=date(2026,10,13),buy='102')
    b = replace(b,query_identity=original,ui_query_identity=original,response_query_identity=original)
    with pytest.raises(ValueError):
        feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=c.captured_at)


@pytest.mark.parametrize('source,category', [('记账式国债','TREASURY'),('地方政府债','LOCAL_GOVERNMENT'),
    ('国开债','CDB'),('农发债','ADBC'),('进出口债','EXIMBANK')])
def test_five_categories_persist_new_codes(env,source,category):
    from pam.market.models import BondQuoteSide
    publish(env,category=source,code='777777')
    assert list(BondQuoteSide.objects.values_list('category',flat=True)) == [category,category]


@pytest.mark.parametrize('count', [0,1])
def test_non_cash_fields_never_become_business_identity_or_output(env,count):
    result = publish(env,newissue=True,count=count)
    from pam.market.models import BondQuoteSide, BondQuoteSnapshot, Observation, BondEnrichmentRequest
    assert BondQuoteSide.objects.count() == 2*count
    assert Observation.objects.count() == BondEnrichmentRequest.objects.count() == 0
    if count:
        manifest = str(result.snapshot.manifest)
        assert 'issuerAcct' not in manifest and 'newIssueBondList' not in manifest and 'b0000000000' not in manifest
    else:
        assert result.snapshot is None and BondQuoteSnapshot.objects.count() == 0


def test_maturity_from_exact_accepted_dated_source06_not_original_tenor(env,monkeypatch):
    from tests.collector.test_bond_contracts import body
    from pam.market.bond_conventions import DOCUMENTS
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.models import BondQuoteSide
    contract = next(c for c in DOCUMENTS.values() if c.category=='TREASURY')
    revision = BondContractAdapter(env['store'],env['owners']).publish(contract,body(contract,day='2026-10-11'),fetched_at=NOW)
    def forbidden(*args): raise AssertionError('Dated listings must not call the solver')
    monkeypatch.setattr('pam.market.bond_quotes.solve_ytm',forbidden)
    result = publish(env,code=contract.code)
    for row in BondQuoteSide.objects.filter(snapshot=result.snapshot):
        assert row.maturity_date == date(2029,1,2) and row.maturity_revision_id == revision.pk
        assert row.original_tenor == '10年'
        assert row.ytm_value is None and row.ytm_reason == 'CURRENT_CONVENTIONS_UNPROVEN'
        assert row.field_provenance['maturity']['field']['provider'] == 'CFETS'
    from pam.market.models import RetentionPin
    assert RetentionPin.objects.filter(owner_id='WU017_BOND_QUOTE',reference=str(result.snapshot.pk),
        target_identity=revision.evidence.body_id,pin_class='LATEST_ACCEPTED_FALLBACK').exists()


def test_other_instrument_revision_is_not_used(env):
    from tests.collector.test_bond_contracts import body
    from pam.market.bond_conventions import DOCUMENTS
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.models import BondQuoteSide
    contract = next(iter(DOCUMENTS.values()))
    BondContractAdapter(env['store'],env['owners']).publish(contract,body(contract,day='2026-10-11'),fetched_at=NOW)
    publish(env,code='777777')
    assert all(r.maturity_revision_id is None and r.maturity_date is None for r in BondQuoteSide.objects.all())


def test_side_freshness_uses_explicit_calendar_and_original_dates(env):
    from datetime import time
    from pam.market.freshness import Calendar
    publish(env)
    new = publish(env,day=date(2026,10,13),buy='102',sell='')
    calendar = Calendar('synthetic-source05-calendar','v1','Asia/Shanghai',
        frozenset({DAY,date(2026,10,13)}),DAY,date(2026,10,18),time(0))
    view = feature().BondQuoteStore(env['store'],env['owners']).view('999000',now=datetime(2026,10,13,9,tzinfo=timezone.utc),
        refresh=new,calendar=calendar,max_trading_age=0)
    assert view['CLIENT_BUY']['freshness'] == 'FRESH' and view['CLIENT_SELL']['freshness'] == 'STALE'
    assert view['CLIENT_SELL']['quote_date'] == DAY


def test_timestamp_round_trip_keeps_owner_basis_and_original_raw_time(env):
    from pam.market.bond_quotes import OwnerTimezonePolicy, BEIJING
    from pam.market.models import BondQuoteSide
    c, b = admitted(env)
    result = feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,
        timezone_policy=OwnerTimezonePolicy(DAY,None),created_at=NOW)
    row = BondQuoteSide.objects.filter(snapshot=result.snapshot).first()
    assert row.quote_timestamp.astimezone(BEIJING).isoformat() == '2026-10-12T15:04:05+08:00'
    assert row.field_provenance['official_source_timezone_claim'] is False


def test_quote_protection_and_audited_release_both_fence_unrelated_old_gc_decision(env):
    from tests.collector.test_retention_foundation import add
    from pam.market.body_intents import register_source05_validation_owner
    from pam.market.retention import pin_body, release_pin_group
    from pam.market.models import MarketState
    old = add(env)
    before_publication = env['service'].body_candidate(old.evidence.body_id,NOW)
    assert before_publication.eligible
    publish(env)
    register_source05_validation_owner(env['owners'])
    assert env['service'].body_candidate(old.evidence.body_id,NOW).eligible
    assert not env['service'].prune_body(before_publication)
    group = pin_body('test-owner','unrelated-pin',old.evidence.body_id,
        pin_class='SOURCE_VALIDATION',reason='synthetic generation fence',durable=True)
    before_release = env['service'].body_candidate(old.evidence.body_id,NOW)
    generation = MarketState.objects.get(pk=1).protection_generation
    release_pin_group(group,'test-owner','synthetic audited retirement',env['owners'])
    assert MarketState.objects.get(pk=1).protection_generation > generation
    assert env['service'].body_candidate(old.evidence.body_id,NOW).eligible
    assert not env['service'].prune_body(before_release)


def clone_sql(row, overrides, capability):
    from pam.market.guards import _permit
    table = row._meta.db_table
    columns = [f.column for f in row._meta.concrete_fields]
    overrides = {'id':uuid4().hex, **overrides}
    expressions, params = [], []
    for col in columns:
        if col in overrides:
            expressions.append('%s'); params.append(overrides[col])
        else: expressions.append('"'+col+'"')
    params.append(row.pk.hex)
    with _permit(*capability), connection.cursor() as cursor:
        cursor.execute('INSERT INTO '+table+' ('+','.join('"'+c+'"' for c in columns)+') SELECT '+
            ','.join(expressions)+' FROM '+table+' WHERE id=%s',params)


def stage_copy(snapshot):
    from pam.market.bond_quote_store import digest
    from pam.market.models import BondQuoteSnapshot
    from pam.market.guards import _permit
    binding = dict(snapshot.date_binding)
    query = str(uuid4())
    binding.update(query_identity=query,ui_query_identity=query,response_query_identity=query)
    manifest = {**snapshot.manifest,'date_binding':binding}
    identity = digest(manifest)
    with _permit(('bond-quote-stage',identity)):
        return BondQuoteSnapshot.objects.create(source=snapshot.source,raw_evidence=snapshot.raw_evidence,
            validator_binding=snapshot.validator_binding,request_context_date=snapshot.request_context_date,
            quote_date=snapshot.quote_date,date_binding=binding,manifest=manifest,snapshot_hash=identity,created_at=NOW)


@pytest.mark.parametrize('changes', [dict(side='OTHER'),dict(price_basis='CLEAN'),dict(currency='USD'),dict(face_unit=1),
    dict(category='CORPORATE'),dict(price='0'),dict(ytm_origin='OFFICIAL'),dict(ytm_status='CALCULATED',ytm_value='0.1'),
    dict(instrument_code='111111')])
def test_sql_side_guards_reject_wrong_contract_even_with_service_capability(env,changes):
    snapshot = publish(env).snapshot
    row = snapshot.sides.first()
    staged = stage_copy(snapshot)
    with pytest.raises(IntegrityError): clone_sql(row,{'snapshot_id':staged.pk.hex,**changes},[('bond-quote-side',staged.pk.hex)])


def test_duplicate_semantic_identity_and_unprotected_incomplete_publication_rejected(env):
    from pam.market.guards import _permit
    from pam.market.models import BondQuotePublication
    snapshot = publish(env).snapshot
    staged = stage_copy(snapshot)
    row = snapshot.sides.first()
    clone_sql(row,dict(snapshot_id=staged.pk.hex),[('bond-quote-side',staged.pk.hex)])
    with pytest.raises(IntegrityError): clone_sql(row,dict(snapshot_id=staged.pk.hex),[('bond-quote-side',staged.pk.hex)])
    with _permit(('bond-quote-publish',staged.pk.hex)), pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO market_bondquotepublication (id,snapshot_id,created_at) VALUES (%s,%s,%s)',
                [uuid4().hex,staged.pk.hex,NOW.isoformat()])
    assert not BondQuotePublication.objects.filter(snapshot=staged).exists()


@pytest.mark.parametrize('historical', [False,True])
def test_raw_without_exact_published_v2_intent_is_rejected(env,historical):
    from pam.market.models import RawMarketEvidence, MarketSource
    from pam.market.registry import source05_raw_evidence_spec
    c, b = admitted(env)
    original = RawMarketEvidence.objects.get(pk=c.raw_evidence_id)
    source = original.source
    if historical:
        source = MarketSource.objects.create(identifier='SOURCE05',version='1',
            spec={**source05_raw_evidence_spec(),'version':'1','validator_binding':'S05-REAL-OBSERVED-STRICT-v1'})
    evidence = RawMarketEvidence.objects.create(source=source,body=original.body,content_hash=original.content_hash,
        request_path=original.request_path,fetched_at=original.fetched_at,parser_version=source.spec['validator_binding'],
        mime_type=original.mime_type,size=original.size)
    c = replace(c,raw_evidence_id=evidence.pk)
    b = replace(b,raw_evidence_id=evidence.pk)
    with pytest.raises(ValueError): feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW)


@pytest.mark.parametrize('changes', ['source','evidence','validator','future'])
def test_sql_snapshot_guards_reject_wrong_evidence_source_and_future(env,changes):
    snapshot = publish(env).snapshot
    overrides = dict(snapshot_hash='b'*64)
    overrides.update(dict(source=dict(source_id=env['source'].pk.hex),evidence=dict(raw_evidence_id=uuid4().hex),
        validator=dict(validator_binding='S05-REAL-OBSERVED-STRICT-v1'),future=dict(quote_date='2099-01-01'))[changes])
    with pytest.raises(IntegrityError): clone_sql(snapshot,overrides,[('bond-quote-stage','b'*64)])


@pytest.mark.parametrize('mutation', ['missing_query','wrong_manifest_source'])
def test_sql_date_binding_and_manifest_source_are_fail_closed(env,mutation):
    from copy import deepcopy
    from pam.market.bond_quote_store import digest
    from pam.market.contracts import canonical
    snapshot = publish(env).snapshot
    manifest = deepcopy(snapshot.manifest)
    binding = dict(snapshot.date_binding)
    if mutation == 'missing_query':
        binding.update(query_identity=None,ui_query_identity=None,response_query_identity=None)
        manifest['date_binding'] = binding
    else:
        manifest['source_binding'] = ['SOURCE05','1','S05-REAL-OBSERVED-STRICT-v1']
    identity = digest(manifest)
    with pytest.raises(IntegrityError):
        clone_sql(snapshot,dict(snapshot_hash=identity,manifest=canonical(manifest),date_binding=canonical(binding)),
            [('bond-quote-stage',identity)])


def test_current_pointer_cannot_be_modified_or_deleted_outside_publication(env):
    publish(env)
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor: cursor.execute('DELETE FROM market_bondquotecurrent')
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor: cursor.execute("UPDATE market_bondquotecurrent SET currency='USD'")


def test_publication_and_pin_generations_invalidate_old_gc_candidate(env):
    from pam.market.body_intents import register_source05_validation_owner
    from pam.market.models import MarketState
    c, b = admitted(env)
    register_source05_validation_owner(env['owners'])
    old = env['service'].body_candidate(c.raw_sha256,datetime(2030,1,1,tzinfo=timezone.utc))
    before = MarketState.objects.get(pk=1).protection_generation
    feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=c.captured_at)
    assert MarketState.objects.get(pk=1).protection_generation > before
    assert not env['service'].prune_body(old)
    assert env['store'].read(c.raw_sha256)


def test_idempotence_and_old_publication_never_rewinds_current(env):
    c, b = admitted(env)
    store = feature().BondQuoteStore(env['store'],env['owners'])
    first = store.publish(c,date_binding=b,created_at=NOW)
    assert store.publish(c,date_binding=b,created_at=NOW).snapshot.pk == first.snapshot.pk
    publish(env,day=date(2026,10,13),buy='103')
    with pytest.raises(ValueError): store.publish(c,date_binding=b,created_at=NOW)


def source06_revision_at_quote_day(env,monkeypatch):
    from tests.collector.test_bond_contracts import body
    from pam.market.bond_conventions import DOCUMENTS
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.models import SourceValidationRecord, BondCollectionFailure
    for model in (SourceValidationRecord,BondCollectionFailure):
        monkeypatch.setattr(model._meta.get_field('recorded_at'),'get_default',lambda:NOW)
    contract = next(c for c in DOCUMENTS.values() if c.category=='TREASURY')
    adapter = BondContractAdapter(env['store'],env['owners'])
    revision = adapter.publish(contract,body(contract,day='2026-10-11'),fetched_at=NOW)
    return adapter,contract,revision


def test_unresolved_source06_identity_conflict_never_supplies_maturity(env,monkeypatch):
    from pam.market.models import BondCollectionFailure, SourceValidationRecord
    adapter,contract,revision = source06_revision_at_quote_day(env,monkeypatch)
    BondCollectionFailure.objects.create(source=revision.source,code=revision.code,
        reason='SOURCE_IDENTITY_CONFLICT',recorded_at=NOW+timedelta(seconds=1))
    # A recovery on the next day must not clear the quoted day's conflict.
    SourceValidationRecord.objects.create(source=revision.source,evidence=revision.evidence,access_success=True,
        parse_success=True,new_data_date=revision.document_date,recorded_at=NOW+timedelta(days=1))
    assert adapter.select(contract.code,DAY)['status'] == 'CONFLICT'
    c,b = admitted(env,code=contract.code)
    result = feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW+timedelta(seconds=2))
    assert all(r.maturity_date is None and r.maturity_revision_id is None for r in result.snapshot.sides.all())
    assert {r.price for r in result.snapshot.sides.all()} == {'101.25','99.125'}


def test_wrong_category_optional_maturity_preserves_valid_price(env,monkeypatch):
    _,contract,_ = source06_revision_at_quote_day(env,monkeypatch)
    c,b = admitted(env,code=contract.code,category='国开债')
    result = feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW)
    assert result.outcome == 'PUBLISHED' and result.snapshot.sides.count() == 2
    assert all(r.maturity_date is None and r.maturity_revision_id is None for r in result.snapshot.sides.all())


def test_source06_conflict_between_selection_and_publication_drops_only_enrichment(env,monkeypatch):
    from pam.market.models import BondCollectionFailure
    _,contract,revision = source06_revision_at_quote_day(env,monkeypatch)
    mod = feature()
    original = mod._durable_write
    def interleaved(callback):
        BondCollectionFailure.objects.create(source=revision.source,code=revision.code,
            reason='SOURCE_IDENTITY_CONFLICT',recorded_at=NOW+timedelta(seconds=1))
        return original(callback)
    monkeypatch.setattr(mod,'_durable_write',interleaved)
    c,b = admitted(env,code=contract.code)
    result = mod.BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW+timedelta(seconds=2))
    assert result.snapshot.sides.count() == 2
    assert all(r.maturity_date is None and r.maturity_revision_id is None for r in result.snapshot.sides.all())


def test_unavailable_optional_maturity_body_preserves_source05_prices(env,monkeypatch):
    _,contract,revision = source06_revision_at_quote_day(env,monkeypatch)
    original = env['store'].read
    def unavailable(identity):
        if identity == revision.evidence.body_id: raise OSError('synthetic optional original unavailable')
        return original(identity)
    monkeypatch.setattr(env['store'],'read',unavailable)
    c,b = admitted(env,code=contract.code)
    result = feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=b,created_at=NOW)
    assert result.snapshot.sides.count() == 2
    assert all(r.maturity_date is None for r in result.snapshot.sides.all())


@pytest.mark.parametrize('intervening', ['failure','empty'])
def test_idempotent_retry_restores_persisted_success_without_rewriting_quotes(env,intervening):
    from pam.market.models import BondQuoteSnapshot, BondQuoteSide, BondQuoteRefreshState, RetentionPin
    store = feature().BondQuoteStore(env['store'],env['owners'])
    c,b = admitted(env)
    first = store.publish(c,date_binding=b,created_at=NOW)
    pins = set(RetentionPin.objects.filter(owner_id='WU017_BOND_QUOTE').values_list('pk',flat=True))
    if intervening == 'failure':
        store.failed_refresh(attempted_at=NOW+timedelta(seconds=1))
    else:
        empty,eb = admitted(env,count=0)
        store.publish(empty,date_binding=eb,created_at=NOW+timedelta(seconds=1))
    assert store.view('999000',now=NOW)['CLIENT_BUY']['availability'] == 'FALLBACK'
    again = store.publish(c,date_binding=b,created_at=NOW+timedelta(seconds=2))
    assert again.outcome == 'PUBLISHED' and again.snapshot.pk == first.snapshot.pk
    state = BondQuoteRefreshState.objects.get()
    assert state.outcome == 'PUBLISHED' and state.attempted_at == NOW+timedelta(seconds=2)
    assert state.snapshot_id == first.snapshot.pk
    view = store.view('999000',now=NOW)
    assert view['CLIENT_BUY']['availability'] == view['CLIENT_SELL']['availability'] == 'CURRENT'
    assert view['CLIENT_BUY']['price'] == '101.25' and view['CLIENT_SELL']['price'] == '99.125'
    assert view['CLIENT_BUY']['quote_date'] == view['CLIENT_SELL']['quote_date'] == DAY
    assert BondQuoteSnapshot.objects.count() == 1 and BondQuoteSide.objects.count() == 2
    assert set(RetentionPin.objects.filter(owner_id='WU017_BOND_QUOTE').values_list('pk',flat=True)) == pins
