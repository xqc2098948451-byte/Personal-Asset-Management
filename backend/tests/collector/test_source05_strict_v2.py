"""Exact metadata-derived v2 contract; all response scalars are fabricated."""
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
import socket

import pytest

from pam.market import source05_security as security
from tests.collector.test_source05_security import REPO, synthetic, context, RISK, KEY_WORDS
from tests.collector.test_retention_foundation import env, market_template, NOW

VERSION = 'S05-REAL-OBSERVED-STRICT-v2'
METADATA = json.loads((REPO / 'docs/work-units/SOURCE05-newissue-structural-metadata-20261021-v2.json').read_bytes())
FIELDS = {row['FIELD_NAME']: row for row in METADATA['field_summary']}
VALUES = ('Bearer x', 'Basic QQ==', 'x@y.zz', 'token=x', '8888888888888888', 'eyJa.b.c')


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Strict-v2 synthetic test attempted network IO')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


def synthetic_v2():
    value = synthetic()
    row = {}
    for name, info in FIELDS.items():
        kind, = info['OBSERVED_TYPES']
        row[name] = None if kind == 'NULL' else 0 if kind == 'INTEGER' else 'X' * info['STRING_LENGTH_MAX']
    row['issuerAcct'] = 'b0000000000'  # Fabricated; does not identify any real entity.
    value['newIssueBondList'] = [deepcopy(row), deepcopy(row)]
    return value


def check(value=None, *, version=VERSION, body=None):
    args = {**context(), 'schema_version': version}
    if body is None:
        body = json.dumps(synthetic_v2() if value is None else value, ensure_ascii=True).encode('ascii')
    result = security.validate_source05_response(body, **args)
    assert set(asdict(result)) == {'accepted', 'reason', 'risk_acceptance'}
    assert 'issuerAcct' not in repr(result)
    assert 'A0000000000' not in repr(result) and 'b0000000000' not in repr(result)
    return result


def test_two_rows_and_both_exact_paths_pass_without_output():
    result = check()
    assert result.accepted and result.risk_acceptance == RISK
    value = synthetic_v2()
    value['cashBondList'] = []
    assert check(value).accepted and check(value).risk_acceptance == RISK


def test_v1_history_empty_newissue_and_versions_remain_distinct():
    assert check(synthetic(), version='S05-REAL-OBSERVED-STRICT-v1').accepted
    assert check(synthetic()).accepted
    assert not check(version='S05-REAL-OBSERVED-STRICT-v1').accepted
    assert not check(version='S05-REAL-OBSERVED-STRICT-v3').accepted


