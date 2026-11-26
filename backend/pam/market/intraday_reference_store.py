"""Pure wire provenance and read-only current public prices."""
import base64
from datetime import datetime, timedelta
from hashlib import sha256
from pam.core.values import require_utc
from .contracts import canonical
from .intraday_reference_contracts import (VERSION, SHANGHAI, feed_catalog, request_url, source_spec, bucket,
                                             session, is_sina_index, sina_index_page)
from .intraday_reference_parsers import parse_quote

REASONS = frozenset(('INTRADAY_PUBLISHED','INTRADAY_UNCHANGED','INTRADAY_HTTP_REJECTED','INTRADAY_PARSE_FAILED',
    'INTRADAY_NETWORK_FAILED','INTRADAY_RETRY_AFTER','INTRADAY_SOURCE_REGRESSION'))


def digest(payload):
    return sha256(canonical(payload).encode()).hexdigest()


def build_payload(key, url, body, *, captured_at):
    sina_index = is_sina_index(key, url)
    if not sina_index and url != request_url(key):
        raise ValueError('INTRADAY_WIRE_BINDING')
    parsed = parse_quote(key, body, captured_at=captured_at, sina_index=sina_index)
    return dict(version=VERSION, source_url=url, captured_at=captured_at.isoformat(), body_base64=base64.b64encode(body).decode('ascii'),
        body_sha256=sha256(body).hexdigest(), parsed=parsed)


def validate_attempt(row):
    require_utc(row.claimed_at)
    require_utc(row.slot_at)
    formal = is_sina_index(row.feed_key, row.request_url)
    if (row.slot_at != bucket(row.claimed_at) or session(row.feed_key,row.claimed_at) is None
            or row.host != source_spec(row.feed_key, formal=formal).host
            or row.request_url != request_url(row.feed_key, formal=formal)):
        raise ValueError('INTRADAY_ATTEMPT_BINDING')


def validate_snapshot(row):
    require_utc(row.captured_at)
    payload = row.payload
    body = base64.b64decode(payload['body_base64'], validate=True)
    expected = build_payload(row.feed_key, payload['source_url'], body, captured_at=row.captured_at)
    if payload != expected or row.payload_hash != digest(payload):
        raise ValueError('INTRADAY_SNAPSHOT_BINDING')


def validate_result(row):
    require_utc(row.completed_at)
    row.attempt.clean()
    if (row.status not in ('SUCCEEDED','FAILED') or row.reason not in REASONS
            or not row.attempt.claimed_at <= row.completed_at <= row.attempt.claimed_at+timedelta(seconds=35)
            or row.retry_at is not None and row.retry_at < row.completed_at):
        raise ValueError('INTRADAY_RESULT_BINDING')
    if row.status == 'SUCCEEDED':
        if (row.reason not in ('INTRADAY_PUBLISHED','INTRADAY_UNCHANGED') or row.snapshot is None
                or row.snapshot.feed_key != row.attempt.feed_key
                or row.snapshot.payload.get('source_url') != row.attempt.request_url
                or row.snapshot.captured_at > row.attempt.claimed_at+timedelta(seconds=30)
                or row.snapshot.captured_at > row.completed_at
                or row.reason=='INTRADAY_PUBLISHED' and row.snapshot.captured_at < row.attempt.claimed_at):
            raise ValueError('INTRADAY_RESULT_SNAPSHOT')
    elif row.snapshot_id is not None or row.reason == 'INTRADAY_PUBLISHED':
        raise ValueError('INTRADAY_FAILED_RESULT')


def read_intraday_references(*, at):
    from .intraday_reference_models import IntradayReferenceAttempt as Attempt, IntradayReferenceSnapshot as Snapshot, IntradayReferenceResult as Result
    from .daily_reference_store import read_daily_references
    require_utc(at)
    old = {r['key']: r for r in read_daily_references(at=at)['items']}
    items = []
    for spec in feed_catalog():
        key = spec['key']
        row = {k:spec[k] for k in ('key','name','group','unit','source','source_url')}
        row.update(status='MISSING', issue='INTRADAY_NOT_COLLECTED', price=None, change=None, change_percent=None,
            source_at=None, source_date=None, captured_at=None, precision='DAY', delayed=key=='SGE_AU9999',
            quote_kind='INTRADAY', market_state='OPEN' if session(key,at) is not None else 'CLOSED', request_count=0)
        latest = Snapshot.objects.filter(feed_key=key,captured_at__lte=at).order_by('-captured_at','-id').first()
        if latest:
            if is_sina_index(key, latest.payload['source_url']):
                row.update(source=f"新浪财经 / {spec['name']}", source_url=sina_index_page(key))
            row.update({k:latest.payload['parsed'][k] for k in ('price','change','change_percent','source_at','source_date','precision','delayed')})
            row.update(captured_at=latest.captured_at.isoformat(),status='AVAILABLE',issue=None)
            source_at = datetime.fromisoformat(row['source_at']) if row['source_at'] else None
            if row['market_state']=='OPEN' and (at-latest.captured_at>timedelta(minutes=40)
                    or source_at is not None and at-source_at>timedelta(minutes=40)
                    or source_at is None and row['source_date'] < at.astimezone(SHANGHAI).date().isoformat()):
                row.update(status='STALE',issue='INTRADAY_SOURCE_LAG')
        elif old[key]['close'] is not None:
            prior = old[key]
            row.update(price=prior['close'],change=prior['change'],change_percent=prior['change_percent'],
                source_date=prior['business_date'],captured_at=prior['captured_at'],quote_kind='DAILY_CLOSE',
                status='STALE',issue='INTRADAY_NOT_COLLECTED')
        attempt = Attempt.objects.filter(feed_key=key,claimed_at__lte=at).order_by('-claimed_at').first()
        if attempt:
            result = Result.objects.filter(attempt=attempt).first()
            if result is None:
                row['issue']='INTRADAY_ATTEMPT_INCOMPLETE'
            elif result.status == 'FAILED':
                row['issue']=result.reason
            row['request_count']=Attempt.objects.filter(feed_key=key,claimed_at__date=at.date()).count()
        items.append(row)
    return dict(evaluated_at=at.isoformat(),items=items)
