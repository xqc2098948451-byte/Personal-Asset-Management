"""Closed current-source SQLite projection; no live wire or Linux qualification claims."""
from copy import deepcopy
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import sqlite3
from uuid import UUID,uuid4

import pytest

from tests.integration.test_split_backup import env, market_template, history_env
from tests.integration.test_split_market import nav, roots, load, records
from tests.integration.test_split_encryption import fake_age

NOW = datetime(2026, 10, 29, 9, tzinfo=timezone.utc)


def test_market_attach_preserves_personal_collection_generation(all_sources, tmp_path, fake_age):
    from pam.backup.split_market import restore_split_backup
    from pam.jobs.models import SystemSetting
    from tests.integration.test_market_backup_retirement import pair
    e = all_sources
    SystemSetting.objects.create(key='collection-business-generation-v1', version=7,
        value={'generation': 19})
    with sqlite3.connect(e['db']) as db:
        before=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',
            ('collection-business-generation-v1',)).fetchone()
    packages, restores = roots(tmp_path)
    result = pair(e, packages, fake_age)
    receipt = restore_split_backup(result, packages, restores, 'generation-preserved', owner=e['owner'])
    with sqlite3.connect(receipt.target / 'database.sqlite3') as db:
        assert db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',
            ('collection-business-generation-v1',)).fetchone() == before
        assert db.execute('SELECT count(*) FROM market_observation').fetchone()[0] > 0
        assert db.execute('PRAGMA foreign_key_check').fetchone() is None
    assert receipt.record.status == 'PASS'


def test_all_sources_current_publication_verifies_the_manifest_schema(all_sources, tmp_path, fake_age):
    from pam.backup.retirement import publish_verified_market_current, verify_market_current
    from tests.integration.test_market_backup_retirement import pair
    packages, restores = roots(tmp_path)
    result = pair(all_sources, packages, fake_age)
    manifest, _ = load(packages, result.market_record)
    assert manifest['schema_version'] == 2
    current = publish_verified_market_current(result, packages, restores, 'current-v2', owner=all_sources['owner'])
    verified = verify_market_current(packages, owner=all_sources['owner'])
    assert current['revision_sha256'] == verified['revision_sha256']
    assert current['market_manifest_sha256'] == result.market_record.manifest_sha256


@pytest.mark.parametrize('tamper', [False, True])
def test_complete_original_native_publication_without_another_restore(all_sources, tmp_path, fake_age, tamper):
    import importlib.util
    from pathlib import Path
    from pam.backup.models import BackupRecord, RestoreTestRecord
    from pam.backup.retirement import publish_verified_market_current, verify_market_current, MarketLifecycleError
    from pam.backup.split_market import restore_split_backup
    from tests.integration.test_market_backup_retirement import pair
    path = Path(__file__).resolve().parents[3] / 'ops/server/backup_proof_runtime.py'
    spec = importlib.util.spec_from_file_location('backup_proof_operator', path)
    operator = importlib.util.module_from_spec(spec); spec.loader.exec_module(operator)
    packages, restores = roots(tmp_path)
    old = pair(all_sources, packages, fake_age)
    before = publish_verified_market_current(old, packages, restores, 'before-repair', owner=all_sources['owner'])
    result = pair(all_sources, packages, fake_age)
    receipt = restore_split_backup(result, packages, restores, 'interrupted-native', owner=all_sources['owner'])
    counts = (BackupRecord.objects.count(), RestoreTestRecord.objects.count())
    if tamper:
        marker = receipt.target / 'RESTORE_DISABLED.json'
        value = json.loads(marker.read_bytes()); value['scheduler'] = True
        from pam.backup.split_contract import canonical
        marker.write_bytes(canonical(value))
        with pytest.raises(MarketLifecycleError):
            operator.seal_original_restore(result, packages, restores, 'interrupted-native', receipt.record.pk, all_sources['owner'], before['revision_sha256'])
        assert verify_market_current(packages, owner=all_sources['owner'])['revision_sha256'] == before['revision_sha256']
    else:
        after = operator.seal_original_restore(result, packages, restores, 'interrupted-native', receipt.record.pk, all_sources['owner'], before['revision_sha256'])
        assert after['backup_id'] == str(result.market_record.pk)
        assert after['restore_receipt_id'] == str(receipt.record.pk)
        assert verify_market_current(packages, owner=all_sources['owner'])['revision_sha256'] == after['revision_sha256']
    assert (BackupRecord.objects.count(), RestoreTestRecord.objects.count()) == counts


