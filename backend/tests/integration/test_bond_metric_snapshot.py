import sqlite3
from datetime import datetime,timezone
import pytest
from django.db import IntegrityError,connection,transaction
from tests.integration.test_all_source_market_backup import all_sources,env,market_template,history_env,roots,load
from tests.market.test_bond_calculation_terms import body
from tests.calculation.test_publication import publication_env,calculate_publish


def publish(e):
    from pam.core.transactions import run_short_write
    from pam.market.bond_reference import ReferenceStore,HOST,PATH
    from pam.market.http import PublicResponse
    from pam.market.models import BondQuoteCurrent
    from pam.market.bond_metric_store import refresh_metrics
    q=BondQuoteCurrent.objects.select_related('quote').first().quote
    raw=body(bondCode=q.instrument_code)
    ReferenceStore(e['store'],e['owners']).publish(q.instrument_code,PublicResponse(raw,{'content-type':'application/json'},
        'https://'+HOST+PATH,datetime(2026,11,1,tzinfo=timezone.utc)),commit=run_short_write,stage_guard=lambda:None)
    return refresh_metrics(e['store'],at=datetime(2026,11,1,1,tzinfo=timezone.utc))


def test_snapshot_idempotent_exact_quote_side_and_db_immutable(all_sources):
    from pam.market import models
    assert hasattr(models,'BondMetricSnapshot')
    rows=publish(all_sources)
    assert len(rows)==2 and all(r.payload['status']=='READY'for r in rows),[r.payload['reason']for r in rows]
    assert len({r.payload['side']for r in rows})==2
    from pam.market.bond_metric_store import refresh_metrics
    again=refresh_metrics(all_sources['store'],at=datetime(2026,11,1,2,tzinfo=timezone.utc))
    assert {r.pk for r in rows}=={r.pk for r in again}
    for r in rows:r.clean()
    with pytest.raises(IntegrityError),transaction.atomic():
        with connection.cursor()as c:c.execute('UPDATE market_bondmetricsnapshot SET payload_hash=%s WHERE id=%s',['0'*64,rows[0].pk.hex])


