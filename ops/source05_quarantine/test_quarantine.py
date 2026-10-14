"""Synthetic offline evidence only; no real quote bodies or network."""
import hashlib
import json
from pathlib import Path
import uuid

import pytest
import quarantine as q


@pytest.fixture
def private_dir():
    folder = q.ROOT / ('synthetic-test-' + uuid.uuid4().hex)
    q.initialize_private(folder)
    yield folder
    for child in folder.iterdir():
        if child.is_file():
            child.unlink()
    folder.rmdir()


def test_unknown_schema_and_k02_are_provisionally_retained_exactly(private_dir):
    body = b'{"cashBondList":[{"acctCycle":"12","unknownPublicField":null}],"newIssueBondList":[]}'
    result = q.persist_provisional(body, 'application/json', private_dir)
    assert (private_dir / 'response.raw.json').read_bytes() == body
    assert result['sha256'] == hashlib.sha256(body).hexdigest()
    assert result['size'] == len(body)
    assert result['BodyStore_admission'] is False
    q.verify_private(private_dir / 'response.raw.json')


@pytest.mark.parametrize('body,mime', [
    (b'{}', 'text/html'), (b'{"x":1,"x":2}', 'application/json'),
    (b'{"x":NaN}', 'application/json'), (b'[]', 'application/json'),
    (b'{', 'application/json'), (b'{}' + b' ' * (2 * 1024 * 1024), 'application/json')],
    ids=['wrong-mime','duplicate-key','nonfinite','wrong-root','truncated','oversized'])
def test_invalid_or_oversized_content_never_creates_raw(private_dir, body, mime):
    with pytest.raises(q.Reject):
        q.persist_provisional(body, mime, private_dir)
    assert not (private_dir / 'response.raw.json').exists()


def test_structural_inventory_counts_null_optional_and_nested_without_values():
    value = {'cashBondList': [{'bondCode': '123456', 'nested': {'x': None}},
                              {'bondCode': None, 'items': [1, 2]}], 'newIssueBondList': []}
    report = q.inventory(value)
    assert report['objects']['$.cashBondList[]']['observations'] == 2
    fields = report['objects']['$.cashBondList[]']['fields']
    assert fields['bondCode']['types'] == ['NULL', 'STRING']
    assert fields['bondCode']['required_observed'] is True
    assert fields['nested']['required_observed'] is False
    assert report['arrays']['$.cashBondList']['sizes'] == [2]
    assert report['arrays']['$.cashBondList[].items']['sizes'] == [2]
    assert '123456' not in json.dumps(report)
    assert report['scan_complete'] is True


def test_full_scan_finds_sensitive_pattern_after_k02_key():
    report = q.inventory({'cashBondList': [{'acctCycle': '12', 'later': 'Bearer synthetic-not-a-secret'}]})
    assert any(hit['rule'] == 'K02' for hit in report['key_heuristic_hits'])
    assert any(hit['rule'] == 'V01' and hit['path'].endswith('.later') for hit in report['value_pattern_hits'])
    assert 'synthetic-not-a-secret' not in json.dumps(report)
    assert report['scan_complete'] is True


def test_unreviewed_new_fields_and_type_changes_fail_closed():
    template = {'cashBondList': [{'bondCode': '123456', 'optional': None}], 'newIssueBondList': []}
    schema = q.schema_from_inventory(q.inventory(template))
    assert q.validate_shape(template, schema) is True
    assert q.validate_shape({'cashBondList': [{'bondCode': '123456', 'new': 1}], 'newIssueBondList': []}, schema) is False
    assert q.validate_shape({'cashBondList': [{'bondCode': 123456, 'optional': None}], 'newIssueBondList': []}, schema) is False
    assert schema['production_admission'] is False


def test_capture_cannot_overwrite_or_leave_raw_outside_private_root(private_dir, tmp_path):
    q.persist_provisional(b'{}', 'application/json', private_dir)
    with pytest.raises(q.Reject):
        q.persist_provisional(b'{"x":1}', 'application/json', private_dir)
    with pytest.raises(q.Reject):
        q.initialize_private(tmp_path)
    assert (private_dir / 'response.raw.json').read_bytes() == b'{}'


def test_destruction_checks_hash_and_deletes_only_exact_file(private_dir):
    body = b'{"syntheticPassword":"not-a-real-secret"}'
    result = q.persist_provisional(body, 'application/json', private_dir)
    other = private_dir / 'metadata.json'
    other.write_text('{}', encoding='utf-8')
    with pytest.raises(q.Reject):
        q.destroy_raw(private_dir, '0' * 64)
    assert (private_dir / 'response.raw.json').exists()
    assert q.destroy_raw(private_dir, result['sha256']) == 'OPERATIONALLY_DESTROYED'
    assert not (private_dir / 'response.raw.json').exists()
    assert other.read_text() == '{}'


def test_linked_raw_is_not_captured_or_destroyed(private_dir):
    body = b'{}'
    result = q.persist_provisional(body, 'application/json', private_dir)
    import os
    os.link(private_dir / 'response.raw.json', private_dir / 'second-link.json')
    with pytest.raises(q.Reject):
        q.destroy_raw(private_dir, result['sha256'])
    assert (private_dir / 'response.raw.json').exists()


def test_private_reinitialization_preserves_verified_owner_acl(private_dir):
    q.initialize_private(private_dir)
    q.verify_private(private_dir)


@pytest.mark.parametrize('key', [
    'a1234567-1234-1234-1234-123456789abc',
    'Zq8N5wR2Lp7Bc4Mx9Hv6St3Yk1Fd0GaU',
    'row_a1234567-1234-1234-1234-123456789abc',
    'row_'+'a1b2c3d4'*4, 'row_'+'a'*32, 'account_1234567890123456'],
    ids=['uuid-key','entropy-key','prefix-uuid','prefix-hex','low-entropy-hex','numeric-id'])
def test_dynamic_identifier_keys_never_leave_private_analysis(key):
    report = q.inventory({'cashBondList': [{key: None}], 'newIssueBondList': []})
    assert key not in json.dumps(report)
    assert report['unsafe_key_names_redacted'] >= 1
    assert report['scan_complete'] is False
    with pytest.raises(q.Reject):
        q.schema_from_inventory(report)
