"""Offline official constraint provenance and retention, using real disk SQLite."""
from dataclasses import replace
from datetime import datetime, timezone, date
from decimal import Decimal
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

import pytest
from django.db import connection, IntegrityError
from pam.core.errors import ImmutableRecord
from tests.collector.test_retention_foundation import env, market_template

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 10, 19, 18, tzinfo=timezone.utc)


def api():
    assert importlib.util.find_spec('pam.market.adapters.purchase_constraints'), 'WU016 offline adapter missing'
    assert importlib.util.find_spec('pam.market.purchase_constraint_store'), 'WU016 persistence missing'
    from pam.market.adapters import purchase_constraints as adapter
    from pam.market.purchase_constraint_store import PurchaseConstraintStore
    return adapter, PurchaseConstraintStore


def source04(env):
    from pam.market.adapters.fund_universe import load_packaged
    from pam.market.universe_store import UniverseStore
    upstream = UniverseStore(env['store'], env['owners']).publish(load_packaged(),
        reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    adapter, cls = api()
    store = cls(env['store'], env['owners'])
    return adapter, store, upstream


def publish(env):
    adapter, store, upstream = source04(env)
    rows = store.publish(adapter.load_packaged(), upstream=upstream,
        reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    return adapter, store, upstream, rows


def test_accepted_adapter_preserves_exact_upstream_and_all_public_constraint_facts():
    adapter, _ = api()
    candidate = adapter.load_packaged()
    assert len(candidate.facts) == 79
    assert {f.share_code for f in candidate.facts} == {
        m['share_code'] for m in json.loads((ROOT/'backend/pam/market/data/source02-v1.json').read_bytes())['members']}
    assert sum(f.status == 'LIMITED' for f in candidate.facts) == 29
    assert sum(f.status == 'SUSPENDED' for f in candidate.facts) == 50
    assert all(f.source_id == 'CSRC_EID' for f in candidate.facts)
    assert all(f.channel == 'MANAGER_OWN_DIRECT' for f in candidate.facts)
    assert all(f.checked_at.date() == date(2026,10,19) for f in candidate.facts)


@pytest.mark.parametrize('mutation', ['share','class','currency','channel','status','amount','date','url','evidence','provenance','remove'])
def test_recomputed_candidate_hash_cannot_self_certify_changed_fact(mutation):
    adapter, _ = api()
    candidate = adapter.load_packaged()
    f = candidate.facts[0]
    changes = {'share':dict(share_code='999999'), 'class':dict(share_class='C'), 'currency':dict(currency='CNY'),
        'channel':dict(channel='BANK'), 'status':dict(status='OPEN'), 'amount':dict(limit=Decimal('99')),
        'date':dict(effective_date=date(2026,10,19)), 'url':dict(source_url='https://evil.example/'),
        'evidence':dict(evidence_hash='f'*64), 'provenance':dict(provenance_json='{}')}
    facts = candidate.facts[:-1] if mutation == 'remove' else (replace(f, **changes[mutation]), *candidate.facts[1:])
    with pytest.raises(ValueError):
        adapter.validate_candidate(replace(candidate, facts=facts))


def test_no_ambient_or_arbitrary_url_reader_is_used(monkeypatch):
    adapter, _ = api()
    import httpx
    import socket
    from pam.market.http import PublicHTTP
    def denied(*args, **kwargs):
        raise AssertionError('Offline SOURCE04 must not call a network transport')
    monkeypatch.setattr(httpx, 'Client', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(PublicHTTP, 'get', denied)
    candidate = adapter.load_packaged()
    for binding in candidate.artifacts:
        assert binding.path.startswith('docs/work-units/') and '..' not in binding.path
    assert candidate.new_transport_required is False


def test_real_disk_publication_is_complete_immutable_and_preserves_wu014(env):
    adapter, store, upstream, rows = publish(env)
    from pam.market.models import PurchaseConstraintObservation, FundUniverseCurrent
    before = upstream.manifest_hash
    assert len(rows) == PurchaseConstraintObservation.objects.count() == 79
    assert FundUniverseCurrent.objects.get(pk=1).publication.snapshot_id == upstream.pk
    assert store.current().manifest_hash == adapter.load_packaged().manifest_hash
    assert upstream.manifest_hash == before
    first = rows[0]
    with pytest.raises(ImmutableRecord): first.delete()
    with pytest.raises(ImmutableRecord):
        PurchaseConstraintObservation.objects.filter(pk=first.pk).update(status='OPEN')
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('DELETE FROM market_purchaseconstraintobservation WHERE id=%s', [first.pk.hex])
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_key_check')
        assert cursor.fetchall() == []


def test_invalid_or_missing_upstream_does_not_publish_partial_scope(env):
    adapter, store, upstream = source04(env)
    from pam.market.models import PurchaseConstraintObservation
    with pytest.raises(ValueError):
        store.publish(adapter.load_packaged(), upstream=None, reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    assert PurchaseConstraintObservation.objects.count() == 0
    def wrong(path): return b'wrong source evidence'
    with pytest.raises(ValueError, match='hash|size|body'):
        store.publish(adapter.load_packaged(), upstream=upstream, reader=wrong, created_at=NOW)
    assert PurchaseConstraintObservation.objects.count() == 0


def test_current_fallback_and_validation_protect_evidence_with_no_ttl_release(env):
    adapter, store, upstream, rows = publish(env)
    from pam.market.models import RetentionPin, PinRelease
    pins = RetentionPin.objects.filter(owner_id=store.OWNER)
    assert set(pins.values_list('pin_class', flat=True)) >= {'LATEST_ACCEPTED_FALLBACK','SOURCE_VALIDATION'}
    assert pins.exists() and not PinRelease.objects.filter(owner_id=store.OWNER).exists()
    far = datetime(2035, 1, 1, tzinfo=timezone.utc)
    expected = {row.body_id for row in rows} | {a.content_hash for a in adapter.load_packaged().artifacts}
    for pin_class in ('LATEST_ACCEPTED_FALLBACK','SOURCE_VALIDATION'):
        assert set(pins.filter(pin_class=pin_class).values_list('target_identity', flat=True)) == expected
    for body_id in (rows[0].body_id, adapter.load_packaged().artifacts[0].content_hash):
        assert not env['service'].body_candidate(body_id, far).eligible
    window = store.validation_window()
    with pytest.raises(ValueError): store.close_validation(window, reason='', authorization_reference='')
    store.close_validation(window, reason='Isolated test window explicitly closed', authorization_reference='TEST-OWNER-AUTHORIZATION')
    assert store.current().facts
    assert not env['service'].body_candidate(rows[0].body_id, far).eligible


def test_protected_body_loss_is_reported_without_silent_repair_or_upstream_rewrite(env):
    adapter, store, upstream, rows = publish(env)
    body_id = rows[0].body_id
    path = env['store'].path(body_id)
    path.write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='integrity'):
        store.current()
    with pytest.raises(ValueError, match='integrity'):
        store.publish(adapter.load_packaged(), upstream=upstream, reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    assert path.read_bytes() == b'corrupt'


def test_default_direct_sales_provenance_and_official_negative_remain_separate(env):
    _, store, upstream, rows = publish(env)
    members = list(upstream.members.all())
    # Select by semantic field name rather than positional field order.
    defaults = [m for m in members if next(f for f in m.payload['fields'] if f['group']=='DIRECT_SALES_ELIGIBILITY')['evidence_basis']=='OWNER_POLICY_DEFAULT']
    assert len(defaults) == 21
    for member in defaults:
        direct = next(f for f in member.payload['fields'] if f['group']=='DIRECT_SALES_ELIGIBILITY')
        assert direct['official_source_claim'] is False
    result = store.current()
    assert next(f for f in result.facts if f.share_code=='040047').status == 'SUSPENDED'
    assert next(m for m in members if m.share_code=='040047').payload['business_state']=='INELIGIBLE'


@pytest.mark.parametrize('protection', ['current','fallback','conflict','lineage','validation'])
def test_each_protection_prevents_even_old_constraint_row_gc(protection):
    from pam.market.purchase_constraints import constraint_row_eligible
    from pam.market.retention import Policy
    flags = dict(current=False, fallback=False, conflict=False, lineage=False, validation=False, known=True)
    far = datetime(2035, 1, 1, tzinfo=timezone.utc)
    assert constraint_row_eligible(Policy('test-v1'), far, source_date=date(2020,1,1), **flags)
    flags[protection] = True
    assert not constraint_row_eligible(Policy('test-v1'), far, source_date=date(2020,1,1), **flags)


def test_current_store_failure_preserves_last_valid_fact_and_all_upstream_provenance(env):
    adapter, store, upstream, rows = publish(env)
    before = store.current()
    invalid = replace(before, facts=before.facts[:-1])
    with pytest.raises(ValueError):
        store.publish(invalid, upstream=upstream, reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    assert store.current() == before
    assert upstream.members.count() == 79


def test_conflict_and_revision_protections_are_real_durable_body_pins(env):
    _, store, upstream, rows = publish(env)
    from pam.market.models import RetentionPin
    for pin_class in ('UNRESOLVED_CONFLICT','EXPLICIT_HISTORICAL_EVIDENCE'):
        store.protect_revisions(rows[:1], pin_class=pin_class, reason='Isolated conflict/correction investigation')
        assert RetentionPin.objects.filter(owner_id=store.OWNER, pin_class=pin_class,
                                          target_identity=rows[0].body_id).exists()
    assert not env['service'].body_candidate(rows[0].body_id, datetime(2035,1,1,tzinfo=timezone.utc)).eligible


def test_constraint_publication_writes_only_market_tables(env):
    adapter, store, upstream = source04(env)
    writes = []
    def inspect_write(execute, sql, params, many, context):
        if sql.lstrip().split(' ',1)[0].upper() in {'INSERT','UPDATE','DELETE','REPLACE'}:
            writes.append(sql)
        return execute(sql, params, many, context)
    with connection.execute_wrapper(inspect_write):
        store.publish(adapter.load_packaged(), upstream=upstream, reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    assert writes
    assert all('market_' in sql for sql in writes)
    assert all(all(name not in sql.lower() for name in ('strategy_', 'accounts_', 'order_', 'replacement_')) for sql in writes)


def test_publication_performs_all_file_io_outside_short_write(env, monkeypatch):
    adapter, store, upstream = source04(env)
    calls = []
    for name in ('read', 'write', '_read_bytes'):
        original = getattr(env['store'], name)
        def guarded(*args, _name=name, _original=original, **kwargs):
            assert not connection.in_atomic_block, f'{_name} inside saving transaction'
            calls.append(_name)
            return _original(*args, **kwargs)
        monkeypatch.setattr(env['store'], name, guarded)
    store.publish(adapter.load_packaged(), upstream=upstream,
        reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)
    assert {'read', 'write', '_read_bytes'} <= set(calls)
    assert store.current() == adapter.load_packaged()


@pytest.mark.parametrize('change', ['data', 'protection', 'core', 'policy', 'integrity',
    'migration', 'coverage', 'body_pruning', 'body_aba', 'owner', 'pin'])
def test_preflight_race_rejects_without_partial_publication(env, monkeypatch, change):
    from datetime import timedelta
    from uuid import uuid4
    from django.db.models import F
    from pam.core.transactions import bump_generation
    from pam.market.guards import _permit
    from pam.market.models import (MarketState, RawBody, ProtectionOwner, RetentionPin,
        PurchaseConstraintObservation, PurchaseConstraintArtifact, PurchaseConstraintValidationWindow)
    adapter, store, upstream, rows = publish(env)
    previous = adapter.load_packaged()
    next_candidate = adapter.load_packaged(snapshot_version='WU016-RACE-CANDIDATE')
    protected = (PurchaseConstraintObservation, PurchaseConstraintArtifact, PurchaseConstraintValidationWindow)
    counts = [model.objects.count() for model in protected]
    pins = RetentionPin.objects.filter(owner_id=store.OWNER).count()
    original = store._stage
    def stage_then_change(candidate, reader):
        staged = original(candidate, reader)
        if change in {'data', 'protection'}:
            field = change+'_generation'
            MarketState.objects.filter(pk=1).update(**{field: F(field)+1})
        elif change == 'core':
            bump_generation()
        elif change == 'policy':
            env['r'].configure_policy(env['r'].Policy('WU016-RACE-POLICY'))
        elif change in {'integrity', 'migration', 'coverage'}:
            field = {'integrity':'integrity_ok', 'migration':'migration_complete', 'coverage':'protection_complete'}[change]
            state = MarketState.objects.get(pk=1)
            MarketState.objects.filter(pk=1).update(**{field: not getattr(state, field)})
        elif change.startswith('body_'):
            identity = rows[0].body_id
            with _permit(('body', identity)):
                RawBody.objects.filter(pk=identity).update(availability='PRUNING', prune_intent=uuid4())
                if change == 'body_aba':
                    RawBody.objects.filter(pk=identity).update(availability='PRUNED')
                    RawBody.objects.filter(pk=identity).update(availability='PRESENT', prune_intent=None)
        elif change == 'owner':
            ProtectionOwner.objects.create(name='wu016-race-owner', version='owner-protocol-v1')
        elif change == 'pin':
            state = MarketState.objects.select_related('policy').get(pk=1)
            RetentionPin.objects.create(group=uuid4(), owner_id='test-owner', reference='race',
                pin_class='EXPLICIT_HISTORICAL_EVIDENCE', reason='Simulated concurrent protection',
                target_kind='body', target_identity=rows[0].body_id, durable=True,
                policy_version=state.policy.version, protection_version=state.protection_generation)
        return staged
    monkeypatch.setattr(store, '_stage', stage_then_change)
    with pytest.raises(ValueError, match='changed|fence|Concurrent'):
        store.publish(next_candidate, upstream=upstream, reader=lambda path: (ROOT/path).read_bytes(),
            created_at=NOW+timedelta(seconds=1))
    assert [model.objects.count() for model in protected] == counts
    assert RetentionPin.objects.filter(owner_id=store.OWNER).count() == pins
    assert store._versions()[0][0] == previous.snapshot_version


def test_generation_is_captured_before_protected_file_verification(env, monkeypatch):
    from datetime import timedelta
    from django.db.models import F
    from pam.market.models import MarketState, PurchaseConstraintObservation
    adapter, store, upstream, _ = publish(env)
    original = store._required_files
    def verify_then_change():
        original()
        MarketState.objects.filter(pk=1).update(protection_generation=F('protection_generation')+1)
    monkeypatch.setattr(store, '_required_files', verify_then_change)
    with pytest.raises(ValueError, match='changed|fence|Concurrent'):
        store.publish(adapter.load_packaged(snapshot_version='WU016-PROTECTED-FILE-RACE'), upstream=upstream,
            reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW+timedelta(seconds=1))
    assert PurchaseConstraintObservation.objects.count() == 79
