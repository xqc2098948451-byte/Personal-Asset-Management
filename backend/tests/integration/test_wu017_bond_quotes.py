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


def admitted(env, *, day=DAY, buy='101.25', sell='99.125', count=1, code='999000', category='记账式国债'):
    from pam.market.source05_evidence import store_source05
    from pam.market.official_profiles import registered_profile
    from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate, ChinaBondQuoteRowCandidate
    from pam.market.bond_quotes import DateBindingEvidence
    value = payload(count, category)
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


def test_new_current_empty_failure_and_one_side_preserve_original_fallback(env):
    first = publish(env)
    store = feature().BondQuoteStore(env['store'], env['owners'])
    second = publish(env, day=date(2026,10,13), buy='102', sell='')
    rows = store.view('999000', now=datetime(2026,10,14,tzinfo=timezone.utc), refresh=second)
    assert rows['CLIENT_BUY']['price'] == '102' and rows['CLIENT_BUY']['quote_date'] == date(2026,10,13)
    assert rows['CLIENT_SELL']['price'] == '99.125' and rows['CLIENT_SELL']['quote_date'] == DAY
    assert rows['CLIENT_SELL']['availability'] == 'FALLBACK'
    empty = publish(env, day=date(2026,10,14), count=0)
    assert empty.outcome == 'NO_NEW_QUOTE_FOR_QUERY_CONTEXT' and empty.snapshot is None
    old = store.view('999000', now=datetime(2026,10,14,tzinfo=timezone.utc), refresh=empty)
    assert old['CLIENT_BUY']['price'] == '102' and old['CLIENT_BUY']['availability'] == 'FALLBACK'
    failed = store.failed_refresh()
    assert store.view('999000', now=NOW, refresh=failed)['CLIENT_SELL']['quote_date'] == DAY
    assert store.view('888888', now=NOW, refresh=failed)['CLIENT_BUY']['availability'] == 'MISSING'


@pytest.mark.parametrize('stage', ['side','pin','publication','pointer'])
def test_partial_failure_rolls_back_business_only(env, monkeypatch, stage):
    first = publish(env)
    from pam.market import models as m
    c, binding = admitted(env, day=date(2026,10,13), buy='102')
    model = dict(side=m.BondQuoteSide,pin=m.RetentionPin,publication=m.BondQuotePublication,pointer=m.BondQuoteCurrent)[stage]
    original = model.save
    def fail(self,*args,**kwargs):
        original(self,*args,**kwargs)
        raise RuntimeError('injected publication failure')
    monkeypatch.setattr(model,'save',fail)
    with pytest.raises(RuntimeError):
        feature().BondQuoteStore(env['store'],env['owners']).publish(c,date_binding=binding,created_at=c.captured_at)
    assert m.BondQuoteSnapshot.objects.count() == m.BondQuotePublication.objects.count() == 1
    assert m.BondQuoteCurrent.objects.filter(quote__snapshot=first.snapshot).count() == 2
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
