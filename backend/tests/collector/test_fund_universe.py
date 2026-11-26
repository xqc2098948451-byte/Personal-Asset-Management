"""WU014 accepted-artifact conservation and migrated disk-SQLite publication."""
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import csv
import importlib.util
import json
from pathlib import Path
from uuid import UUID

import pytest
from django.db import connection, IntegrityError
from pam.core.errors import ImmutableRecord
from tests.collector.test_retention_foundation import env, market_template

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / 'docs/work-units'
NOW = datetime(2026, 10, 19, 3, tzinfo=timezone.utc)
MATRIX = 'SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv'
FREEZE = 'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'


@pytest.mark.parametrize(('vendor', 'stored_id'), [
    ('sqlite', '00000001000040008000000000000001'),
    ('postgresql', '00000001-0000-4000-8000-000000000001'),
])
def test_protection_reference_matches_native_uuid_concatenation(monkeypatch, vendor, stored_id):
    from pam.market.universe_store import _protection_references

    monkeypatch.setattr(connection, 'vendor', vendor)
    key = UUID('00000001-0000-4000-8000-000000000001')
    for kind in ('WU014_CURRENT', 'WU014_VALIDATION'):
        issued = _protection_references(kind, key)
        assert issued[0] == f'{kind}:{key.hex}'
        assert issued[-1] == f'{kind}:{stored_id}'
        assert _protection_references(kind, key, include_both=True) == (f'{kind}:{key.hex}', f'{kind}:{key}')


def api():
    assert importlib.util.find_spec('pam.market.universe'), 'WU014 normalized contracts missing'
    from pam.market import universe
    return universe


def adapter():
    assert importlib.util.find_spec('pam.market.adapters.fund_universe'), 'WU014 accepted-artifact adapter missing'
    from pam.market.adapters import fund_universe
    return fund_universe


def candidate(version='WU014-SOURCE02-20261018-OWNER-POLICY-20261019-V1'):
    return adapter().load_packaged(snapshot_version=version)


def rows(name):
    return list(csv.DictReader((DOCS/name).read_text(encoding='utf-8-sig').splitlines()))


def test_all_accepted_fields_and_provenance_survive_without_reclassifying_business():
    c = candidate()
    api().validate_candidate(c)
    assert len(c.members) == 79 and len({m.parent_code for m in c.members}) == 23
    assert Counter(m.business_state for m in c.members) == {
        'CURRENTLY_AVAILABLE': 29, 'TEMPORARY_CURRENT_EXCLUSION': 48, 'INELIGIBLE': 2}
    original = {(r['share_code'], r['field_group']): r for r in rows(MATRIX)}
    frozen = {r['share_code']: r for r in rows(FREEZE)}
    for m in c.members:
        assert len(m.fields) == 9
        assert json.loads(m.availability_json) == frozen[m.share_code]
        for f in m.fields:
            r = original[m.share_code, f.group]
            assert f.value_json == r['normalized_output']
            assert f.provenance_json == r['provenance']
            assert f.evidence_basis == r['evidence_basis']
            assert json.loads(f.source_record_json) == r
    policy = [m for m in c.members if m.direct_sales_evidence_basis == 'OWNER_POLICY_DEFAULT']
    assert len(policy) == 21
    assert Counter(m.business_state for m in policy) == {
        'CURRENTLY_AVAILABLE': 5, 'TEMPORARY_CURRENT_EXCLUSION': 14, 'INELIGIBLE': 2}
    for m in policy:
        direct = m.field('DIRECT_SALES_ELIGIBILITY')
        assert direct.policy_version == 'V1' and direct.policy_effective_date == date(2026, 10, 19)
        assert not direct.official_source_claim and not json.loads(direct.provenance_json)
    by_code = {m.share_code: m for m in c.members}
    assert by_code['040047'].business_state == by_code['040048'].business_state == 'INELIGIBLE'
    assert by_code['018968'].share_class == 'UNLETTERED_USD_SPOT'
    assert by_code['018969'].share_class == 'UNLETTERED_USD_CASH'
    assert json.loads(by_code['000055'].field('TARGET_ETF_RELATION').value_json)['target_etf_code'] is None
    assert c.assessment_cutoff == c.publication_version_date == date(2026, 10, 18)
    assert sha256(api().canonical_manifest(c).encode()).hexdigest() == c.manifest_hash


