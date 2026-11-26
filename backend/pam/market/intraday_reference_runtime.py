"""Independent prepaid half-hour opportunities. No transaction spans source I/O."""
from datetime import timedelta
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4
from django.conf import settings
from django.db import DatabaseError
from pam.core.errors import PersistenceBusy
from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from . import intraday_reference_scope as scope
from .intraday_reference_contracts import (SINA_INDEX, feed_catalog, request_url, source_spec, session, bucket,
                                             MAX_BYTES, sina_index_page)
from .intraday_reference_store import build_payload, digest
from .daily_reference_runtime import BoundedReferenceTransport, _retry


def run_intraday_references(*, at, guard, transport=None, feed_keys=None, formal=False):
    from pam.jobs.collection_diagnostics import request_item, source_result, stage
    from .intraday_reference_models import IntradayReferenceAttempt as Attempt, IntradayReferenceSnapshot as Snapshot, IntradayReferenceResult as Result
    require_utc(at)
    known={row['key']for row in feed_catalog()}
    if feed_keys is not None and (type(feed_keys)is not tuple or len(feed_keys)!=1 or feed_keys[0]not in known):
        raise ValueError('INTRADAY_SINGLE_FEED_SCOPE')
    slot = bucket(at)
    if formal:
        from .formal_collection_window import PAUSED_REASON, slot_allowed
        from .formal_reference_schedule import eligible_start, require_schedule
        require_schedule(at)
        configured_root = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None)
        root = Path(configured_root) if configured_root else None
        if not slot_allowed(root, slot):
            return dict(status='SKIPPED', requests=0, items=[], reason=PAUSED_REASON)
        if not eligible_start(at):
            return dict(status='SKIPPED', requests=0, items=[], reason='FORMAL_REFERENCE_WINDOW_MISSED')
    elif not scope.enabled():
        return dict(status='SKIPPED',requests=0,items=[])
    from pam.jobs import calendar_collection_policy
    if calendar_collection_policy.active_at(at):
        from pam.jobs.collection_resources import maintenance_clear
        if not maintenance_clear():
            return dict(status='DEFERRED',requests=0,items=[],reason='REFERENCE_MAINTENANCE_NOT_CLEAR')
    run_token = uuid4()
    start_mono = monotonic()
    high = at

    def check():
        nonlocal high
        guard()
        now = utc_now()
        if formal:
            require_schedule(now)
            if not slot_allowed(root, slot):
                raise ValueError(PAUSED_REASON)
            if now >= slot + timedelta(minutes=3):
                raise ValueError('FORMAL_REFERENCE_WINDOW_EXPIRED')
        else:
            scope.require_live_setting()
        require_utc(now)
        if now < high or bucket(now) != slot or monotonic()-start_mono > 160:
            raise ValueError('INTRADAY_RUN_EXPIRED')
        high = now
        return now

    def spec_for(key):
        return source_spec(key, formal=formal)

    def referer_for(key):
        return sina_index_page(key) if formal and key in SINA_INDEX else None

    wire = transport or BoundedReferenceTransport(guard=check, spec_for=spec_for, referer_for=referer_for)
    outcomes=[]
    requests=0
    for feed in feed_catalog():
        key=feed['key']
        if feed_keys is not None and key not in feed_keys:continue
        now=check()
        if session(key,now) is None:
            continue
        spec = spec_for(key)
        host=spec.host
        if feed_keys is not None:
            # Same-host siblings wait outside SQLite; independent hosts never
            # wait for this one. No extra attempt or retry is created here.
            while True:
                recent=Attempt.objects.filter(host=host).order_by('-claimed_at').first()
                if recent is None:break
                done=Result.objects.filter(attempt=recent).first()
                end=done.completed_at if done else recent.claimed_at+timedelta(seconds=35)
                delay=(end+timedelta(seconds=5)-check()).total_seconds()
                if delay<=0:break
                sleep(min(delay,1))
        last=Attempt.objects.filter(host=host).order_by('-claimed_at').first()
        if last:
            result=Result.objects.filter(attempt=last).first()
            end=result.completed_at if result else last.claimed_at+timedelta(seconds=30)
            delay=(end+timedelta(seconds=5)-now).total_seconds()
            if 0 < delay <= 5:
                sleep(delay)

        def claim():
            now=check()
            if session(key,now) is None or Attempt.objects.filter(feed_key=key,slot_at=slot).exists():
                return None
            if Result.objects.filter(attempt__host=host,retry_at__gt=now).exists():
                return None
            recent=Attempt.objects.filter(host=host).order_by('-claimed_at').first()
            if recent:
                done=Result.objects.filter(attempt=recent).first()
                end=done.completed_at if done else recent.claimed_at+timedelta(seconds=30)
                if now < end+timedelta(seconds=5):
                    return None
            return Attempt.objects.create(feed_key=key,slot_at=slot,claimed_at=now,token=run_token,
                host=host,request_url=request_url(key, formal=formal))
        try:
            attempt=run_short_write(claim)
        except (DatabaseError, PersistenceBusy):
            # A bounded reference must not stop unrelated business services.
            outcomes.append(dict(key=key,status='DEFERRED',reason='INTRADAY_DATABASE_BUSY'))
            continue
        if attempt is None:
            continue
        requests+=1
        now=check()
        if session(key,now) is None:
            continue  # Prepaid, never refund a closed/expired opportunity.
        response=None
        try:
            with request_item(key), stage('receive', default_error='NETWORK'):
                if formal:
                    from pam.jobs.collection_context import worker_context
                    with worker_context(key, slot, slot + timedelta(minutes=3), check):
                        response=wire(key,attempt.request_url)
                else:
                    response=wire(key,attempt.request_url)
        except Exception:
            check()  # Revocation must not be converted to a source failure.
        captured=check()
        payload=None
        retry_at=None
        reason='INTRADAY_NETWORK_FAILED'
        if captured-attempt.claimed_at >= timedelta(seconds=34):
            # Leave the prepaid attempt unfinished; no late worker publication.
            outcomes.append(dict(key=key,status='UNKNOWN',reason='INTRADAY_ATTEMPT_INCOMPLETE'))
            continue
        if response is not None and captured-attempt.claimed_at<timedelta(seconds=30):
            if response.get('feedback'):
                reason='INTRADAY_RETRY_AFTER'
                retry_at=_retry(response['feedback'],captured)
            elif (response.get('status')!=200 or type(response.get('body')) is not bytes
                    or not 0 < len(response['body']) <= MAX_BYTES
                    or response.get('mime','').split(';',1)[0].strip().lower() not in spec.mime_types):
                reason='INTRADAY_HTTP_REJECTED'
            else:
                try:
                    payload=build_payload(key,attempt.request_url,response['body'],captured_at=captured)
                except (ValueError,TypeError,KeyError,UnicodeError,OverflowError):
                    reason='INTRADAY_PARSE_FAILED'
        check()

        def finish():
            now=check()
            current=Attempt.objects.get(pk=attempt.pk)
            if (current.token!=run_token or Result.objects.filter(attempt=current).exists()
                    or now-current.claimed_at>=timedelta(seconds=35)):
                raise ValueError('INTRADAY_PUBLICATION_FENCE')
            snapshot=None
            why=reason
            unchanged=False
            if payload is not None:
                latest=Snapshot.objects.filter(feed_key=key).order_by('-captured_at','-id').first()
                def source_order(value):
                    return (value['parsed']['source_date'],value['parsed']['source_at'] or '')
                if latest is not None and source_order(payload)<source_order(latest.payload):
                    why='INTRADAY_SOURCE_REGRESSION'
                elif ((formal or feed_keys is not None) and latest is not None
                      and payload['source_url'] == latest.payload['source_url'] and payload['parsed'] == latest.payload['parsed']):
                    snapshot=latest;unchanged=True
                else:
                    snapshot=Snapshot.objects.create(feed_key=key,payload=payload,payload_hash=digest(payload),captured_at=captured)
            return Result.objects.create(attempt=current,status='SUCCEEDED' if snapshot else 'FAILED',
                reason=('INTRADAY_UNCHANGED'if unchanged else'INTRADAY_PUBLISHED')if snapshot else why,snapshot=snapshot,completed_at=now,retry_at=retry_at)
        try:
            result=run_short_write(finish)
        except (DatabaseError, PersistenceBusy):
            outcomes.append(dict(key=key,status='UNKNOWN',reason='INTRADAY_DATABASE_BUSY'))
            continue
        outcomes.append(dict(key=key,status=result.status,reason=result.reason))
        state = ('UNCHANGED' if result.reason == 'INTRADAY_UNCHANGED' else
                 'PUBLISHED' if result.status == 'SUCCEEDED' else 'FAILED')
        source_result(key, 'update', state, result.reason)
    return dict(status='COMPLETED',requests=requests,items=outcomes)