def test_resource_is_exact_metadata_extension_of_unchanged_v1():
    v1 = json.loads((REPO / 'backend/pam/market/data/source05-shape-v1.json').read_bytes())
    v2 = json.loads((REPO / 'backend/pam/market/data/source05-shape-v2.json').read_bytes())
    assert METADATA['response_sha256'] == '5e7a793fc2fc597e9159f1cf803eb05d1e7f84c782906b1d3b445b673bce3b9b'
    assert METADATA['newissue_object_row_count'] == 2 and len(FIELDS) == 55
    assert sum(row['OCCURRENCE_COUNT'] for row in FIELDS.values()) == 110
    assert METADATA['source_values_persisted'] is False
    expected = deepcopy(v1)
    expected['arrays']['$.newIssueBondList'] = {'observations': 2, 'sizes': [0, 2], 'item_types': ['OBJECT']}
    expected['objects']['$.newIssueBondList[]'] = {'observations': 2, 'fields': {
        name: {'present': info['OCCURRENCE_COUNT'], 'types': info['OBSERVED_TYPES'],
               'required_observed': True, 'nullable_observed': info['NULLABLE_OBSERVED']}
        for name, info in FIELDS.items()}, 'unique_field_sets': [sorted(FIELDS)]}
    for name, info in FIELDS.items():
        bounds = None if info['STRING_LENGTH_MAX'] is None else [info['STRING_LENGTH_MIN'], info['STRING_LENGTH_MAX']]
        expected['scalars'][info['JSON_PATH']] = {'types': info['OBSERVED_TYPES'],
            'observations': info['OCCURRENCE_COUNT'], 'null_count': info['NULL_COUNT'],
            'string_length_bounds_observed': bounds}
    assert v2 == expected
    assert v2['unknown_field_policy'] == 'REJECT'
    canonical = json.dumps(v2, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')
    assert hashlib.sha256(canonical).hexdigest() == security._PROFILE_V2_SHA256


@pytest.mark.parametrize('name', list(FIELDS))
def test_every_newissue_field_required_in_each_row(name):
    value = synthetic_v2()
    del value['newIssueBondList'][1][name]
    assert not check(value).accepted


@pytest.mark.parametrize('name', list(FIELDS))
def test_every_newissue_field_exact_type_including_null_and_bool(name):
    value = synthetic_v2()
    kind, = FIELDS[name]['OBSERVED_TYPES']
    value['newIssueBondList'][1][name] = 'X' if kind == 'NULL' else False if kind == 'INTEGER' else None
    assert not check(value).accepted


@pytest.mark.parametrize('name', [key for key, info in FIELDS.items() if info['OBSERVED_TYPES'] == ['STRING']])
def test_each_observed_string_max_enforced(name):
    value = synthetic_v2()
    value['newIssueBondList'][1][name] = 'X' * (FIELDS[name]['STRING_LENGTH_MAX'] + 1)
    assert not check(value).accepted


@pytest.mark.parametrize('bad', [None, 12345678901, True, [], {}, '', 'b000000000', 'b00000000000',
    '00000000000', 'bb000000000', 'b0000000000\n', ' b0000000000', 'b００００００００００',
    '%620000000000', 'YjAwMDAwMDAwMDA='])
def test_newissue_issuer_strict_shape_without_normalization(bad):
    value = synthetic_v2()
    value['newIssueBondList'][1]['issuerAcct'] = bad
    assert not check(value).accepted


@pytest.mark.parametrize('location', ['root', 'array_object', 'nested', 'nested_issuer', 'cash_nested'])
def test_wrong_path_or_nesting_rejected(location):
    value = synthetic_v2()
    if location == 'root': value['issuerAcct'] = 'b0000000000'
    elif location == 'array_object': value['newIssueBondList'] = value['newIssueBondList'][0]
    elif location == 'nested': value['newIssueBondList'] = [value['newIssueBondList']]
    elif location == 'nested_issuer': value['newIssueBondList'][0]['issuerAcct'] = {'issuerAcct': 'b0000000000'}
    else: value['cashBondList'][0]['issuerAcct'] = {'issuerAcct': 'A0000000000'}
    assert not check(value).accepted


@pytest.mark.parametrize('key', ['otherAcct', 'issuerAcct2', 'unreviewed', *KEY_WORDS])
def test_other_account_sensitive_or_unknown_key_rejected(key):
    value = synthetic_v2()
    value['newIssueBondList'][1][key] = 'X'
    assert not check(value).accepted


@pytest.mark.parametrize('collection', ['cashBondList', 'newIssueBondList'])
@pytest.mark.parametrize('sensitive', VALUES)
def test_complete_values_scan_in_both_lists_after_allowed_paths(collection, sensitive):
    value = synthetic_v2()
    for rows in value.values():
        for index, row in enumerate(rows):
            rows[index] = {'issuerAcct': row['issuerAcct'], **row}
    value[collection][-1]['bondFeatureEn'] = sensitive
    result = check(value)
    assert not result.accepted and result.reason == 'SENSITIVE_VALUE_REJECTED'
    assert sensitive not in repr(result)


@pytest.mark.parametrize('key', ['otherAcct', 'account', 'acct', 'issuerAcctExtra', 'password'])
def test_full_key_scan_not_disabled_by_exact_exception(key):
    value = synthetic_v2()
    value['newIssueBondList'][1][key] = 'b0000000000'
    with pytest.raises(security._Reject, match='SENSITIVE_KEY_REJECTED'):
        security._sensitive(value, VERSION)


def test_newissue_exception_is_version_scoped_even_in_key_scan():
    with pytest.raises(security._Reject, match='SENSITIVE_KEY_REJECTED'):
        security._sensitive(synthetic_v2(), 'S05-REAL-OBSERVED-STRICT-v1')


def test_cash_schema_drift_still_rejected_in_v2():
    value = synthetic_v2()
    value['cashBondList'][0]['newField'] = None
    assert not check(value).accepted
    value = synthetic_v2()
    value['cashBondList'][0]['buyDirtyPrice'] = 1
    assert not check(value).accepted


def test_v2_resource_tamper_and_missing_resource_fail_closed(monkeypatch, tmp_path):
    path = tmp_path / 'bad.json'
    path.write_bytes(b'{}')
    monkeypatch.setattr(security, '_PROFILE_V2_PATH', path)
    assert check().reason == 'PROFILE_REJECTED'
    monkeypatch.setattr(security, '_PROFILE_V2_PATH', tmp_path / 'missing')
    assert check().reason == 'PROFILE_REJECTED'


def response(value):
    from pam.market.official_transport import WireResponse
    body = json.dumps(value, ensure_ascii=True).encode('ascii')
    return WireResponse('CHINABOND_ABC_0002', '1', VERSION, 200, body,
                        'application/json', hashlib.sha256(body).hexdigest(), NOW)


@pytest.mark.parametrize('cash_count', [0, 1])
def test_newissue_never_projected_or_counted_and_no_issuer_output(env, monkeypatch, caplog, cash_count):
    from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter
    from pam.market.official_transport import GenericOfficialSourceTransport
    value = synthetic_v2()
    value['cashBondList'] = value['cashBondList'][:cash_count]
    transport = GenericOfficialSourceTransport(None)
    calls = []
    def request(profile_id, *, quotation_date):
        calls.append((profile_id, quotation_date))
        return response(value)
    monkeypatch.setattr(transport, 'request', request)
    result = ChinaBondABCAdapter(transport, env['store']).fetch(quotation_date='2026-10-21')
    assert calls == [('CHINABOND_ABC_0002', '2026-10-21')]
    assert len(result.rows) == cash_count and result.validator_version == VERSION
    assert result.request_context_date == '2026-10-21'
    for row in result.rows:
        assert row.raw_row_quote_date is None
    output = repr(result) + caplog.text
    assert not any(marker in output for marker in ('issuerAcct', 'A0000000000', 'b0000000000', 'newIssueBondList'))
    assert env['m'].Observation.objects.count() == 0
    assert env['m'].FundUniverseSnapshot.objects.count() == 0
    assert env['m'].RawMarketEvidence.objects.count() == 1


def test_raw_versions_preserve_immutable_history_and_recovery(env, monkeypatch):
    from pam.market import body_intents, registry, source05_evidence
    from pam.market.official_profiles import CHINABOND_ABC_0002 as profile
    from tests.collector.test_body_write_intents import context as storage_context
    from tests.collector.test_raw_evidence_spec import raw_spec
    old_spec = raw_spec()
    assert registry.validate_market_source_spec(old_spec) == old_spec
    current = registry.source05_raw_evidence_spec()
    assert current['version'] == '2' and current['validator_binding'] == VERSION
    assert profile.version == '1' and profile.validator_binding == VERSION
    for version, binding in [('1', VERSION), ('2', 'S05-REAL-OBSERVED-STRICT-v1')]:
        with pytest.raises(ValueError):
            registry.validate_market_source_spec({**old_spec, 'version': version, 'validator_binding': binding})
    # Reconstruct a previously validated v1 PREPARED fixture through the same
    # durable writer, then prove current recovery can still publish/read it.
    old_body = json.dumps(synthetic()).encode()
    assert check(synthetic(), version='S05-REAL-OBSERVED-STRICT-v1').accepted
    ctx = storage_context('2026-10-21')
    values = dict(profile_id=profile.profile_id, profile_version='1',
        validator_binding='S05-REAL-OBSERVED-STRICT-v1', http_method=ctx['method'],
        host=ctx['host'], path=ctx['path'], request_sha256=ctx['request_sha256'],
        request_context={'quotationDate': '2026-10-21'}, response_sha256=hashlib.sha256(old_body).hexdigest(),
        expected_size=len(old_body), mime_type='application/json', captured_at=NOW)
    with monkeypatch.context() as patch:
        patch.setattr(body_intents, 'source05_raw_evidence_spec', lambda: deepcopy(old_spec))
        old_intent = body_intents._prepare_verified(values)
    env['store'].write(old_body)
    recovered = body_intents.reconcile_intent(old_intent.pk, env['store'])
    old_evidence = recovered.published_evidence
    old_evidence.clean()
    newer = source05_evidence.store_source05(response(synthetic_v2()), store=env['store'], **ctx)
    newer.clean()
    old_intent.refresh_from_db()
    old_intent.clean()
    assert old_intent.state == 'PUBLISHED'
    assert old_evidence.source.spec == old_spec and old_evidence.source.version == '1'
    assert newer.source.spec == current and newer.source.version == '2'
    assert old_evidence.source_id != newer.source_id
    assert env['m'].MarketSource.objects.filter(identifier='SOURCE05').count() == 2
    assert body_intents.reconcile_intent(old_intent.pk, env['store']).published_evidence_id == old_evidence.pk