@pytest.mark.parametrize('mutation', ['78', 'duplicate', 'substitute', 'parent', 'class', 'currency', 'target',
                                      'field', 'provenance', 'manifest', 'cutoff', 'policy_date'])
def test_complete_counts_cannot_self_certify_wrong_scope_or_fields(mutation):
    c = candidate()
    first = c.members[0]
    members = list(c.members)
    if mutation == '78': members.pop()
    elif mutation == 'duplicate': members[0] = members[1]
    elif mutation == 'substitute': members[0] = replace(first, share_code='999999')
    elif mutation in {'parent', 'class', 'currency', 'target'}:
        attr, value = {'parent': ('parent_code', '999999'), 'class': ('share_class', 'C'),
                       'currency': ('currency', 'CNY'), 'target': ('target_index', 'SP500')}[mutation]
        members[0] = replace(first, **{attr: value})
    elif mutation == 'field': members[0] = replace(first, fields=first.fields[:-1])
    elif mutation == 'provenance':
        fields = list(first.fields); fields[0] = replace(fields[0], provenance_json='[]')
        members[0] = replace(first, fields=tuple(fields))
    elif mutation == 'manifest': c = replace(c, manifest_hash='0'*64)
    elif mutation == 'cutoff': c = replace(c, assessment_cutoff=date(2026, 10, 19))
    else:
        pos = next(i for i, m in enumerate(members) if m.direct_sales_evidence_basis == 'OWNER_POLICY_DEFAULT')
        m = members[pos]; fields = tuple(replace(f, policy_effective_date=date(2026, 10, 18))
            if f.group == 'DIRECT_SALES_ELIGIBILITY' else f for f in m.fields)
        members[pos] = replace(m, fields=fields)
    c = replace(c, members=tuple(members))
    # Rehashing the supplied content must not authorize an edited scope/field tuple.
    if mutation != 'manifest': c = replace(c, manifest_hash=sha256(api().canonical_manifest(c).encode()).hexdigest())
    with pytest.raises(ValueError): api().validate_candidate(c)


def test_accepted_bytes_are_bound_and_canonical_identity_excludes_rnd():
    a = adapter()
    c = a.load_accepted(ROOT)
    assert c == candidate()
    assert a.canonical_eid_identity('http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?rnd=123&fundId=2051', '000055') == 'CSRC_EID:fund:2051:share:000055'
    for url in ['http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=2051&fundId=9999',
                'http://evil.example/fund/disclose/fund_detail.do?fundId=2051',
                'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?rnd=123']:
        with pytest.raises(ValueError): a.canonical_eid_identity(url, '000055')
    def changed(path):
        body = (ROOT/path).read_bytes()
        return body + b'\n' if path.endswith(MATRIX) else body
    with pytest.raises(ValueError, match='hash'): a.load_accepted(ROOT, reader=changed)


def test_source_version_date_has_explicit_semantics_separate_from_policy_and_creation():
    c = candidate()
    assert getattr(c, 'publication_version_date_semantics', None) == 'ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE'
    assert c.assessment_cutoff == date(2026, 10, 18)
    assert c.members[0].field('LEGAL_IDENTITY').policy_effective_date is None
    assert any(m.field('DIRECT_SALES_ELIGIBILITY').policy_effective_date == date(2026, 10, 19) for m in c.members)
    with pytest.raises(ValueError):
        api().validate_candidate(replace(c, publication_version_date_semantics='OFFICIAL_DOCUMENT_PUBLICATION_DATE'))


def test_manifest_has_explicit_complete_coverage_state():
    assert api().manifest_payload(candidate()).get('coverage_state') == 'COMPLETE'


def test_direct_sales_signal_rejects_mutable_untyped_official_proof():
    u = api()
    signal = u.DirectSalesSignal('016452', 'YES', date(2026, 10, 18), 'ALL_MANAGER_OWN_DIRECT', True, {'untyped': 'claim'})
    with pytest.raises(ValueError):
        u.decide_direct_sales('016452', assessment_date=date(2026, 10, 19), official=(signal,),
            semantic_field_missing=True, source_check_succeeded=True)


