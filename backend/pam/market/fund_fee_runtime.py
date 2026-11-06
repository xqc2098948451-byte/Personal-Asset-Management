"""Serial bounded public fee GETs; all opportunities are durable before I/O."""
from datetime import datetime, timedelta, time, timezone
from time import monotonic, sleep
from pam.core.values import require_utc, utc_now
from pam.core.transactions import run_short_write
from . import fund_fee_scope as scope
from .fund_fee_contracts import fee_codes, fee_url, fee_spec, HOST, MAX_BYTES
from .fund_fee_store import SHANGHAI, build_payload, digest
from .daily_reference_runtime import BoundedReferenceTransport, _retry


def run_fund_fees(*, at, guard, write_guard, transport=None, initial=False):
    from .fund_fee_models import FundFeeAttempt as Attempt, FundFeeSnapshot as Snapshot, FundFeeResult as Result
    require_utc(at)
    from . import fund_product_summary_scope
    if fund_product_summary_scope.enabled():
        fund_product_summary_scope.require_live_setting()
        return dict(status='SKIPPED',reason='SUPERSEDED_BY_OFFICIAL_EID',requests=0,items=[])
    if not scope.enabled():
        return dict(status='SKIPPED',reason='FEE_SCOPE_DISABLED',requests=0,items=[])
    high, high_mono=at,monotonic()
    def check():
        nonlocal high, high_mono
        guard(); scope.require_live_setting()
        now,mono=utc_now(),monotonic(); require_utc(now)
        if now < high or mono < high_mono or now.astimezone(SHANGHAI).date() != at.astimezone(SHANGHAI).date():
            raise ValueError('FEE_CLOCK_OR_SCOPE_REVOKED')
        high,high_mono=now,mono
    def writing():
        write_guard(); check()
    def window():
        return initial or time(8) <= utc_now().astimezone(SHANGHAI).time() < time(19)
    check()
    if not window(): return dict(status='SKIPPED',requests=0,items=[])
    wire=transport if transport is not None else BoundedReferenceTransport(guard=check,spec_for=fee_spec)
    items=[]
    for code in fee_codes():
        if len(items) >= (58 if initial else 12): break
        check()
        recent=Attempt.objects.filter(host=HOST).order_by('-claimed_at').first()
        if recent:
            done=Result.objects.filter(attempt=recent).first()
            end=done.completed_at if done else recent.claimed_at+timedelta(seconds=30)
            delay=(end+timedelta(seconds=5)-utc_now()).total_seconds()
            if 0 < delay <= 5: sleep(delay); check()
        def claim():
            writing(); now=utc_now(); day=now.astimezone(SHANGHAI).date()
            if not window(): return None
            if initial and Attempt.objects.filter(code=code,initial=True).exists(): return None
            midnight=datetime.combine(day,time(),tzinfo=SHANGHAI).astimezone(timezone.utc)
            if Snapshot.objects.filter(code=code,captured_at__gte=midnight).exists(): return None
            previous=list(Attempt.objects.filter(code=code,local_date=day).order_by('sequence'))
            if len(previous) >= 2 or previous and now < previous[-1].claimed_at+timedelta(hours=1): return None
            # An unfinalized request is an unknown attempt, never free retry.
            if Attempt.objects.filter(code=code,fundfeeresult__isnull=True).exists(): return None
            if Result.objects.filter(attempt__host=HOST,retry_at__gt=now).exists(): return None
            last=Attempt.objects.filter(host=HOST).order_by('-claimed_at').first()
            if last:
                finished=Result.objects.filter(attempt=last).first()
                end=finished.completed_at if finished else last.claimed_at+timedelta(seconds=30)
                if now < end+timedelta(seconds=5): return None
            return Attempt.objects.create(code=code,local_date=day,sequence=len(previous)+1,host=HOST,
                request_url=fee_url(code),claimed_at=now,initial=initial)
        attempt=run_short_write(claim)
        if attempt is None: continue
        check(); started=monotonic()
        try: response=wire(code,attempt.request_url)
        except Exception:
            check(); response=None
        check(); captured=utc_now(); payload=None; retry_at=None; reason='FEE_NETWORK_FAILED'
        if response is not None:
            if monotonic()-started > 30 or captured-attempt.claimed_at > timedelta(seconds=30): pass
            elif response.get('feedback'):
                reason,retry_at='FEE_RETRY_AFTER',_retry(response['feedback'],captured)
            elif (response.get('status') != 200 or type(response.get('body')) is not bytes
                    or not 0 < len(response['body']) <= MAX_BYTES
                    or response.get('mime','').split(';',1)[0].strip().lower() != 'text/html'):
                reason='FEE_HTTP_REJECTED'
            else:
                try: payload=build_payload(code,response['body'],captured_at=captured)
                except (ValueError,TypeError,KeyError,UnicodeError): reason='FEE_PARSE_FAILED'
        def finish():
            writing(); snapshot=None
            if payload is not None:
                snapshot=Snapshot.objects.create(code=code,payload=payload,payload_hash=digest(payload),captured_at=captured)
            return Result.objects.create(attempt=attempt,status='SUCCEEDED' if snapshot else 'FAILED',
                reason='FEE_PUBLISHED' if snapshot else reason,snapshot=snapshot,completed_at=utc_now(),retry_at=retry_at)
        result=run_short_write(finish)
        items.append(dict(code=code,status=result.status,reason=result.reason))
    return dict(status='COMPLETED',requests=len(items),items=items)
