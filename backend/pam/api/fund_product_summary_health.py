"""Bounded read-only official summary coverage; parsing success is not fee coverage."""
from datetime import date, timedelta

from django.db.models import Case, F, Value, When, Window
from django.db.models.functions import RowNumber

from pam.core.values import require_utc
from pam.jobs.models import JobDefinition
from pam.market import fund_product_summary_scope as scope
from pam.market.daily_reference_store import SHANGHAI
from pam.market.eid_product_summaries import verified_summaries, VERSION
from pam.market.fund_fee_contracts import fee_codes
from pam.market.fund_product_summary_models import (FundProductSummaryAttempt as Attempt,
    FundProductSummaryEvidence as Evidence,FundProductSummaryResult as Result)
from pam.market.fund_product_summary_store import ORIGINAL_PIN_KEY, OWNER
from pam.market.models import RetentionPin


def _heads(rows, cutoffs, field, code, order):
    # Only the best row in each interval can win at any later cutoff.
    partitions = [F(code)]
    if len(cutoffs) > 1:
        interval = Case(*(When(**{field + '__lte': stop}, then=Value(i))
                          for i, stop in enumerate(cutoffs[:-1])), default=Value(len(cutoffs) - 1))
        partitions.append(interval)
    ranked = rows.filter(**{field + '__lte': cutoffs[-1]}).annotate(
        rank=Window(RowNumber(), partition_by=partitions, order_by=order)).filter(rank=1)
    return ranked.order_by(*order) if len(cutoffs) > 1 else ranked


def _summary_evidence(times):
    cutoffs = sorted(set(times))
    for at in cutoffs:
        require_utc(at)
    scope.require_live_setting()
    attempts = list(_heads(Attempt.objects.select_related('fundproductsummaryresult'),
        cutoffs, 'claimed_at', 'code', ['-claimed_at', '-id']))
    successes = list(_heads(Result.objects.filter(status='SUCCEEDED').select_related('attempt', 'snapshot'),
        cutoffs, 'completed_at', 'attempt__code', ['-snapshot__payload__publication_date', '-completed_at', '-id']))
    seeds={}
    for index,value in enumerate(verified_summaries()):
        key=(value['publication_date'],index)
        if value['code'] not in seeds or key>seeds[value['code']][0]:seeds[value['code']]=(key,value)
    for at in times:
        recent, outcomes, accepted = {}, {}, {}
        for attempt in attempts:
            if attempt.claimed_at <= at and attempt.code not in recent:
                recent[attempt.code] = attempt
                outcome = getattr(attempt, 'fundproductsummaryresult', None)
                if outcome and outcome.completed_at <= at:
                    outcomes[attempt.pk] = outcome
        for success in successes:
            if success.completed_at <= at:
                accepted.setdefault(success.attempt.code, success)
        yield at, recent, outcomes, accepted, seeds


def _items(at, attempts, outcomes, successes, seeds, *, read_progress):
    from pam.jobs.collection_scope import enabled as independent_enabled
    from pam.market import fee_monthly_policy as monthly

    local = at.astimezone(SHANGHAI)
    independent = independent_enabled()
    due = local.date() - timedelta(days=local.hour < (18 if independent else 10))
    # Historical recovery excludes mutable progress and future receipts.
    monthly_items=(monthly.Progress('fund-fees',at,None).read()['items'] if read_progress else {}) if monthly.active(at) else None
    items=[]
    for code in fee_codes():
        attempt=attempts.get(code);outcome=outcomes.get(attempt.pk) if attempt else None;success=successes.get(code)
        packaged=seeds.get(code,(None,None))[1]
        behind_seed=bool(success and packaged and packaged['publication_date']>success.snapshot.payload['publication_date'])
        selected=success if not behind_seed else None
        value=selected.snapshot.payload if selected else packaged
        progress=(monthly_items or {}).get(code,{})
        month_complete=not progress.get('debt',False) and (progress.get('month')==local.strftime('%Y-%m') or
            selected is not None and selected.completed_at.astimezone(SHANGHAI).strftime('%Y-%m')==local.strftime('%Y-%m'))
        freshness=('EID_SUMMARY_MONTHLY_CHECK_PENDING' if not month_complete else None) if monthly_items is not None else (
            'EID_SUMMARY_DAILY_CHECK_OVERDUE' if selected and selected.completed_at.astimezone(SHANGHAI).date()<due else None)
        reason=('EID_SUMMARY_ATTEMPT_INCOMPLETE' if outcome is None else outcome.reason if outcome.status=='FAILED' else None) if attempt else None
        if reason is None:
            reason='EID_PRODUCT_SUMMARY_DB_BEHIND_VERIFIED_SEED' if behind_seed else (
                ('EID_PRODUCT_SUMMARY_SEED_ONLY' if value else 'EID_PRODUCT_SUMMARY_NOT_COLLECTED') if selected is None else (
                freshness))
        rate=value.get('comprehensive_rate') if value else None
        comprehensive_reason=(value.get('comprehensive_rate_reason') if value else None) or ('EID_COMPREHENSIVE_UNKNOWN' if rate is None else None)
        subscription_reason=((value.get('subscription_reason') or None) if value else None) or (
            'EID_SUMMARY_SUBSCRIPTION_UNKNOWN' if not value or not value.get('subscription') else None)
        if reason is None:reason=comprehensive_reason or subscription_reason
        items.append(dict(code=code,status='HEALTHY' if reason is None else 'DEGRADED' if outcome and outcome.status=='FAILED' else 'UNKNOWN',
            reason=reason,origin='EID_STORED' if selected else 'VERIFIED_PACKAGED' if value else 'UNAVAILABLE',
            last_attempt_at=attempt.claimed_at.isoformat() if attempt else None,
            checked_at=selected.completed_at.isoformat() if selected else None,
            captured_at=value.get('captured_at') if value else None,
            publication_date=value.get('publication_date') if value else None,
            verified_on=value.get('verified_on') if value else None,comprehensive_rate=rate,
            comprehensive_status='UNKNOWN' if comprehensive_reason else 'HEALTHY',comprehensive_reason=comprehensive_reason,
            subscription_status='UNKNOWN' if subscription_reason else 'HEALTHY',subscription_reason=subscription_reason,
            issues=list(dict.fromkeys(item for item in (reason,comprehensive_reason,subscription_reason) if item))))
    return items, independent