def test_direct_sales_A_B_C_D_and_qualified_scope_precedence():
    u = api()
    def decide(signals=(), **kw):
        return u.decide_direct_sales('016452', assessment_date=date(2026, 10, 19), official=signals,
            semantic_field_missing=True, source_check_succeeded=True, **kw)
    positive = u.DirectSalesSignal('016452', 'YES', date(2026, 10, 18), 'ALL_MANAGER_OWN_DIRECT', True, 'official-proof')
    negative = replace(positive, value='NO')
    assert decide((positive,)).status == 'OFFICIAL_POSITIVE'
    default = decide()
    assert default.status == 'OWNER_POLICY_DEFAULT_POSITIVE' and default.policy_version == 'V1'
    assert default.evidence_basis == 'OWNER_POLICY_DEFAULT' and not default.official_source_claim
    assert default.source_url is None and default.document_locator is None
    assert decide((positive, negative)).status == 'OFFICIAL_NEGATIVE'
    assert decide((replace(negative, channel_scope='APP_ONLY'),)).status == 'OWNER_POLICY_DEFAULT_POSITIVE'
    for code in ['999999', '000307']:
        with pytest.raises(ValueError):
            u.decide_direct_sales(code, assessment_date=date(2026, 10, 19), official=(),
                semantic_field_missing=True, source_check_succeeded=True)
    assert u.decide_direct_sales('016452', assessment_date=date(2026, 10, 19), official=(),
        semantic_field_missing=True, source_check_succeeded=False).status == 'UNKNOWN'
    assert u.decide_direct_sales('016452', assessment_date=date(2026, 10, 18), official=(),
        semantic_field_missing=True, source_check_succeeded=True).status == 'UNKNOWN'
    assert decide((replace(negative, share_code='016453'),)).status == 'OWNER_POLICY_DEFAULT_POSITIVE'
    assert decide((replace(negative, current=False),)).status == 'OWNER_POLICY_DEFAULT_POSITIVE'


def storage(env):
    assert importlib.util.find_spec('pam.market.universe_store'), 'WU014 atomic storage missing'
    from pam.market.universe_store import UniverseStore
    return UniverseStore(env['store'], env['owners'])


def publish(s, c=None):
    return s.publish(c or candidate(), reader=lambda path: (ROOT/path).read_bytes(), created_at=NOW)


def test_complete_atomic_publication_and_last_valid_source_failure(env):
    s = storage(env); snap = publish(s)
    assert s.current().pk == snap.pk and snap.members.count() == 79
    assert snap.assessment_cutoff == snap.publication_version_date == date(2026, 10, 18)
    assert snap.created_at == NOW and snap.coverage['official_eid_field_cells'] == 690
    assert snap.publication_version_date_semantics == 'ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE'
    m = snap.members.get(share_code='040047')
    assert m.business_state == 'INELIGIBLE' and m.direct_sales_evidence_basis == 'OWNER_POLICY_DEFAULT'
    assert m.policy_version == 'V1' and m.policy_effective_date == date(2026, 10, 19)
    pins = set(env['m'].RetentionPin.objects.values_list('id', flat=True))
    for bad in [replace(candidate('v2'), members=candidate().members[:-1]),
                replace(candidate('v2'), members=(replace(candidate().members[0], parent_code='999999'),)+candidate().members[1:])]:
        with pytest.raises(ValueError): publish(s, bad)
    def failure(): raise OSError('accepted source artifact unavailable')
    result = s.load_and_publish(failure, reader=lambda path: b'', created_at=NOW+timedelta(days=1))
    assert result.reason == 'SOURCE_LOAD_FAILED' and result.snapshot.pk == snap.pk
    assert s.current().assessment_cutoff == date(2026, 10, 18)
    assert pins == set(env['m'].RetentionPin.objects.values_list('id', flat=True))


def test_invalid_artifact_bytes_and_mutable_lookalike_candidate_fail_before_pointer_change(env):
    s = storage(env); old = publish(s)
    before = set(env['m'].RetentionPin.objects.values_list('id', flat=True))
    with pytest.raises(ValueError, match='hash'):
        s.publish(candidate('v2'), reader=lambda path: b'changed bytes', created_at=NOW)
    changed = replace(candidate('v2'), members=list(candidate().members))
    with pytest.raises(ValueError): publish(s, changed)
    assert s.current().pk == old.pk and env['m'].FundUniverseSnapshot.objects.count() == 1
    assert before == set(env['m'].RetentionPin.objects.values_list('id', flat=True))