def quote_metadata_fixture(e, *, day=date(2026, 10, 28), publish=True, prepared_only=False, buy='101.25', sell=None,
                           code=None, bond_type=None, profile_id='CHINABOND_ABC_0002', physical_archive=False):
    """Construct a native guarded DB fixture, never call/replace physical qualification.

    On Linux the caller can exercise the physical archive. Otherwise the
    fixture records synthetic bytes using normal local BodyStore.write, then
    exercises the existing guarded PREPARED -> PUBLISHED metadata transition.
    The metadata path does not attest Linux durability.
    """
    from dataclasses import replace
    from pam.core.transactions import run_short_write
    from pam.market import body_intents
    from pam.market.models import RawBody, RawMarketEvidence, ProtectionOwner
    from pam.market.official_profiles import registered_profile
    from pam.market.source05_evidence import prepare_source05
    from pam.market.retention import _pin_body
    from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate, _project_rows
    from pam.market.bond_quotes import DateBindingEvidence
    from pam.market.bond_quote_store import BondQuoteStore
    from tests.collector.test_body_write_intents import wire
    from tests.collector.test_chinabond_abc_adapter import payload, raw
    profile = registered_profile(profile_id)
    value=payload(1)
    value['cashBondList'][0]['sellDirtyPrice']=buy
    if sell is not None: value['cashBondList'][0]['buyDirtyPrice']=sell
    if code is not None: value['cashBondList'][0]['bondCode']=code
    if bond_type is not None: value['cashBondList'][0]['bondFeature']=bond_type
    response = replace(wire(raw(value)), captured_at=NOW, profile_id=profile.profile_id)
    request = profile.request_body(day.isoformat())
    intent = prepare_source05(response, quotation_date=day.isoformat(), request_bytes=request,
        request_sha256=sha256(request).hexdigest(), method=profile.method, host=profile.host, path=profile.path)
    if prepared_only:
        return intent
    def stage():
        RawBody.objects.get_or_create(content_hash=response.sha256, defaults={'size': len(response.body)})
        evidence = RawMarketEvidence.objects.create(source=intent.source, body_id=response.sha256,
            content_hash=response.sha256, size=len(response.body), fetched_at=NOW,
            mime_type=response.mime_type, request_path=profile.path, parser_version=profile.validator_binding)
        ProtectionOwner.objects.get_or_create(name=body_intents.OWNER, defaults={'version':'owner-protocol-v1'})
        reference = ':'.join(('SOURCE05', profile.profile_id, profile.version, profile.validator_binding,
            intent.pk.hex, evidence.pk.hex))
        _pin_body(body_intents.OWNER, reference, response.sha256, pin_class='SOURCE_VALIDATION',
            reason='Synthetic closed SQLite metadata fixture only', durable=True, group=intent.pk,
            scope=body_intents._scope(intent, evidence))
        body_intents._mark_published(intent, evidence, 'SYNTHETIC_SQLITE_FIXTURE_NO_PHYSICAL_CLAIM')
        return evidence
    if physical_archive:
        evidence = body_intents.publish_intent(intent.pk, e['store'], response.body)
    else:
        e['store'].write(response.body)
        evidence = run_short_write(stage)
    if not publish:
        return evidence
    candidate = ChinaBondQuoteCandidate(profile.source_id, profile.profile_id, profile.version,
        profile.validator_binding, evidence.pk, response.sha256, day.isoformat(), NOW,
        _project_rows(json.loads(response.body)))
    binding = DateBindingEvidence(day, day, str(evidence.pk), str(evidence.pk), str(evidence.pk),
        evidence.pk, response.sha256, profile.validator_binding, True, 'CONFLICT_FREE')
    return BondQuoteStore(e['store'], e['owners']).publish(candidate, date_binding=binding, created_at=NOW)


@pytest.fixture
def all_sources(history_env):
    e = history_env
    from tests.collector.test_purchase_constraints import publish as fund_publish
    from tests.collector.test_bond_contracts import publish as bond_publish
    nav(e, '000307', date(2026,10,26), '1')
    e['old_nav'] = nav(e, '000307', date(2026,10,27), '2')
    e['latest_nav'] = nav(e, '000307', date(2026,10,28), '3')
    _, _, e['universe'], e['constraints'] = fund_publish(e)
    _, e['bond_revision'] = bond_publish(e)
    e['quote'] = quote_metadata_fixture(e)
    e['unbound_evidence']=quote_metadata_fixture(e, day=date(2026,10,29), publish=False,buy='103')
    e['prepared_intent'] = quote_metadata_fixture(e, prepared_only=True)
    return e


