"""Only synthetic structure/security fixtures; never reads quarantine or sends network."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import socket
import sys

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'ops/source05_quarantine'))
import quarantine as q

SCHEMA = json.loads((REPO / 'docs/work-units/SOURCE05-real-strict-schema-20261014-v1.json').read_text(encoding='utf-8-sig'))

@pytest.fixture(autouse=True)
def forbid_external_io(monkeypatch):
    def forbidden(*args, **kwargs): raise AssertionError('Offline fixture attempted external IO')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(q.subprocess, 'run', forbidden)


def synthetic_shape():
    # These strings are repeated X placeholders, not captured quote values or
    # financial business vectors. All55 names/types come only from safe schema.
    row = {}
    for key, info in SCHEMA['objects']['$.cashBondList[]']['fields'].items():
        if info['types'] == ['NULL']: row[key] = None
        elif info['types'] == ['INTEGER']: row[key] = 0  # Synthetic value only.
        elif info['types'] == ['STRING']:
            bounds = SCHEMA['scalars']['$.cashBondList[].'+key]['string_length_bounds_observed']
            row[key] = 'X' * bounds[0]
        else: raise AssertionError('Unreviewed synthetic type')
    return {'cashBondList': [row], 'newIssueBondList': []}


def test_complete_real_shape_synthetic_positive_is_structurally_accepted_only():
    value = synthetic_shape()
    assert len(value['cashBondList'][0]) == 55
    assert q.validate_shape(value, SCHEMA)
    report = q.inventory(value)
    assert report['scan_complete'] and not report['value_pattern_hits']
    assert report['key_heuristic_hits'] == [{'path':'$.cashBondList[].issuerAcct','rule':'K02','occurrences':1}]
    assert SCHEMA['production_admission'] is False
    assert SCHEMA['BodyStore_admission'] is False
    assert SCHEMA['K02_correction_applied'] is False
    # The structural positive DOES NOT pass overall security admission.


@pytest.mark.parametrize('case', [
    'unknown-root','unknown-row','missing-root','missing-row','future-new-issue',
    'price-int','price-null','placeholder-non-null','row-array','root-array',
    'nested-value','string-too-long','oversized-array','cash-null','property-case',
    'scalar-row','decimal-in-string'], ids=lambda case:case)
def test_unknown_expansion_required_null_types_and_nesting_fail_closed(case):
    value = deepcopy(synthetic_shape()); row=value['cashBondList'][0]
    if case == 'unknown-root': value['future'] = None
    elif case == 'unknown-row': row['future'] = None
    elif case == 'missing-root': del value['newIssueBondList']
    elif case == 'missing-row': del row['bondCode']
    elif case == 'future-new-issue': value['newIssueBondList']=[deepcopy(row)]
    elif case == 'price-int': row['buyDirtyPrice']=123
    elif case == 'price-null': row['buyDirtyPrice']=None
    elif case == 'placeholder-non-null': row['quotationDate']='synthetic'
    elif case == 'row-array': value['cashBondList']=[[]]
    elif case == 'root-array': value=[]
    elif case == 'nested-value': row['bondCode']={'synthetic':'X'}
    elif case == 'string-too-long': row['issuerAcct']='X'*12
    elif case == 'oversized-array': value['cashBondList']=[row]*10001
    elif case == 'cash-null': value['cashBondList']=None
    elif case == 'property-case': row['BondCode']=row.pop('bondCode')
    elif case == 'scalar-row': value['cashBondList']=[1]
    elif case == 'decimal-in-string': row['buyDirtyPrice']=Decimal('1.25')
    assert q.validate_shape(value,SCHEMA) is False


@pytest.mark.parametrize('rule,synthetic', [
    ('V01','Bearer unit-test-nonsecret'), ('V02','Basic dGVzdDpub25zZWNyZXQ='),
    ('V03','synthetic@example.invalid'), ('V04','password=synthetic'),
    ('V05','8888888888888888'), ('V06','eyJtest.eyJtest.signature')], ids=['bearer','basic','email','assignment','numeric-account','jwt-shape'])
def test_sensitive_positive_is_found_after_k02_inside_known_real_shape(rule,synthetic):
    value=synthetic_shape()
    value['cashBondList'][0]['bondFeatureEn']=synthetic
    assert q.validate_shape(value,SCHEMA) # Type/length alone cannot prove safety.
    report=q.inventory(value)
    assert any(x['rule']=='K02' for x in report['key_heuristic_hits'])
    assert any(x['rule']==rule for x in report['value_pattern_hits'])
    assert not (q.validate_shape(value,SCHEMA) and not report['key_heuristic_hits'] and not report['value_pattern_hits'])
    assert synthetic not in json.dumps(report)


@pytest.mark.parametrize('name', q.KEY_WORDS, ids=q.KEY_WORDS)
def test_added_sensitive_keys_are_unknown_and_rejected_without_whitelist(name):
    value=synthetic_shape();value['cashBondList'][0][name]='synthetic-not-a-secret'
    assert q.validate_shape(value,SCHEMA) is False
    assert q.inventory(value)['key_heuristic_hits']


@pytest.mark.parametrize('body', [b'{"x":1,"x":2}',b'{"x":NaN}',b'[]',b'{',b'{}'+b' '*(2*1024*1024)], ids=['duplicate','nonfinite','root-array','truncated','oversized'])
def test_strict_json_parser_refuses_unsafe_framing(body):
    with pytest.raises(q.Reject): q.parse_strict(body)