def test_unpublished_staging_never_becomes_current_even_with_forged_complete_label(env):
    s = storage(env); old = publish(s)
    from pam.market.guards import _permit
    c = candidate('staged-v2')
    kwargs = dict(snapshot_version=c.snapshot_version, manifest_hash=c.manifest_hash,
        manifest=api().manifest_payload(c), assessment_cutoff=c.assessment_cutoff,
        publication_version_date=c.publication_version_date,
        publication_version_date_semantics=c.publication_version_date_semantics,
        source_version=c.source_version, acceptance=json.loads(c.acceptance_json),
        coverage=json.loads(c.coverage_json), official_dates=old.official_dates, created_at=NOW)
    with pytest.raises(IntegrityError): env['m'].FundUniverseSnapshot.objects.create(**kwargs)
    with _permit(('universe-stage', c.manifest_hash)):
        staged = env['m'].FundUniverseSnapshot.objects.create(**kwargs)
    # A service capability alone cannot skip missing persisted members or pins.
    from uuid import uuid4
    with _permit(('universe-publish', staged.pk.hex)), pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO market_funduniversepublication(id,snapshot_id,previous_snapshot_id,created_at) VALUES(%s,%s,%s,%s)',
                [uuid4().hex, staged.pk.hex, old.pk.hex, NOW])
    assert s.current().pk == old.pk and staged.members.count() == 0


@pytest.mark.parametrize('failure_stage', ['member', 'pin'])
def test_failure_during_publication_rolls_back_members_protections_and_pointer(env, monkeypatch, failure_stage):
    s = storage(env); old = publish(s)
    model = env['m'].FundUniverseMember if failure_stage == 'member' else env['m'].RetentionPin
    original = model.save; count = 0
    def fail(self, *args, **kw):
        nonlocal count
        count += 1
        if count == 3: raise ValueError('injected publication failure')
        return original(self, *args, **kw)
    before = {m: m.objects.count() for m in (env['m'].FundUniverseSnapshot, env['m'].FundUniverseMember,
        env['m'].FundUniverseArtifact, env['m'].FundUniversePublication, env['m'].RetentionPin)}
    monkeypatch.setattr(model, 'save', fail)
    with pytest.raises(ValueError, match='injected'): publish(s, candidate('v2'))
    assert s.current().pk == old.pk
    assert before == {m: m.objects.count() for m in before}


def test_immutable_history_and_current_pointer_cannot_select_unpublished_snapshot(env):
    s = storage(env); old = publish(s); new = publish(s, candidate('v2'))
    assert new.pk != old.pk and s.current().pk == new.pk
    for obj in [old, old.members.first(), old.artifacts.first(), old.publication]:
        with pytest.raises(ImmutableRecord): obj.save()
        with pytest.raises(ImmutableRecord): type(obj).objects.filter(pk=obj.pk).update(**{'pk': obj.pk})
        table = obj._meta.db_table; pk = obj._meta.pk.column
        for sql in [f'UPDATE {table} SET {pk}={pk}', f'DELETE FROM {table}',
                    f'INSERT OR REPLACE INTO {table} SELECT * FROM {table}']:
            with pytest.raises(IntegrityError):
                with connection.cursor() as cursor: cursor.execute(sql)
    for sql in ['UPDATE market_funduniversecurrent SET publication_id=publication_id',
                'DELETE FROM market_funduniversecurrent',
                'INSERT OR REPLACE INTO market_funduniversecurrent SELECT * FROM market_funduniversecurrent']:
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor: cursor.execute(sql)
    assert old.members.count() == 79 and old.manifest_hash != new.manifest_hash