def recovered_summary(candidates):
    from itertools import batched

    for batch in batched(candidates, 32):
        times = [candidate.finished_at for candidate in batch]
        for candidate, evidence in zip(batch, _summary_evidence(times), strict=True):
            items, _ = _items(*evidence, read_progress=False)
            if all(item['status'] == 'HEALTHY' for item in items):
                return candidate
    return None


def product_summary_health(*, at, read_progress=True):
    evidence = next(_summary_evidence([at]))
    _, attempts, outcomes, successes, _ = evidence
    items, independent = _items(*evidence, read_progress=read_progress)
    local = at.astimezone(SHANGHAI)
    healthy=sum(row['status']=='HEALTHY' for row in items)
    failed=sum(row['status']=='DEGRADED' for row in items)
    day_attempts=[row for row in attempts.values() if row.local_date==local.date()]
    day_results=[outcomes[row.pk] for row in day_attempts if row.pk in outcomes]
    evidence_refs = ['EID_SUMMARY:' + str(pk) for pk in Evidence.objects.filter(
        attempt_id__in=[row.pk for row in day_attempts], captured_at__lte=at).values_list('pk', flat=True)]
    reused = RetentionPin.objects.filter(owner_id=OWNER, reference__in=evidence_refs,
                                         scope__has_key=ORIGINAL_PIN_KEY).values('reference').distinct().count()
    checked=[row['checked_at'] for row in items if row['checked_at']]
    captures=[row['captured_at'] for row in items if row['captured_at']]
    dates=sorted({row['publication_date'] for row in items if row['origin']=='EID_STORED' and row['publication_date']})
    definition=JobDefinition.objects.filter(job_key=scope.JOB_KEY).first()
    latest=max(attempts.values(),key=lambda row:row.claimed_at,default=None)
    reason='EID_SUMMARY_COLLECTION_FAILED' if failed else 'EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE' if healthy<len(items) else None
    return dict(status='HEALTHY' if healthy==len(items) else 'PARTIAL',reason=reason,
        source_id='EID_PRODUCT_SUMMARIES',identifier='EID_PRODUCT_SUMMARIES',version=VERSION,
        collection_source_id='EID_PRODUCT_SUMMARIES',scope='OFFICIAL_PRODUCT_SUMMARIES',expected_count=58,
        enabled=bool(definition and definition.enabled),enabled_reason=None if definition else 'DAILY_JOB_NOT_PREPARED',
        last_attempt_at=latest.claimed_at if latest else None,checked_at=max(checked,default=None),
        captured_at=max(captures,default=None),last_outcome='PUBLISHED' if healthy==len(items) else 'PARTIAL',
        evidence_kind='FundProductSummaryResult',evidence_scope='EXACT_CNY_SHARE',validation_record=None,error_category=reason,
        schema_validation_status='ACCEPTED' if successes else 'UNKNOWN',last_success_data_date=date.fromisoformat(dates[-1]) if dates else None,
        business_dates=dates,item_count=58,publication_count=len(successes),item_status_counts={
            'PUBLISHED':healthy,'FAILED':failed,'UNKNOWN':len(items)-healthy-failed},items=items,
        # A share attempt can contain many wire requests. Failed HTTP calls do
        # not have receipts, so they cannot establish an exact request count.
        counts=None,attempt_count=len(day_attempts),
        wire_receipt_count=len(evidence_refs)-reused,
        successful_attempt_count=sum(row.status=='SUCCEEDED' for row in day_results),
        failed_attempt_count=sum(row.status=='FAILED' for row in day_results),
        timezone='Asia/Shanghai',active_start='18:00:00'if independent else'10:00:00',active_end='22:00:00'if independent else'12:00:00',
        min_interval_seconds=3600 if independent else 86400,max_opportunities_per_day=5 if independent else 1)
