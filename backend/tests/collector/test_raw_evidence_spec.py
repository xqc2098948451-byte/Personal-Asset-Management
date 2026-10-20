"""Raw-only profile provenance never supplies business timezone/calendar facts."""
from dataclasses import asdict, fields
from datetime import date
import copy
import hashlib

import pytest
from django.core.exceptions import ValidationError

from tests.collector.test_retention_foundation import env, market_template, NOW


def raw_spec():
    return dict(spec_kind='RAW_EVIDENCE_V1', identifier='SOURCE05', version='1',
        profile_id='CHINABOND_ABC_0002', profile_version='1', validator_binding='S05-REAL-OBSERVED-STRICT-v1',
        scheme='https', host='www.chinabond.com.cn', port=443, method='POST',
        path='/dbiw/getCashAndNewIssueBondQuotation', max_bytes=2097152,
        mime_types=['application/json'], terms_review='UDR-005_BOUNDED_NONCOMMERCIAL_RESIDUAL_UNCERTAINTY')


def source(env, spec=None):
    return env['m'].MarketSource.objects.create(identifier='SOURCE05', version='1', spec=spec or raw_spec())


def evidence(env, src, **kwargs):
    body = b'{}'
    identity = hashlib.sha256(body).hexdigest()
    stored = env['m'].RawBody.objects.create(content_hash=identity, size=len(body))
    values = dict(source=src, body=stored, content_hash=identity, fetched_at=NOW, as_of_date=None,
                  mime_type='application/json', size=len(body), request_path=raw_spec()['path'],
                  parser_version='S05-REAL-OBSERVED-STRICT-v1')
    values.update(kwargs)
    return env['m'].RawMarketEvidence.objects.create(**values)


def test_legacy_contract_and_source_evidence_remain_unchanged(env):
    from pam.market.registry import SourceSpec, validate_market_source_spec
    assert [field.name for field in fields(SourceSpec)] == ['identifier', 'version', 'host', 'paths',
        'mime_types', 'max_bytes', 'terms_review', 'min_interval_seconds', 'calendar_id', 'timezone']
    old = copy.deepcopy(env['source'].spec)
    validated = validate_market_source_spec(old)
    assert isinstance(validated, SourceSpec)
    env['source'].clean()
    row = env['e'].archive(env['source'], env['store'], b'legacy', fetched_at=NOW,
        mime_type='text/xml', request_path='/fixture', parser_version='legacy-v1', as_of_date=date(2026, 10, 12))
    row.clean()
    assert row.as_of_date == date(2026, 10, 12)
    assert env['source'].spec == old and env['source'].validation_status == 'NOT_VALIDATED'
    with pytest.raises((TypeError, ValueError)):
        validate_market_source_spec({**old, 'timezone': None})


def test_exact_raw_source_and_evidence_need_no_timezone(env):
    src = source(env)
    row = evidence(env, src, mime_type='application/json; charset=UTF-8')
    assert src.validation_status == 'NOT_VALIDATED' and row.as_of_date is None
    assert not {'timezone', 'source_timezone', 'calendar_id'} & set(src.spec)
    assert env['m'].SourceAdmission.objects.filter(source=src).count() == 0
    assert env['m'].Observation.objects.count() == 0


@pytest.mark.parametrize('key,value', [
    ('profile_id','ARBITRARY'), ('profile_version','2'), ('version','2'),
    ('validator_binding','OTHER'), ('method','GET'), ('host','other.example.com'),
    ('path','/other'), ('scheme','http'), ('port',444), ('max_bytes',2097153),
    ('identifier','OTHER'), ('mime_types',['text/plain']), ('terms_review','LICENSE_GRANTED'),
    ('spec_kind','RAW_EVIDENCE_V2'), ('timezone','UTC'), ('source_timezone','Asia/Shanghai'),
    ('calendar_id','fabricated'), ('port',True),
])
def test_raw_source_profile_mismatch_or_added_business_claim_rejected(env, key, value):
    spec = raw_spec()
    spec[key] = value
    with pytest.raises(ValidationError):
        source(env, spec)
    assert env['m'].MarketSource.objects.filter(identifier='SOURCE05').count() == 0


@pytest.mark.parametrize('changes', [dict(as_of_date=date(2026,10,12)), dict(request_path='/wrong'),
    dict(mime_type='text/html'), dict(parser_version='different'), dict(content_hash='f'*64), dict(size=1)])
def test_raw_evidence_provenance_and_business_date_rejected(env, changes):
    with pytest.raises(ValidationError):
        evidence(env, source(env), **changes)
    assert env['m'].RawMarketEvidence.objects.count() == 0


def test_raw_source_cannot_back_observation(env):
    src = source(env)
    row = evidence(env, src)
    candidate = env['m'].Observation(source=src, evidence=row)
    with pytest.raises(ValidationError, match='Raw evidence'):
        candidate.clean()