def test_populated_current_sources_publish_and_restore_with_native_guards(all_sources, tmp_path):
    from pam.backup.split_market import create_split_backup, restore_split_backup
    e = all_sources
    packages, restores = roots(tmp_path)
    pair = create_split_backup(e['store'], packages, owner=e['owner'])
    manifest, payload = load(packages, pair.market_record)
    assert manifest['schema_version'] == 2
    assert manifest['source_scope'] == 'ALL_CONFIRMED_CURRENT_WITH_EXPLICIT_PROTECTION'
    assert len(records(payload, 'market_funduniversemember')) == 79
    assert len(records(payload, 'market_purchaseconstraintobservation')) == 79
    assert len(records(payload, 'market_bondquoteside')) == 2
    assert records(payload, 'market_bondinstrumentrevision')[0]['id'] == e['bond_revision'].pk.hex
    assert all(r['state'] == 'PUBLISHED' for r in records(payload, 'market_rawbodywriteintent'))
    assert len(records(payload, 'market_rawbodywriteintent')) == 1
    assert e['prepared_intent'].pk.hex not in {r['id'] for r in records(payload,'market_rawbodywriteintent')}
    assert e['old_nav'].pk.hex not in {r['id'] for r in records(payload,'market_observation')}
    receipt = restore_split_backup(pair, packages, restores, 'all-sources', owner=e['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3') as db:
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        assert db.execute('SELECT COUNT(*) FROM market_funduniversemember').fetchone() == (79,)
        assert db.execute('SELECT COUNT(*) FROM market_rawbodywriteintent WHERE state!=?', ('PUBLISHED',)).fetchone() == (0,)
        assert db.execute('SELECT COUNT(*) FROM market_sourcerefreshpolicy WHERE enabled!=0').fetchone() == (0,)
        assert db.execute('SELECT COUNT(*) FROM market_bondquoterefreshstate').fetchone() == (0,)
        assert db.execute('SELECT COUNT(*) FROM jobs_jobdefinition WHERE enabled!=0').fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name='market_bond_quote_snapshot_guard'").fetchone() == (1,)
    assert json.loads((receipt.target/'RESTORE_DISABLED.json').read_bytes())['external_requests'] is False


def test_personal_alone_contains_no_market_even_with_all_sources(all_sources, tmp_path):
    from pam.backup.split_market import create_split_backup
    from pam.backup.split_restore import restore_personal
    e=all_sources
    packages, restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    receipt=restore_personal(pair.personal_record,packages,restores,'personal',owner=e['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(restores/'personal'/'database.sqlite3') as db:
        assert db.execute('SELECT COUNT(*) FROM market_funduniversemember').fetchone()==(0,)
        assert db.execute('SELECT COUNT(*) FROM market_bondquotesnapshot').fetchone()==(0,)
        assert db.execute('SELECT COUNT(*) FROM market_rawbodywriteintent').fetchone()==(0,)


@pytest.mark.parametrize('mutation',['missing_intent','bad_owner','bad_member_hash','missing_artifact','bad_side'])
def test_closed_source_tampering_rejected_before_import(all_sources, mutation):
    from pam.backup import split_all_sources_contract as c
    from pam.backup.restore import RestoreInvalid
    from pam.backup import split_contract as personal
    with sqlite3.connect(all_sources['db']) as db:
        personal_tables=personal.projection(db)
        tables, *_ = c.select_projection(db, NOW.isoformat(), personal_tables)
    tables=deepcopy(tables)
    if mutation=='missing_intent': tables['market_rawbodywriteintent']['rows'].clear()
    elif mutation=='bad_owner':
        col=c.TABLES['market_retentionpin'].index('owner_id')
        tables['market_retentionpin']['rows'][0][col]='UNKNOWN_OWNER'
    elif mutation=='bad_member_hash':
        col=c.TABLES['market_funduniversemember'].index('payload_hash')
        tables['market_funduniversemember']['rows'][0][col]='0'*64
    elif mutation=='missing_artifact': tables['market_funduniverseartifact']['rows'].pop()
    else:
        col=c.TABLES['market_bondquoteside'].index('price')
        tables['market_bondquoteside']['rows'][0][col]='123.45'
    with pytest.raises(RestoreInvalid): c.validate_semantics(tables,NOW.isoformat(),personal_tables)


def test_legacy_nav_only_package_stays_readable(history_env,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    e=history_env
    nav(e,'000307',date(2026,10,28))
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,_=load(packages,pair.market_record)
    assert manifest['schema_version']==1
    assert restore_split_backup(pair,packages,restores,'legacy',owner=e['owner']).status=='PASS'


def test_confirmed_eid_nav_without_six_only_admission_reparses_and_restores(history_env,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    from pam.market.confirmed_funds import resolve_confirmed_nav_contract,parse_confirmed_nav
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    from pam.market.observations import accept
    from tests.collector.test_confirmed_funds import nav_body
    e=history_env
    contract=resolve_confirmed_nav_contract('000834')
    source=register_source(contract.spec)
    raw=nav_body()
    typed=parse_confirmed_nav(contract,raw,observed_on=date(2026,10,29)).nav
    receipt=archive(source,e['store'],raw,fetched_at=NOW,mime_type='application/json',
        request_path=contract.spec.paths[0],parser_version='EID_EXACT_NAV_V1',as_of_date=None)
    evidence=archive(source,e['store'],raw,fetched_at=NOW,mime_type='application/json',
        request_path=contract.spec.paths[0],parser_version='EID_EXACT_NAV_V1',as_of_date=typed.as_of_date)
    observation=accept(source,evidence,typed,observed_on=date(2026,10,29))
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,pair.market_record)
    assert manifest['schema_version']==2
    assert records(payload,'market_sourceadmission')==[]
    assert len(records(payload,'market_rawmarketevidence'))==2
    assert any(r['id']==receipt.pk.hex and r['as_of_date'] is None for r in records(payload,'market_rawmarketevidence'))
    assert records(payload,'market_observation')[0]['id']==observation.pk.hex
    assert restore_split_backup(pair,packages,restores,'eid',owner=e['owner']).status=='PASS'


def test_official_live_nav_without_six_only_admission_reparses_and_restores(history_env,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    from pam.market.fund_live_nav import resolve_live_nav_contract,parse_live_nav
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    from pam.market.observations import accept
    from tests.collector.test_fund_live_nav import body

    e=history_env
    contract=resolve_live_nav_contract('160213')
    source=register_source(contract.spec)
    raw=body()
    typed=parse_live_nav(contract,raw,observed_on=date(2026,11,2)).nav
    evidence=archive(source,e['store'],raw,fetched_at=datetime(2026,11,2,9,tzinfo=timezone.utc),
        mime_type='application/json',request_path=contract.spec.paths[0],
        parser_version=contract.parser,as_of_date=typed.as_of_date)
    observation=accept(source,evidence,typed,observed_on=date(2026,11,2))
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,pair.market_record)
    assert manifest['schema_version']==2
    assert records(payload,'market_sourceadmission')==[]
    assert records(payload,'market_observation')[0]['id']==observation.pk.hex
    assert restore_split_backup(pair,packages,restores,'official-live',owner=e['owner']).status=='PASS'


def test_failed_eid_raw_receipt_without_observation_stays_undated(history_env):
    from pam.backup import split_all_sources_contract as c,split_contract as personal
    from pam.market.confirmed_funds import resolve_confirmed_nav_contract
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    e=history_env
    contract=resolve_confirmed_nav_contract('000834')
    source=register_source(contract.spec)
    ev=archive(source,e['store'],b'{"schema":"rejected-response"}',fetched_at=NOW,mime_type='application/json',
        request_path=contract.spec.paths[0],parser_version='EID_EXACT_NAV_V1',as_of_date=None)
    with sqlite3.connect(e['db']) as db:
        personal_tables=personal.projection(db)
        tables,*_=c.select_projection(db,NOW.isoformat(),personal_tables,
            report_dependencies=dict(evidence_ids=[str(ev.pk)],publication_refs=[]))
    assert c.records(tables,'market_observation')==[]
    assert c.records(tables,'market_rawmarketevidence')[0]['as_of_date'] is None
    c.validate_body_provenance(tables,e['store'].read,NOW.isoformat())


def test_historical_nav_receipt_retains_its_parse_and_observation(history_env):
    from pam.backup import split_all_sources_contract as contract, split_contract as personal
    from pam.market.evidence import archive
    from pam.market.observations import accept, record_attempt

    env = history_env
    day = date(2026, 10, 26)
    historical = nav(env, '000307', day)
    original = historical.evidence
    repeated = archive(original.source, env['store'], env['store'].read(original.body_id) + b'\n',
        fetched_at=NOW, mime_type=original.mime_type, request_path=original.request_path,
        parser_version=original.parser_version, as_of_date=day)
    typed = env['c'].NAV('000307', 'A', 'CNY', day, env['c'].Decimal('1'), env['c'].Decimal('2'))
    assert accept(original.source, repeated, typed, observed_on=NOW.date()).pk == historical.pk
    record_attempt(original.source, access_success=True, evidence=repeated)
    latest = nav(env, '000307', date(2026, 10, 28))

    with sqlite3.connect(env['db']) as db:
        tables, *_ = contract.select_projection(db, NOW.isoformat(), personal.projection(db),
            report_dependencies={'evidence_ids': [str(repeated.pk)], 'publication_refs': []})

    assert {row['id'] for row in contract.records(tables, 'market_observation')} == {historical.pk.hex, latest.pk.hex}
    assert any(row['evidence_id'] == repeated.pk.hex and row['observation_identity'] == historical.pk.hex
        for row in contract.records(tables, 'market_evidenceparse'))
    contract.validate_body_provenance(tables, env['store'].read, NOW.isoformat())


def test_quote_maturity_revision_and_enrichment_relation_restore_with_exact_raw_fk(history_env,tmp_path):
    from tests.collector.test_bond_contracts import publish as bond_publish
    from pam.market.bond_quotes import CATEGORIES
    from pam.market.models import BondEnrichmentRequest
    from pam.backup.split_market import create_split_backup,restore_split_backup
    e=history_env
    _,revision=bond_publish(e)
    bond_type=next(name for name,category in CATEGORIES.items() if category==revision.payload['category'])
    quote=quote_metadata_fixture(e,code=revision.code,bond_type=bond_type)
    sides=list(quote.snapshot.sides.all())
    assert len(sides)==2 and all(r.maturity_revision_id==revision.pk for r in sides)
    BondEnrichmentRequest.objects.create(code=revision.code,origin='ABC_QUOTE',reference=str(quote.snapshot.pk),
        quote_identities=[str(r.pk) for r in sides])
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    receipt=restore_split_backup(pair,packages,restores,'maturity',owner=e['owner'])
    with sqlite3.connect(receipt.target/'database.sqlite3') as db:
        assert db.execute('SELECT DISTINCT maturity_revision_id FROM market_bondquoteside').fetchall()==[(revision.pk.hex,)]
        assert db.execute('SELECT origin,code FROM market_bondenrichmentrequest').fetchall()==[('ABC_QUOTE',revision.code)]
        assert db.execute('SELECT DISTINCT ytm_status,ytm_value,ytm_reason FROM market_bondquoteside').fetchall()==[('NOT_EVALUATED',None,'CURRENT_CONVENTIONS_UNPROVEN')]
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_cross_snapshot_enrichment_closes_every_quote_reference_and_restores_native_guards(history_env,tmp_path):
    from tests.collector.test_bond_contracts import publish as bond_publish
    from pam.market.adapters.bond_contracts import BondContractAdapter
    from pam.market.bond_quotes import CATEGORIES
    from pam.market.models import BondEnrichmentRequest,RawBodyWriteIntent,RetentionPin,PinRelease
    from pam.backup import split_all_sources_contract as c,split_contract as personal
    from pam.backup.split_market import create_split_backup,restore_split_backup
    e=history_env
    _,revision=bond_publish(e)
    bond_type=next(name for name,category in CATEGORIES.items() if category==revision.payload['category'])
    snapshots=[quote_metadata_fixture(e,day=date(2026,10,day),buy=price,code=revision.code,bond_type=bond_type).snapshot
        for day,price in ((26,'99'),(27,'100'),(28,'101'))]
    oldest=snapshots[0].sides.get(side='CLIENT_BUY')
    latest=snapshots[-1].sides.get(side='CLIENT_BUY')
    # Ordinary old quote history is not independently a projection seed.
    with sqlite3.connect(e['db']) as db:
        ordinary,*_=c.select_projection(db,NOW.isoformat(),personal.projection(db))
    assert oldest.pk.hex not in {r['id'] for r in c.records(ordinary,'market_bondquoteside')}
    BondContractAdapter(e['store'],e['owners']).enrich_quote_snapshot([oldest.pk,latest.pk],
        protected_codes=[],reference='cross-snapshot-explicit-request',as_of=date(2026,10,29),collect=False)
    request=BondEnrichmentRequest.objects.get(origin='ABC_QUOTE')
    request.clean()
    assert set(request.quote_identities)=={str(oldest.pk),str(latest.pk)}
    before=(RawBodyWriteIntent.objects.count(),RetentionPin.objects.count(),PinRelease.objects.count())
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    _,payload=load(packages,pair.market_record)
    assert {oldest.pk.hex,latest.pk.hex}<={r['id'] for r in records(payload,'market_bondquoteside')}
    evidence_ids={snapshot.raw_evidence_id.hex for snapshot in snapshots}
    assert evidence_ids<={r['id'] for r in records(payload,'market_rawmarketevidence')}
    assert evidence_ids=={r['published_evidence_id'] for r in records(payload,'market_rawbodywriteintent') if r['state']=='PUBLISHED'}
    receipt=restore_split_backup(pair,packages,restores,'cross-snapshot',owner=e['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3') as db:
        assert set(json.loads(db.execute('SELECT quote_identities FROM market_bondenrichmentrequest').fetchone()[0]))==set(request.quote_identities)
        assert db.execute('SELECT COUNT(*) FROM market_bondquotesnapshot').fetchone()==(3,)
        assert db.execute('SELECT COUNT(*) FROM market_bondquoteside WHERE maturity_revision_id=?',(revision.pk.hex,)).fetchone()==(6,)
        assert db.execute("SELECT COUNT(*) FROM market_rawbodywriteintent WHERE state='PUBLISHED'").fetchone()==(3,)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name='market_bond_quote_enrichment_origin'").fetchone()==(1,)
    assert (RawBodyWriteIntent.objects.count(),RetentionPin.objects.count(),PinRelease.objects.count())==before


def test_latest_collection_reports_close_unpinned_eid_check_raw(all_sources,tmp_path):
    from types import SimpleNamespace
    from pam.backup.split_market import create_split_backup,restore_split_backup
    from pam.market.collection_reports import make_collection_report, write_collection_report, collection_report_dependencies
    from pam.market.confirmed_funds import CONTRACT_VERSION, _eid_spec, catalog
    from pam.market.eid_transport import EIDRequest
    from pam.market.evidence import archive
    from pam.market.registry import register_source
    from tests.collector.test_confirmed_funds import DetailFixtureClient,collection_context,NOW as CHECK_TIME
    e=all_sources
    profile=SimpleNamespace(data_root=e['store'].root.parent)
    context=collection_context(e,'fund-universe-refresh',{})
    # Replay the historical receipt shape without reviving the retired wire lane.
    client = DetailFixtureClient()
    evidence_ids, requests = [], []
    for code in catalog()['parents']:
        request = EIDRequest.detail(code)
        response = client.get(request, guard=lambda: None)
        source = register_source(_eid_spec('eid-detail-' + code, request.path))
        evidence = archive(source, e['store'], response.body, fetched_at=response.fetched_at,
            mime_type=response.headers['content-type'], request_path=request.path, parser_version=CONTRACT_VERSION)
        identity = str(evidence.pk)
        evidence_ids.append(identity)
        requests.append(dict(evidence_id=identity, request_sha256=request.digest, kind=request.kind,
            code=code, start=None, end=None, offset=request.offset, scheme=response.url.partition(':')[0]))
    count = len(evidence_ids)
    report = make_collection_report(context, 'SOURCE02', 'FAILED', attempted_at=CHECK_TIME,
        checked_at=CHECK_TIME, captured_at=CHECK_TIME, counts=dict(requested=count, received=count, published=0,
        failed=count), evidence_refs=evidence_ids, requests=requests, reason='LAST_GOOD_PRESERVED')
    write_collection_report(profile, context, report)
    dependencies=collection_report_dependencies(profile)
    assert len(dependencies['evidence_ids'])==23
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'],profile=profile)
    _,payload=load(packages,pair.market_record)
    actual={r['id'] for r in records(payload,'market_rawmarketevidence')}
    assert {UUID(i).hex for i in dependencies['evidence_ids']}<=actual
    assert restore_split_backup(pair,packages,restores,'reports',owner=e['owner']).status=='PASS'


def test_ordinary_source05_physical_history_is_audited_without_copy_or_runtime_release(history_env,tmp_path):
    from pam.backup.split_market import create_split_backup
    from pam.market.models import RawBodyWriteIntent,RetentionPin,PinRelease
    e=history_env
    old=quote_metadata_fixture(e,day=date(2026,10,26),buy='99')
    quote_metadata_fixture(e,day=date(2026,10,27),buy='100')
    quote_metadata_fixture(e,day=date(2026,10,28),buy='101')
    e['unbound_evidence']=quote_metadata_fixture(e,day=date(2026,10,29),buy='103',publish=False)
    quote_metadata_fixture(e,prepared_only=True)
    before=(RawBodyWriteIntent.objects.count(),RetentionPin.objects.count(),PinRelease.objects.count())
    packages,_=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,pair.market_record)
    assert old.snapshot.pk.hex not in {r['id'] for r in records(payload,'market_bondquotesnapshot')}
    assert e['unbound_evidence'].pk.hex not in {r['id'] for r in records(payload,'market_rawmarketevidence')}
    assert manifest['projection']['omitted_counts']['market_rawbodywriteintent']>=3
    assert manifest['projection']['source05_date_audit']['omitted_quote_dates']==[{'date':'2026-10-26','count':1}]
    assert (RawBodyWriteIntent.objects.count(),RetentionPin.objects.count(),PinRelease.objects.count())==before
    from pam.core.transactions import run_short_write
    from pam.market.retention import _pin_body
    run_short_write(lambda:_pin_body('WU017_BOND_QUOTE',str(old.snapshot.pk),old.snapshot.raw_evidence.body_id,
        pin_class='EXPLICIT_HISTORICAL_EVIDENCE',reason='Synthetic explicit formal history reference',durable=True,group=uuid4()))
    protected=create_split_backup(e['store'],packages,owner=e['owner'])
    _,protected_payload=load(packages,protected.market_record)
    assert old.snapshot.pk.hex in {r['id'] for r in records(protected_payload,'market_bondquotesnapshot')}


def test_latest_failed_quote_report_raw_keeps_completed_intent_and_protection(all_sources):
    from pam.backup import split_all_sources_contract as c,split_contract as personal
    e=all_sources
    with sqlite3.connect(e['db']) as db:
        tables,*_=c.select_projection(db,NOW.isoformat(),personal.projection(db),
            report_dependencies=dict(evidence_ids=[str(e['unbound_evidence'].pk)],publication_refs=[]))
    evidence={r['id'] for r in c.records(tables,'market_rawmarketevidence')}
    assert e['unbound_evidence'].pk.hex in evidence
    assert any(r['published_evidence_id']==e['unbound_evidence'].pk.hex and r['state']=='PUBLISHED'
        for r in c.records(tables,'market_rawbodywriteintent'))


def test_required_universe_ancestry_restores_native_pointer_chain_even_equal_timestamps(all_sources,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    from pam.market.universe_store import UniverseStore
    from pam.market.adapters.fund_universe import load_packaged
    from tests.collector.test_fund_universe import ROOT
    e=all_sources
    store=UniverseStore(e['store'],e['owners'])
    for version in ('closed-chain-v2','closed-chain-v3'):
        latest=store.publish(load_packaged(snapshot_version=version),reader=lambda path:(ROOT/path).read_bytes(),created_at=NOW)
    packages,restores=roots(tmp_path)
    pair=create_split_backup(e['store'],packages,owner=e['owner'])
    receipt=restore_split_backup(pair,packages,restores,'chain',owner=e['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3') as db:
        assert db.execute('SELECT p.snapshot_id FROM market_funduniversecurrent c JOIN market_funduniversepublication p ON p.id=c.publication_id').fetchone()==(latest.pk.hex,)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_archive_validation_never_queries_live_orm(all_sources):
    from django.db import connection
    from pam.backup import split_all_sources_contract as c,split_contract as personal
    e=all_sources
    with sqlite3.connect(e['db']) as db:
        personal_tables=personal.projection(db)
        tables,*_=c.select_projection(db,NOW.isoformat(),personal_tables)
    bodies={r['content_hash']:e['store'].read(r['content_hash']) for r in c.records(tables,'market_rawbody')}
    def forbidden(*args,**kwargs):
        raise AssertionError('Closed archive validation must not consult the live database')
    with connection.execute_wrapper(forbidden):
        c.validate_semantics(tables,NOW.isoformat(),personal_tables)
        c.validate_body_provenance(tables,bodies.__getitem__,NOW.isoformat())


def test_market_backup_reparses_quote_bodies_for_all_six_registered_banks(all_sources, market_template, tmp_path):
    from shutil import copyfile

    from pam.backup import split_all_sources_contract as contract, split_contract as personal
    from pam.backup.split_market import _market_import_authorizer
    from pam.market.official_profiles import QUOTE_SOURCE_PROFILES

    env = all_sources
    for source_id, profile in QUOTE_SOURCE_PROFILES.items():
        if source_id != 'SOURCE05':
            quote_metadata_fixture(env, profile_id=profile.profile_id, code='250001')
    with sqlite3.connect(env['db']) as database:
        personal_tables = personal.projection(database)
        tables, *_ = contract.select_projection(database, NOW.isoformat(), personal_tables)

    assert {row['profile_id'] for row in contract.records(tables, 'market_rawbodywriteintent')} == {
        profile.profile_id for profile in QUOTE_SOURCE_PROFILES.values()
    }
    contract.validate_semantics(tables, NOW.isoformat(), personal_tables)
    contract.validate_body_provenance(tables, env['store'].read, NOW.isoformat())

    target = tmp_path / 'market-restore.scratch.sqlite3'
    copyfile(market_template, target)
    with sqlite3.connect(target) as restored:
        restored.execute('PRAGMA foreign_keys=ON')
        restored.execute('PRAGMA recursive_triggers=ON')
        restored.set_authorizer(_market_import_authorizer)
        contract.import_projection(restored, tables)
        assert restored.execute('PRAGMA foreign_key_check').fetchall() == []
        sources = restored.execute("""
            SELECT s.identifier FROM market_bondquotepublication p
            JOIN market_bondquotesnapshot q ON q.id=p.snapshot_id
            JOIN market_marketsource s ON s.id=q.source_id
            """).fetchall()
        assert {source for source, in sources} == set(QUOTE_SOURCE_PROFILES)


def test_raw_quote_reparse_rejects_self_consistent_provenance_rewrite(all_sources):
    from pam.backup import split_all_sources_contract as c,split_contract as personal
    from pam.backup.restore import RestoreInvalid
    from pam.market.contracts import canonical
    e=all_sources
    with sqlite3.connect(e['db']) as db:
        personal_tables=personal.projection(db)
        tables,*_=c.select_projection(db,NOW.isoformat(),personal_tables)
    bodies={r['content_hash']:e['store'].read(r['content_hash']) for r in c.records(tables,'market_rawbody')}
    side=tables['market_bondquoteside']['rows'][0]
    provenance_col=c.TABLES['market_bondquoteside'].index('field_provenance')
    changed=json.loads(side[provenance_col]);changed['price']='FORGED_SOURCE_CLAIM'
    side[provenance_col]=canonical(changed)
    row=dict(zip(c.TABLES['market_bondquoteside'],side,strict=True))
    snapshot=tables['market_bondquotesnapshot']['rows'][0]
    manifest_col=c.TABLES['market_bondquotesnapshot'].index('manifest')
    manifest=json.loads(snapshot[manifest_col])
    for payload in manifest['sides']:
        if (payload['instrument_code'],payload['side'])==(row['instrument_code'],row['side']): payload['provenance']=changed
    snapshot[manifest_col]=canonical(manifest)
    snapshot[c.TABLES['market_bondquotesnapshot'].index('snapshot_hash')]=sha256(canonical(manifest).encode()).hexdigest()
    c.validate_semantics(tables,NOW.isoformat(),personal_tables)
    with pytest.raises(RestoreInvalid): c.validate_body_provenance(tables,bodies.__getitem__,NOW.isoformat())


@pytest.mark.parametrize('changed',[None,'report_sha256','scope_sha256','contract_sha256','rc_manifest_sha256',
    'profile_sha256','current_revision_sha256','personal_backup_id','market_backup_id','snapshot_id',
    'source_snapshot_sha256','personal_hash','market_hash'])
def test_source_amendment_carry_binds_exact_old_report_and_pair_without_relabelling(changed):
    from pam.backup.trial_v2 import _validate_carried_report
    from pam.backup.trial import TrialBackupError
    from pam.backup.split_contract import canonical
    current=dict(revision_sha256='5'*64,personal_backup_id='11111111-1111-1111-1111-111111111111',
        backup_id='22222222-2222-2222-2222-222222222222',snapshot_id='33333333-3333-3333-3333-333333333333',
        source_snapshot_sha256='6'*64,personal_hash='7'*64,market_hash='8'*64)
    original=dict(scope_sha256='1'*64,contract_sha256='2'*64,rc_manifest_sha256='3'*64,profile_sha256='4'*64,
        local_day='2026-10-30',status='BACKUP_ENCRYPTED_LOCAL_ONLY',current=current)
    raw=canonical(original)
    carry={**{k:original[k] for k in ('scope_sha256','contract_sha256','rc_manifest_sha256','profile_sha256')},
        'report_sha256':sha256(raw).hexdigest(),'current_revision_sha256':current['revision_sha256'],
        'personal_backup_id':current['personal_backup_id'],'market_backup_id':current['backup_id'],
        **{k:current[k] for k in ('snapshot_id','source_snapshot_sha256','personal_hash','market_hash')}}
    if changed:
        carry[changed]='0'*64
        with pytest.raises(TrialBackupError): _validate_carried_report(raw,original,carry)
    else:
        before=deepcopy(original)
        assert _validate_carried_report(raw,original,carry) is original
        assert original==before and original['rc_manifest_sha256']=='3'*64
