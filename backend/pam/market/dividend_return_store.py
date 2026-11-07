"""Official same-report quarter/year benchmark deviation and immutable reads."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json

from pam.core.values import require_utc
from .dividend_live_nav import catalog
from .fund_return_contracts import decimal, number_text, period_bounds
from .fund_return_store import source_kind

SCHEMA = 'dividend-report-deviation-v1'
BENCHMARK_BASIS = 'OFFICIAL_FUND_REPORT_PERFORMANCE_TABLE_COLUMN_3'


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def make_payload(row, publication_date):
    shares = catalog()['shares']
    code = row['share_code']
    if (code not in shares or row['index'] != shares[code]['index_code']
            or row['parent_code'] != shares[code]['parent_code']
            or row['share_class'] != shares[code]['share_class'] or row['currency'] != 'CNY'):
        raise ValueError('DIVIDEND_RETURN_SHARE_IDENTITY')
    bounds = period_bounds(row['period'])
    published = date.fromisoformat(publication_date)
    if published < date.fromisoformat(bounds['end']):
        raise ValueError('DIVIDEND_RETURN_REPORT_DATE')
    value, benchmark = row['nav_return_pct'], row['benchmark_return_pct']
    if row['status'] == 'AVAILABLE':
        if value is None or benchmark is None or row['reason'] is not None:
            raise ValueError('DIVIDEND_RETURN_AVAILABLE')
        domestic = decimal(value, lower=Decimal(-100), upper=Decimal(10000))
        comparison = decimal(benchmark, lower=Decimal(-100), upper=Decimal(10000))
        deviation = number_text(domestic - comparison)
    elif row['status'] == 'PENDING':
        if value is not None or benchmark is not None or row['reason'] not in (
                'FULL_PERIOD_RETURN_MISSING', 'AMBIGUOUS_REPORT_TABLE'):
            raise ValueError('DIVIDEND_RETURN_PENDING')
        deviation = None
    else:
        raise ValueError('DIVIDEND_RETURN_STATUS')
    return dict(share_code=code, share_class=shares[code]['share_class'],
                parent_code=shares[code]['parent_code'], index_code=shares[code]['index_code'],
                period=row['period'], status=row['status'], nav_return_pct=value,
                benchmark_return_pct=benchmark, deviation_pp=deviation,
                benchmark_basis=BENCHMARK_BASIS, reason=row['reason'],
                publication_date=publication_date)


def observation_hash(payload, evidence):
    return digest(dict(payload=payload, body_sha256=evidence.body_id,
                       source_url=evidence.request_url))


def validate_observation(row):
    require_utc(row.observed_at)
    row.evidence.clean()
    if source_kind(row.evidence.request_url) != 'DOMESTIC':
        raise ValueError('DIVIDEND_RETURN_SOURCE')
    if row.evidence.body.availability != 'PRESENT' or row.evidence.captured_at > row.observed_at:
        raise ValueError('DIVIDEND_RETURN_BODY')
    payload = row.payload
    if set(payload) != {'share_code','share_class','parent_code','index_code','period','status',
                        'nav_return_pct','benchmark_return_pct','deviation_pp','benchmark_basis',
                        'reason','publication_date'}:
        raise ValueError('DIVIDEND_RETURN_PAYLOAD_SHAPE')
    if payload['benchmark_basis'] != BENCHMARK_BASIS or (row.share_code,row.index_code,row.period) != (
            payload['share_code'],payload['index_code'],payload['period']):
        raise ValueError('DIVIDEND_RETURN_IDENTITY')
    published = date.fromisoformat(payload['publication_date'])
    if published > row.observed_at.date():
        raise ValueError('DIVIDEND_RETURN_FUTURE_REPORT')
    checked = make_payload(dict(share_code=row.share_code, parent_code=payload['parent_code'],
        share_class=payload['share_class'], currency='CNY', index=row.index_code,
        period=row.period, status=payload['status'],
        nav_return_pct=payload['nav_return_pct'], benchmark_return_pct=payload['benchmark_return_pct'],
        reason=payload['reason']), payload['publication_date'])
    if checked != payload or observation_hash(payload,row.evidence) != row.payload_hash:
        raise ValueError('DIVIDEND_RETURN_HASH_OR_CALCULATION')


def publish(row, publication_date, evidence, *, observed_at, write_guard=lambda:None):
    from pam.core.transactions import run_short_write
    from .dividend_return_models import DividendReturnObservation

    payload = make_payload(row, publication_date)
    value = DividendReturnObservation(share_code=payload['share_code'],
        index_code=payload['index_code'], period=payload['period'], payload=payload,
        payload_hash=observation_hash(payload,evidence), evidence=evidence,
        observed_at=observed_at)
    value.clean()
    def save():
        write_guard()
        existing = DividendReturnObservation.objects.filter(payload_hash=value.payload_hash).first()
        if existing is not None:
            return existing
        value.save()
        return value
    return run_short_write(save)


def read(period, *, at):
    from .dividend_return_models import DividendReturnObservation
    from .dividend_research import research_snapshot

    require_utc(at)
    period_bounds(period)
    selected = {}
    for row in DividendReturnObservation.objects.filter(period=period, observed_at__lte=at).select_related(
            'evidence__body').order_by('-payload__publication_date','-observed_at','-id'):
        if row.share_code not in selected:
            row.clean()
            selected[row.share_code] = row
    methods = {m['index_code']:m for m in research_snapshot()['methods']}
    result = []
    for code, identity in sorted(catalog()['shares'].items()):
        record = selected.get(code)
        payload = record.payload if record else None
        result.append(dict(share_code=code, share_name=identity['share_name'],
            parent_code=identity['parent_code'], index_code=identity['index_code'],
            index_name=methods[identity['index_code']]['index_name'],
            period=period, benchmark_basis=BENCHMARK_BASIS,
            status=payload['status'] if payload else 'PENDING',
            nav_return_pct=payload['nav_return_pct'] if payload else None,
            benchmark_return_pct=payload['benchmark_return_pct'] if payload else None,
            deviation_pp=payload['deviation_pp'] if payload else None,
            reason=payload['reason'] if payload else 'OFFICIAL_REPORT_NOT_COLLECTED',
            publication_date=payload['publication_date'] if payload else None,
            source_url=record.evidence.request_url if record else None,
            observation_id=str(record.pk) if record else None))
    return result
