"""Source-bound validation; GET reads normalized stored facts, without HTML."""
from hashlib import sha256
from datetime import time
from .contracts import canonical
from .daily_reference_store import SHANGHAI
from .fund_fee_contracts import HOST, VERSION, fee_url
from .fund_fee_parsers import parse_fee_schedule
from pam.core.values import require_utc

REASONS = frozenset(('FEE_PUBLISHED','FEE_HTTP_REJECTED','FEE_PARSE_FAILED','FEE_NETWORK_FAILED','FEE_RETRY_AFTER'))


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def validate_attempt(row):
    require_utc(row.claimed_at)
    local=row.claimed_at.astimezone(SHANGHAI)
    if (row.request_url != fee_url(row.code) or row.host != HOST or row.local_date != local.date()
            or type(row.sequence) is not int or row.sequence not in (1,2)
            or type(row.initial) is not bool or not row.initial and not time(8) <= local.time() < time(19)):
        raise ValueError('FEE_ATTEMPT_BINDING')


def build_payload(code, body, *, captured_at):
    return dict(version=VERSION,raw_body=body.decode('utf-8'),
        parsed=parse_fee_schedule(code,body,captured_at=captured_at))


def validate_snapshot(row):
    require_utc(row.captured_at)
    expected=build_payload(row.code,row.payload['raw_body'].encode(),captured_at=row.captured_at)
    if row.payload != expected or row.payload_hash != digest(expected):
        raise ValueError('FEE_SNAPSHOT_BINDING')


def validate_result(row):
    row.attempt.clean(); require_utc(row.completed_at)
    if (row.status not in ('SUCCEEDED','FAILED') or row.reason not in REASONS
            or row.completed_at < row.attempt.claimed_at
            or row.retry_at is not None and row.retry_at < row.completed_at):
        raise ValueError('FEE_RESULT_BINDING')
    if row.status == 'SUCCEEDED':
        if (row.reason != 'FEE_PUBLISHED' or row.snapshot is None
                or row.snapshot.code != row.attempt.code
                or row.snapshot.captured_at < row.attempt.claimed_at
                or row.snapshot.captured_at > row.completed_at):
            raise ValueError('FEE_RESULT_SNAPSHOT_BINDING')
    elif row.snapshot_id is not None:
        raise ValueError('FEE_FAILED_SNAPSHOT_UNEXPECTED')


def read_fund_fees(code, *, at):
    from .fund_fee_models import FundFeeAttempt as Attempt, FundFeeSnapshot as Snapshot, FundFeeResult as Result
    fee_url(code); require_utc(at)
    latest=Snapshot.objects.filter(code=code,captured_at__lte=at).order_by('-captured_at').first()
    attempt=Attempt.objects.filter(code=code,claimed_at__lte=at).order_by('-claimed_at').first()
    issue=None
    if attempt:
        result=Result.objects.filter(attempt=attempt).first()
        if not result: issue='FEE_ATTEMPT_INCOMPLETE'
        elif result.status == 'FAILED': issue=result.reason
    return dict(code=code,schedule=latest.payload['parsed'] if latest else None,
        issue=issue or (None if latest else 'FEE_NOT_COLLECTED'),
        last_attempt_at=attempt.claimed_at.isoformat() if attempt else None,
        evaluated_at=at.isoformat())