def test_current_previous_validation_protect_and_ordinary_history_can_be_pruned(env):
    s = storage(env)
    one = publish(s); two = publish(s, candidate('v2')); three = publish(s, candidate('v3'))
    # Each version's locally normalized manifest has its own truthful body identity.
    body = one.artifacts.get(provenance_kind='NORMALIZED_LOCAL_MANIFEST').body_id
    assert not env['service'].body_candidate(body, NOW+timedelta(days=1000)).eligible
    window = env['m'].FundUniverseValidationWindow.objects.get()
    s.close_validation_window(window.pk, reason='Explicit scratch validation complete',
                              authorization_reference='TEST_OWNER_EXPLICIT_CLOSE')
    decision = env['service'].body_candidate(body, NOW+timedelta(days=1000))
    assert decision.eligible and env['service'].prune_body(decision)
    one.refresh_from_db()
    assert one.members.count() == 79 and one.manifest['assessment_cutoff'] == '2026-10-18'
    assert one.artifacts.get(provenance_kind='NORMALIZED_LOCAL_MANIFEST').body.availability == 'PRUNED'
    for snapshot in [two, three]:
        current_body = snapshot.artifacts.get(provenance_kind='NORMALIZED_LOCAL_MANIFEST').body_id
        assert not env['service'].body_candidate(current_body, NOW+timedelta(days=1000)).eligible
    # No local transformed artifact was inserted as HTTP/EID raw response evidence.
    assert env['m'].RawMarketEvidence.objects.count() == 0
    assert s.current().pk == three.pk
    # A new service/owner registry cannot reset the persistent validation state.
    fresh_owners = env['r'].OwnerRegistry()
    fresh_owners.register('test-owner', lambda reference: False)
    from pam.market.universe_store import UniverseStore
    restarted = UniverseStore(env['store'], fresh_owners)
    assert restarted.current().pk == three.pk
    assert restarted._resolve('WU014_VALIDATION:'+window.pk.hex) is False


def test_shared_body_other_owner_still_blocks_after_validation_close(env):
    s = storage(env); old = publish(s)
    body = old.artifacts.get(provenance_kind='NORMALIZED_LOCAL_MANIFEST').body_id
    publish(s, candidate('v2')); publish(s, candidate('v3'))
    window = env['m'].FundUniverseValidationWindow.objects.get()
    s.close_validation_window(window.pk, reason='Scratch owner instruction', authorization_reference='TEST_AUTHORITY')
    from uuid import uuid4
    state = env['m'].MarketState.objects.get(pk=1)
    env['m'].RetentionPin.objects.create(group=uuid4(), owner_id='test-owner', reference='other-required-body',
        pin_class='EXPLICIT_HISTORICAL_EVIDENCE', reason='Independent required evidence', target_kind='body',
        target_identity=body, durable=True, policy_version=state.policy.version,
        protection_version=state.protection_generation)
    assert not env['service'].body_candidate(body, NOW+timedelta(days=1000)).eligible


def test_publication_does_not_self_declare_global_protection_and_missing_present_fails(env):
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=False)
    s = storage(env); snap = publish(s)
    assert not env['m'].MarketState.objects.get(pk=1).protection_complete
    body = snap.artifacts.get(provenance_kind='NORMALIZED_LOCAL_MANIFEST').body_id
    env['store'].path(body).unlink()
    with pytest.raises(ValueError, match='missing'): publish(s, candidate('v2'))
    assert env['m'].FundUniverseSnapshot.objects.count() == 1


def test_policy_effectivity_uses_business_date_without_relabeling_utc_creation(env):
    s = storage(env)
    created_at = datetime(2026, 10, 18, 16, tzinfo=timezone.utc)  # 2026-10-19 00:00 Shanghai
    snapshot = s.publish(candidate(), reader=lambda path: (ROOT/path).read_bytes(), created_at=created_at)
    assert snapshot.created_at == created_at
    assert snapshot.publication_version_date == snapshot.assessment_cutoff == date(2026, 10, 18)
    assert snapshot.coverage_state == 'COMPLETE'


def test_initial_loading_failure_preserves_unknown_without_publishing_empty_universe(env):
    s = storage(env)
    def failure(): raise ValueError('accepted artifact integrity failure')
    result = s.load_and_publish(failure, reader=lambda path: b'', created_at=NOW)
    assert result.snapshot is None and not result.published and result.reason == 'SOURCE_LOAD_FAILED'
    assert env['m'].FundUniverseSnapshot.objects.count() == env['m'].FundUniverseMember.objects.count() == 0
    assert env['m'].RetentionPin.objects.count() == 0