def test_derived_metrics_backup_closes_exact_quote_reference_and_raw(all_sources,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    rows=publish(all_sources);packages,restores=roots(tmp_path)
    result=create_split_backup(all_sources['store'],packages,owner=all_sources['owner'])
    _,payload=load(packages,result.market_record)
    assert len(payload['tables']['market_bondmetricsnapshot']['rows'])==2
    receipt=restore_split_backup(result,packages,restores,'metrics',owner=all_sources['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3')as db:
        assert db.execute('SELECT count(*) FROM market_bondmetricsnapshot').fetchone()==(2,)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_captured_holding_metrics_scale_face_and_keep_exact_inputs(all_sources,publication_env):
    from pam.accounts.models import BondInstrument,BondHolding,BondHoldingRevision,AccountConfirmation
    from pam.core.transactions import run_short_write,bump_generation
    rows=publish(all_sources);sell=next(r for r in rows if r.quote.side=='CLIENT_SELL');e=publication_env
    def seed():
        instrument=BondInstrument.objects.get_or_create(bond_code=sell.quote.instrument_code)[0]
        holding=BondHolding.objects.create(owner=e['owner'],instrument=instrument)
        revision=BondHoldingRevision.objects.create(holding=holding,confirmation=AccountConfirmation.objects.get(owner=e['owner'],module='bond'),
            logical_entity_type='bond_holding',logical_entity_id=holding.pk,created_at=AccountConfirmation.objects.get(owner=e['owner'],module='bond').confirmed_at,
            as_of_date=AccountConfirmation.objects.get(owner=e['owner'],module='bond').as_of_date,source_timezone='Asia/Shanghai',face_amount_minor=100000,
            quantity_basis='DIRECT_FACE_AMOUNT',total_cost_minor=100000,operation='CREATE')
        bump_generation();return revision
    revision=run_short_write(seed)
    stamp=datetime(2026,11,1,2,tzinfo=timezone.utc)
    capture,result,published=calculate_publish(e,bond_quote_ids=(sell.quote_id,),bond_metric_ids=(sell.pk,),
        valuation_date=stamp.date(),valuation_at=stamp)
    from decimal import Decimal
    metrics=dict(result.metrics);prefix='bond.'+str(revision.pk)
    assert metrics[prefix+'.ytm'].value==Decimal(sell.payload['metrics']['ytm'])
    assert abs(metrics[prefix+'.dv01'].value-Decimal(sell.payload['metrics']['dv01_per_100'])*10)<Decimal('1e-20')
    assert metrics['bond_portfolio.duration'].value==metrics[prefix+'.duration'].value
    assert metrics[prefix+'.unrealized_pl'].value==Decimal('-8.75')
    assert metrics[prefix+'.unrealized_return'].value==Decimal('-.00875')
    assert capture.pin_groups
    import json
    saved=json.loads(capture.manifest)
    assert any(l['model']=='bond_metric_snapshot'and l['identity']==str(sell.pk)for l in saved['market'])
    from pam.calculation.inputs import pin_exact_replay,REPLAY_OWNER
    from pam.market.models import RetentionPin
    proof=pin_exact_replay(published.run_id,e['owners'],authorization_reference='Synthetic exact replay regression')
    pins=RetentionPin.objects.filter(group__in=proof.pin_groups,owner_id=REPLAY_OWNER,target_kind='body')
    assert set(pins.values_list('target_identity',flat=True))=={sell.reference.evidence.body_id,sell.quote.snapshot.raw_evidence.body_id}


def test_quote_read_returns_persisted_yield_without_recalculation_or_writes(all_sources,monkeypatch):
    from types import SimpleNamespace
    from django.test.utils import CaptureQueriesContext
    from pam.api.bonds import quotes
    import pam.calculation.bonds.market_metrics as engine
    publish(all_sources)
    monkeypatch.setattr(engine,'calculate_market_metrics',lambda *a,**kw:pytest.fail('GET must not solve yields'))
    with CaptureQueriesContext(connection)as sql:
        data,_=quotes.__wrapped__(SimpleNamespace(used=lambda *a:False),{'limit':10,'offset':0})
    assert len(data)==1 and data[0]['client_sell_ytm']['value']is not None
    assert data[0]['client_buy_ytm']['value']!=data[0]['client_sell_ytm']['value']
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE'))for q in sql)


def test_quote_read_normalizes_zero_yield_without_changing_immutable_cache(all_sources,monkeypatch):
    import re
    from types import SimpleNamespace
    from django.test.utils import CaptureQueriesContext
    from pam.api.bonds import quotes
    from pam.core.transactions import run_short_write
    from pam.market.bond_reference import ReferenceStore,HOST,PATH
    from pam.market.http import PublicResponse
    from pam.market.bond_metric_store import refresh_metrics
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    q=quote_metadata_fixture(all_sources,buy='100').snapshot.sides.get(side='CLIENT_BUY')
    raw=body(bondCode=q.instrument_code,intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,prcpl=99.44,bondAccruedDate='2026-01-25',bondMaturityDate='2027-01-25',
        periodValDate=[int(datetime(2027,1,25,tzinfo=timezone.utc).timestamp()*1000)])
    ReferenceStore(all_sources['store'],all_sources['owners']).publish(q.instrument_code,
        PublicResponse(raw,{'content-type':'application/json'},'https://'+HOST+PATH,
            datetime(2026,11,1,tzinfo=timezone.utc)),commit=run_short_write,stage_guard=lambda:None)
    rows=refresh_metrics(all_sources['store'],at=datetime(2026,11,1,1,tzinfo=timezone.utc))
    cached=next(r for r in rows if r.quote_id==q.pk)
    assert cached.payload['status']=='READY'and 'E' in cached.payload['metrics']['ytm']
    payload,hashed=cached.payload,cached.payload_hash
    import pam.calculation.bonds.market_metrics as engine
    monkeypatch.setattr(engine,'calculate_market_metrics',lambda *a,**kw:pytest.fail('GET must not solve yields'))
    monkeypatch.setattr('pam.market.bond_metric_store.calculate_market_metrics',engine.calculate_market_metrics)
    with CaptureQueriesContext(connection)as sql:
        data,_=quotes.__wrapped__(SimpleNamespace(used=lambda *a:False),{'limit':10,'offset':0})
    assert data[0]['client_buy_ytm']['value']=='0'
    for side in('client_buy_ytm','client_sell_ytm'):
        for key in('value','modified_duration','dv01_per_100'):
            assert re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?',data[0][side][key])
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE'))for q in sql)
    cached.refresh_from_db()
    assert cached.payload==payload and cached.payload_hash==hashed


@pytest.mark.parametrize('change',['frequency','redemption'])
def test_ready_model_rejects_self_consistent_terms_that_disagree_with_reference(all_sources,change):
    from dataclasses import replace
    from pam.market.bond_calculation_terms import from_payload
    from pam.calculation.bonds.market_metrics import add_months
    from pam.market.bond_metric_store import _payload,digest
    from django.core.exceptions import ValidationError
    from decimal import Decimal
    r=publish(all_sources)[0];t=from_payload(r.payload['terms'])
    forged=replace(t,period_months=6,schedule=tuple(add_months(t.start,6*i)for i in range(5)))if change=='frequency'else replace(t,redemption_per_100=Decimal(99))
    r.payload=_payload(r.quote,r.reference,forged);r.payload_hash=digest(r.payload)
    with pytest.raises(ValidationError):r.clean()


@pytest.mark.parametrize('field,value',[
    ('payload_hash','0'*64),('input_key','0'*64),('computed_at','1960-01-01 00:00:00+00:00'),('computed_at','2099-01-01 00:00:00+00:00')])
def test_archive_rejects_derived_metadata_tamper(all_sources,field,value):
    from copy import deepcopy
    from pam.backup import split_all_sources_contract as c,split_contract as personal
    from pam.backup.restore import RestoreInvalid
    publish(all_sources)
    with sqlite3.connect(all_sources['db'])as db:
        p=personal.projection(db);tables,*_=c.select_projection(db,datetime.now(timezone.utc).isoformat(),p)
    tables=deepcopy(tables);table=tables['market_bondmetricsnapshot'];table['rows'][0][table['columns'].index(field)]=value
    with pytest.raises(RestoreInvalid):c.validate_semantics(tables,datetime.now(timezone.utc).isoformat(),p)


def test_old_capture_passes_original_contract_payloads_to_readiness(all_sources,publication_env,monkeypatch):
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    from pam.accounts.models import BondInstrument,BondHolding,BondHoldingRevision,AccountConfirmation
    from pam.core.transactions import run_short_write,bump_generation
    from pam.calculation import assessment
    e=publication_env;r=all_sources['bond_revision']
    q=quote_metadata_fixture(all_sources,code=r.code).snapshot.sides.get(side='CLIENT_SELL')
    def seed():
        i=BondInstrument.objects.get_or_create(bond_code=r.code)[0];h=BondHolding.objects.create(owner=e['owner'],instrument=i)
        c=AccountConfirmation.objects.get(owner=e['owner'],module='bond')
        BondHoldingRevision.objects.create(holding=h,confirmation=c,logical_entity_type='bond_holding',logical_entity_id=h.pk,
            created_at=c.confirmed_at,as_of_date=c.as_of_date,source_timezone='Asia/Shanghai',face_amount_minor=10000,
            quantity_basis='DIRECT_FACE_AMOUNT',total_cost_minor=10000,operation='CREATE')
        bump_generation()
    run_short_write(seed);seen=[];original=assessment.calculation_readiness
    def spy(revisions,*args,**kw):seen.append(revisions);return original(revisions,*args,**kw)
    monkeypatch.setattr(assessment,'calculation_readiness',spy)
    stamp=datetime(2026,11,1,2,tzinfo=timezone.utc)
    calculate_publish(e,bond_quote_ids=(q.pk,),bond_revision_ids=(r.pk,),valuation_date=stamp.date(),valuation_at=stamp)
    assert [r.payload]in seen


def test_empty_metrics_rollback_is_only_available_before_irreversible_disclosure_activation(env):
    from django.db.migrations.executor import MigrationExecutor
    from django.db.migrations.exceptions import IrreversibleError
    from pam.market.models import BondMetricSnapshot
    assert BondMetricSnapshot.objects.count()==0
    executor=MigrationExecutor(connection);targets=executor.loader.graph.leaf_nodes()
    if ('market','0023_fund_live_disclosure')in executor.loader.applied_migrations:
        # The published forward-only disclosure schema must never be reversed
        # just to exercise the older metrics pre-activation rollback contract.
        before=set(connection.introspection.table_names())
        with pytest.raises(IrreversibleError):
            executor.migrate([('market','0021_bond_reference_snapshot')])
        assert set(connection.introspection.table_names())==before
        return
    executor.migrate([('market','0021_bond_reference_snapshot')])
    assert 'market_bondmetricsnapshot'not in connection.introspection.table_names()
    MigrationExecutor(connection).migrate(targets)
    assert 'market_bondmetricsnapshot'in connection.introspection.table_names()


def test_confirmed_face_and_cost_do_not_require_any_quote(publication_env):
    from pam.accounts.models import BondInstrument,BondHolding,BondHoldingRevision,AccountConfirmation
    from pam.core.transactions import run_short_write,bump_generation
    from decimal import Decimal
    e=publication_env
    def seed():
        i=BondInstrument.objects.create(bond_code='999901');h=BondHolding.objects.create(owner=e['owner'],instrument=i)
        c=AccountConfirmation.objects.get(owner=e['owner'],module='bond')
        BondHoldingRevision.objects.create(holding=h,confirmation=c,logical_entity_type='bond_holding',logical_entity_id=h.pk,
            created_at=c.confirmed_at,as_of_date=c.as_of_date,source_timezone='Asia/Shanghai',face_amount_minor=20000,
            quantity_basis='DIRECT_FACE_AMOUNT',total_cost_minor=19901,operation='CREATE')
        bump_generation()
    run_short_write(seed)
    old,old_result,_=calculate_publish(e)
    from pam.jobs.trial_runtime import _same_inputs
    import json
    p=json.loads(old.manifest)
    assert not _same_inputs(e['owner'].pk,dict(strategy_version_id=e['strategy'].pk,expected_generation=old.generation,
        valuation_date=old.valuation_date,expected_market_generation=p['market_generation'],data_status=p['data_status'],
        observation_ids=(),bond_metrics_enabled=True))
    capture,result,_=calculate_publish(e,bond_metrics_enabled=True)
    values=dict(result.metrics)
    assert values['bond_portfolio.face_amount'].value==Decimal(200)
    assert values['bond_portfolio.total_cost'].value==Decimal('199.01')
    assert values['bond_portfolio.ytm'].value is None and values['bond_portfolio.dv01'].value is None
    assert 'bond_portfolio.face_amount'not in dict(old_result.metrics)
    assert old.context_hash!=capture.context_hash


def test_bulk_cache_lookup_does_not_decode_large_quote_manifest_per_side(all_sources,monkeypatch):
    from pam.market.models import BondQuoteSnapshot
    from pam.market.bond_metric_store import current_metrics
    rows=publish(all_sources);field=BondQuoteSnapshot._meta.get_field('manifest');original=field.from_db_value;calls=[]
    def decode(*a,**k):calls.append(1);return original(*a,**k)
    monkeypatch.setattr(field,'from_db_value',decode)
    found=current_metrics(tuple(r.quote_id for r in rows))
    assert len(found)==2 and calls==[]


def test_reference_bank_inventory_does_not_expand_shared_manifest_per_side(all_sources,monkeypatch):
    from pam.market.models import BondQuoteSnapshot,BondQuoteCurrent
    from pam.market.bond_reference_job import sync_scope
    from datetime import date
    field=BondQuoteSnapshot._meta.get_field('manifest');decode=field.from_db_value;calls=[]
    def count(*a,**k):calls.append(1);return decode(*a,**k)
    monkeypatch.setattr(field,'from_db_value',count)
    codes=sync_scope(all_sources['store'],all_sources['owners'],as_of=date(2026,11,2))
    assert set(codes)==set(BondQuoteCurrent.objects.values_list('instrument_code',flat=True))
    # One complete validation per immutable snapshot; bank/code projection
    # must not load its large manifest again for each quotation side.
    assert len(calls)==1


def test_accepted_group_decodes_shared_snapshot_once_and_cached_refresh_skips_it(all_sources,monkeypatch):
    from pam.market.models import BondQuoteSnapshot
    from pam.market.bond_quote_store import accepted_quote_group
    from pam.market.bond_metric_store import refresh_metrics
    rows=publish(all_sources);field=BondQuoteSnapshot._meta.get_field('manifest');original=field.from_db_value;calls=[]
    def decode(*a,**k):calls.append(1);return original(*a,**k)
    monkeypatch.setattr(field,'from_db_value',decode)
    with accepted_quote_group(tuple(r.quote_id for r in rows)):pass
    assert len(calls)==1
    calls.clear()
    assert {r.pk for r in refresh_metrics(all_sources['store'])}=={r.pk for r in rows}
    assert calls==[]


def test_new_metrics_keep_scope_checks_outside_short_write(all_sources):
    from pam.core.transactions import run_short_write
    from pam.market.bond_metric_store import refresh_metrics
    checks=[]
    def scope():
        assert not connection.in_atomic_block
        run_short_write(lambda: checks.append('scope'))
    def fence():
        assert connection.in_atomic_block
        checks.append('fence')
    rows=refresh_metrics(all_sources['store'],at=datetime(2026,11,1,1,tzinfo=timezone.utc),
        guard=scope,write_guard=fence)
    assert len(rows)==2
    # Full immutable-code/profile checks are a bounded batch boundary. Each
    # insert still needs its own transactional live job/config/lease fence.
    assert 2<=checks.count('scope')<=3
    assert checks.count('fence')==len(rows)
    assert all(r.payload['status']=='NOT_EVALUATED'for r in rows)


def test_new_metric_fence_failure_does_not_publish(all_sources):
    from pam.market.bond_metric_store import refresh_metrics
    from pam.market.models import BondMetricSnapshot
    def fence():
        assert connection.in_atomic_block
        raise ValueError('STALE_JOB_CONTEXT')
    with pytest.raises(ValueError,match='STALE_JOB_CONTEXT'):
        refresh_metrics(all_sources['store'],at=datetime(2026,11,1,1,tzinfo=timezone.utc),write_guard=fence)
    assert not BondMetricSnapshot.objects.exists()


def test_mid_batch_stop_guard_blocks_next_insert_outside_transaction(all_sources):
    from pam.market.bond_metric_store import refresh_metrics
    from pam.market.models import BondMetricSnapshot
    checks=[]
    def progress():
        assert not connection.in_atomic_block
        checks.append(1)
        if len(checks)>1:raise ValueError('TRIAL_STOP')
    with pytest.raises(ValueError,match='TRIAL_STOP'):
        refresh_metrics(all_sources['store'],at=datetime(2026,11,1,1,tzinfo=timezone.utc),progress_guard=progress)
    assert BondMetricSnapshot.objects.count()==1


def test_metric_progress_scope_checks_stop_clock_and_original_profile(all_sources,tmp_path,monkeypatch):
    from types import SimpleNamespace
    from hashlib import sha256
    from pam.jobs import trial_runtime
    from pam.config import trial_lifecycle
    raw=b'fixed test profile'
    (tmp_path/'trial-profile.json').write_bytes(raw)
    for n in('test-lifetime.json','trial-start.json'):
        (tmp_path/n).write_bytes(b'{"state":"RUNNING"}')
    for f in tmp_path.iterdir():f.chmod(0o600)
    profile=SimpleNamespace(config_root=tmp_path,profile_sha256=sha256(raw).hexdigest())
    window=trial_lifecycle.LifetimeWindow(datetime(2026,11,1,tzinfo=timezone.utc),datetime(2026,11,2,tzinfo=timezone.utc))
    monkeypatch.setattr(trial_lifecycle,'_window',lambda *_:window)
    at=datetime(2026,11,1,1,tzinfo=timezone.utc)
    trial_runtime._metric_progress_scope(profile,at=at)
    marker=tmp_path/'STOP_REQUESTED';marker.write_bytes(b'STOP')
    with pytest.raises(ValueError,match='STOP'):trial_runtime._metric_progress_scope(profile,at=at)
    marker.unlink()
    with pytest.raises(ValueError,match='expired'):trial_runtime._metric_progress_scope(profile,at=window.expires_at)
    (tmp_path/'trial-profile.json').write_bytes(raw+b'changed')
    with pytest.raises(ValueError,match='profile changed'):trial_runtime._metric_progress_scope(profile,at=at)


def test_owner_discount_policy_preserves_legacy_failure_and_creates_new_cache(all_sources,tmp_path):
    from pam.core.transactions import run_short_write
    from pam.market.bond_reference import ReferenceStore,HOST,PATH
    from pam.market.http import PublicResponse
    from pam.market.models import BondQuoteCurrent,BondMetricSnapshot
    from pam.market.bond_metric_store import refresh_metrics,current_metrics,_payload,digest
    from pam.calculation.bonds.market_metrics import VERSION
    from django.test.utils import CaptureQueriesContext
    q=BondQuoteCurrent.objects.select_related('quote__snapshot__source').first().quote
    raw=body(bondCode=q.instrument_code,intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,prcpl=99.44,bondAccruedDate='2026-01-25',bondMaturityDate='2027-01-25',
        periodValDate=[int(datetime(2027,1,25,tzinfo=timezone.utc).timestamp()*1000)])
    ref=ReferenceStore(all_sources['store'],all_sources['owners']).publish(q.instrument_code,
        PublicResponse(raw,{'content-type':'application/json'},'https://'+HOST+PATH,
            datetime(2026,11,1,tzinfo=timezone.utc)),commit=run_short_write,stage_guard=lambda:None)
    payload=_payload(q,ref,reason='BOND_REDEMPTION_PROOF_MISSING')
    old_key=digest([str(q.pk),str(ref.pk),VERSION])
    old=run_short_write(lambda:BondMetricSnapshot.objects.create(quote=q,reference=ref,input_key=old_key,
        payload=payload,payload_hash=digest(payload),computed_at=datetime(2026,11,1,1,tzinfo=timezone.utc)))
    old.clean()
    rows=refresh_metrics(all_sources['store'],at=datetime(2026,11,1,2,tzinfo=timezone.utc))
    assert len(rows)==2 and all(r.payload['status']=='READY'for r in rows)
    assert old.pk not in {r.pk for r in rows}
    assert all(r.payload['terms']['redemption_reference']=='OWNER_CONFIRMED_CNY_DISCOUNT_PAR100_20261103'for r in rows)
    old.refresh_from_db();old.clean()
    assert old.payload==payload and old.input_key==old_key
    for r in rows:r.clean()
    with CaptureQueriesContext(connection)as sql:
        found=current_metrics(tuple(r.quote_id for r in rows))
    assert len(sql)==3 and {r.pk for r in found.values()}=={r.pk for r in rows}
    assert {r.pk for r in refresh_metrics(all_sources['store'])}=={r.pk for r in rows}
    # An assumption-based READY result cannot be relabelled as a legacy result.
    forged=next(r for r in rows if r.quote_id==q.pk);forged.input_key=old_key
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):forged.clean()
    # Actual backup semantic validation must accept both old and new rows.
    from pam.backup import split_all_sources_contract as contract,split_contract as personal
    with sqlite3.connect(all_sources['db'])as db:
        projection=personal.projection(db)
        tables,*_=contract.select_projection(db,datetime.now(timezone.utc).isoformat(),projection)
    contract.validate_semantics(tables,datetime.now(timezone.utc).isoformat(),projection)
    from pam.backup.split_market import create_split_backup,restore_split_backup
    packages,restores=roots(tmp_path)
    pair=create_split_backup(all_sources['store'],packages,owner=all_sources['owner'])
    receipt=restore_split_backup(pair,packages,restores,'discount-policy',owner=all_sources['owner'])
    assert receipt.status=='PASS'


def test_owner_discount_policy_keeps_legacy_unsupported_reference_failure(all_sources):
    from pam.core.transactions import run_short_write
    from pam.market.bond_reference import ReferenceStore,HOST,PATH
    from pam.market.http import PublicResponse
    from pam.market.models import BondQuoteCurrent,BondMetricSnapshot
    from pam.market.bond_metric_store import _payload,digest
    from pam.calculation.bonds.market_metrics import VERSION
    q=BondQuoteCurrent.objects.select_related('quote__snapshot__source').first().quote
    raw=body(bondCode=q.instrument_code,intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,optionTypeDesc='可赎回',bondAccruedDate='2026-01-25',
        bondMaturityDate='2027-01-25',periodValDate=[int(datetime(2027,1,25,tzinfo=timezone.utc).timestamp()*1000)])
    ref=ReferenceStore(all_sources['store'],all_sources['owners']).publish(q.instrument_code,
        PublicResponse(raw,{'content-type':'application/json'},'https://'+HOST+PATH,
            datetime(2026,11,1,tzinfo=timezone.utc)),commit=run_short_write,stage_guard=lambda:None)
    payload=_payload(q,ref,reason='BOND_OPTION_UNSUPPORTED')
    old=run_short_write(lambda:BondMetricSnapshot.objects.create(quote=q,reference=ref,
        input_key=digest([str(q.pk),str(ref.pk),VERSION]),payload=payload,payload_hash=digest(payload),
        computed_at=datetime(2026,11,1,1,tzinfo=timezone.utc)))
    old.clean()
