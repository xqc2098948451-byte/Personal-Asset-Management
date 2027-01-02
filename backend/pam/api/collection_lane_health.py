"""Read-only per-lane observations; checks never manufacture business dates."""
from datetime import datetime

from django.utils import timezone
from pam.jobs.collection_schedule import FX_LANE, JOB_LANES

LABELS={'fund-nav':'基金净值','fund-metadata':'基金基础资料','fund-announcements':'申购状态、限额及公告',
    'fund-fees':'基金交易费率','abc-bond':'农行报价与资料补齐','yield-curve':'收盘收益率曲线',
    'valuation':'持仓估值'}
LABELS['fund-portfolio']='持仓基金底层持仓披露'
LABELS['fund-returns']='基金季度与年度收益对比'
LABELS.update({'dividend-nav':'红利基金净值与资料', 'dividend-returns':'红利季度与年度收益对比',
               'dividend-fees':'红利基金交易费率', 'calendar':'官方交易日历'})
LABELS.update({'gold-nav':'黄金基金净值与资料','gold-fees':'黄金基金费率','gold-returns':'黄金报告与Au99.99比较'})


LABELS.update({'dividend-metadata':'红利基金资料','gold-metadata':'黄金基金资料'})
LABELS.update({'fund-announcements-sp500': '标普500基金公告', 'fund-announcements-nasdaq100': '纳斯达克100基金公告',
               'dividend-announcements': '红利基金公告', 'gold-announcements': '黄金基金公告'})
LABELS[FX_LANE] = 'CFETS 美元兑人民币中间价'


def closed_fx_run(run):
    from pam.jobs.collection_schedule import SHANGHAI
    from pam.market.trading_calendars import evaluate_calendar

    if run.status != 'SUCCEEDED' and not (
            run.status == 'FAILED' and run.error_category == 'FX_NOT_PUBLISHED_TODAY'):
        return False
    day = run.scheduled_slot.astimezone(SHANGHAI).date()
    return evaluate_calendar('cn_interbank_bond', day).status == 'CLOSED'


def _fx_result(row, run, at):
    from pam.market.fx_rates import SHANGHAI, captured_fx_rate
    from pam.market.models import Observation

    day = at.astimezone(SHANGHAI).date()
    fx = captured_fx_rate(day, captured_by=at)
    row['business_date'] = fx['as_of_date'] if fx else None
    if run.finished_at and run.finished_at <= at:
        row['checked_at'] = run.finished_at
    if closed_fx_run(run):
        row.update(status='UNCHANGED', reason=None)
    elif run.status == 'SUCCEEDED' and row['checked_at']:
        observed = captured_fx_rate(run.scheduled_slot.astimezone(SHANGHAI).date(), captured_by=run.finished_at)
        if not observed or observed['stale']:
            row.update(status='PENDING', reason='FX_RESULT_UNVERIFIED')
        else:
            changed = Observation.objects.filter(pk=observed['observation_id'], created_at__gte=run.started_at).exists()
            row.update(status='CHANGED' if changed else 'UNCHANGED', reason=None)


_RECEIPT_PREFIXES = {
    'gold-metadata': ('gold-metadata/',), 'dividend-metadata': ('dividend-metadata/',),
    'gold-nav': ('gold-nav/',), 'gold-fees': ('gold-fee/',),
    'gold-returns': ('gold-report/', 'gold-benchmark/'),
    'dividend-nav': ('dividend-nav/',), 'dividend-fees': ('dividend-fee/',),
    'dividend-returns': ('dividend-report/', 'dividend-parse/', 'dividend-benchmark/'),
}


def _lane_receipts(slots):
    """Read only the current slots, keeping producer prefixes separate even at a shared slot."""
    from django.db.models import Case, Q, Value, When
    from pam.market.fund_return_models import FundReturnResult

    grouped = {key: [] for key in slots if key[0] in _RECEIPT_PREFIXES}
    if not grouped:
        return grouped
    filters, labels = Q(), []
    for lane, slot in grouped:
        prefixes = Q()
        for prefix in _RECEIPT_PREFIXES[lane]:
            prefixes |= Q(attempt__request_key__startswith=prefix)
        condition = prefixes & Q(attempt__slot_at=slot)
        filters |= condition
        labels.append(When(condition, then=Value(lane)))
    results = FundReturnResult.objects.filter(filters).annotate(
        lane=Case(*labels)).order_by('-completed_at', '-id').values_list(
            'lane', 'attempt__slot_at', 'attempt__request_key', 'status', 'completed_at', 'reason',
            'evidence_id', named=True)
    for item in results:
        grouped[item.lane, item.attempt__slot_at].append(item)
    return grouped


def _dividend_replay_complete(lane, run, receipts, at):
    """Prove each failed parse against a later publication of its own original."""
    from django.core.exceptions import ValidationError
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_live_nav import catalog

    if (not at or run.status != 'FAILED' or run.error_category != 'SOURCE_FAILED'
            or not run.started_at or not run.finished_at or run.finished_at > at):
        return False
    profile = lane == 'dividend-metadata'
    kind = 'PROFILE' if profile else 'FEE'
    expected = {}
    scope = catalog()
    for item in receipts:
        if not run.started_at <= item.completed_at <= run.finished_at:
            return False
        if item.status in ('SUCCEEDED', 'UNCHANGED'):
            continue
        if item.status != 'FAILED':
            return False
        parts = item.attempt__request_key.split('/')
        if profile:
            if len(parts) != 2 or item.reason != 'FUND_RETURN_DIVIDEND_PARSE_FAILED':
                return False
            keys = {parts[1]}
        else:
            if parts == ['dividend-fee', 'round'] and item.reason == 'FUND_RETURN_DIVIDEND_FEE_ROUND_FAILED':
                continue  # Aggregate marker, never sufficient on its own.
            if (len(parts) not in (4, 5) or parts[1] != 'document' or item.reason not in (
                    'FUND_RETURN_DIVIDEND_FEE_IDENTITY_UNRESOLVED', 'FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED')):
                return False
            keys = {code for code, share in scope['shares'].items() if share['parent_code'] == parts[2]
                    and (len(parts) == 4 or code == parts[4])}
        if not item.evidence_id or not keys:
            return False
        for key in keys:
            if key in expected and expected[key] != item.evidence_id:
                return False
            expected[key] = item.evidence_id
    if not expected:
        return False
    if profile and {r.attempt__request_key for r in receipts} != {
            'dividend-metadata/' + parent for parent in scope['parents']}:
        return False
    revisions = DividendDataRevision.objects.filter(
        kind=kind, key__in=expected, evidence_id__in=expected.values(),
        observed_at__gt=run.finished_at, observed_at__lte=at).select_related('evidence__body').order_by('observed_at', 'id')
    proved = {}
    for revision in revisions:
        if revision.evidence_id != expected[revision.key]:
            continue
        try:
            revision.clean()
        except ValidationError:
            return False
        proved[revision.key] = revision
    if proved.keys() != expected.keys():
        return False
    if profile:
        return True
    from pam.market.dividend_data_store import current_fee_payloads
    current = current_fee_payloads(at)
    return (len(current) == 149 and all(current.get(k) == r.payload for k, r in proved.items())
            and _dividend_fee_month_complete(current, at))


def _remaining_dividend_fault(lane, terminals, fault, at, run, replayed):
    # Replays are per failed run, not a successful boundary for the entire lane.
    while fault and fault.error_category == 'SOURCE_FAILED':
        if fault.pk == run.pk:
            return None if replayed else fault
        key = lane, fault.scheduled_slot
        if not _dividend_replay_complete(lane, fault, _lane_receipts([key])[key], at):
            break
        fault = terminals.filter(definition_id=fault.definition_id, status='FAILED',
            scheduled_slot__gt=fault.scheduled_slot).select_related('definition').order_by('scheduled_slot', 'id').first()
    return fault


def _weekly_profile(row, run, receipts=None, *, at=None):
    if row['lane'] == 'gold-metadata':
        from pam.market.gold_catalog import catalog
        from pam.market.gold_data_models import GoldFundDataRevision as Revision
    else:
        from pam.market.dividend_live_nav import catalog
        from pam.market.dividend_data_models import DividendDataRevision as Revision
    key = row['lane'], run.scheduled_slot
    if receipts is None:
        receipts = _lane_receipts([key])[key]
    checked = receipts[0] if receipts else None
    failure = next((item for item in receipts if item.status == 'FAILED'), None)
    row.update(checked_at=checked.completed_at if checked else None,business_date=None)
    if failure:
        if row['lane'] == 'dividend-metadata' and _dividend_replay_complete(row['lane'], run, receipts, at):
            row.update(status='CHANGED', reason=None)
            return
        row.update(status='FAILED',reason=failure.reason)
    elif run.status=='SUCCEEDED':
        parents = {item.attempt__request_key.split('/')[2 if row['lane']=='gold-metadata' else 1]
                   for item in receipts if item.status in ('SUCCEEDED', 'UNCHANGED')}
        complete = parents == set(catalog()['parents'])
        changed = Revision.objects.filter(kind='PROFILE',observed_at__range=(run.started_at,run.finished_at)).exists()
        row.update(status=('CHANGED' if changed else 'UNCHANGED') if complete else 'PENDING',
                   reason=None if complete else 'FUND_METADATA_COVERAGE_INCOMPLETE')


def _nav_batches(started, lanes):
    from pam.jobs.models import JobBatch

    ids = [run.pk for pk, run in started.items()
           if lanes[pk] in ('fund-nav', 'gold-nav', 'dividend-nav') and run.status == 'SUCCEEDED']
    batches = JobBatch.objects.filter(run_id__in=ids, batch_key__in=('scheduled-nav-scope', 'scheduled-nav-demand'))
    return {(run_id, key): value for run_id, key, value in batches.values_list('run_id', 'batch_key', 'checkpoint')}


def _gold_result(row, run, *, formal=False, receipts=None, nav_batches=None):
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.gold_store import pool
    key = row['lane'], run.scheduled_slot
    if receipts is None:
        receipts = _lane_receipts([key])[key]
    latest = receipts[0] if receipts else None
    if latest:row['checked_at']=latest.completed_at
    failed = next((item for item in receipts if item.status == 'FAILED'), None)
    if failed:
        row.update(status='FAILED',reason=failed.reason);return
    if run.status!='SUCCEEDED':return
    at=run.finished_at
    if row['lane']=='gold-nav':
        if nav_batches is None:
            nav_batches = _nav_batches({run.pk: run}, {run.pk: 'gold-nav'})
        scope = nav_batches.get((run.pk, 'scheduled-nav-scope'))
        if scope is None:
            values = pool('quarter',at=at)['rows']
            complete = all(r['nav'] is not None and r['identity_status']=='VERIFIED' for r in values)
        else:
            complete = scope['accepted_count'] == scope['target_count']
            if latest is None and not scope['target_count'] and not scope['profile_count']:
                row.update(status='UNCHANGED', reason='NO_ACTIVE_NAV_TARGETS')
                return
        from pam.market.models import Observation
        observed = Observation.objects.filter(source__identifier__startswith='official-gold-nav-',
            evidence__fetched_at__range=(run.started_at, at))
        if formal:
            row['business_date'] = observed.order_by('-as_of_date').values_list('as_of_date', flat=True).first()
            changed = row['business_date'] is not None
        else:
            changed = observed.exists()
    elif row['lane']=='gold-fees':
        from pam.market.fee_monthly_policy import SHANGHAI
        values=pool('quarter',at=at,include_fee_checks=True)['rows']
        month=at.astimezone(SHANGHAI).strftime('%Y-%m')
        from pam.market.dividend_data_store import verified_fee
        complete = bool(values) and all(
            r['fees'] is not None and r['fee_reason'] != 'LATEST_SUMMARY_CHECK_FAILED'
            and verified_fee(dict(r['fees'], reason=r['fee_reason'])) for r in values)
        if complete and all(r['verified_fee_month']==month for r in values):
            row['verified_fee_month']=month
        changed=GoldFundDataRevision.objects.filter(kind='FEE',observed_at__gte=run.started_at,observed_at__lte=at).exists()
    else:
        values=pool('quarter',at=at)['rows']+pool('annual',at=at)['rows']
        complete=all(all(r['comparison'][kind]['status']=='AVAILABLE'for kind in ('report','common'))for r in values)
        changed=GoldFundDataRevision.objects.filter(kind__in=('RETURN','BENCHMARK'),
            observed_at__gte=run.started_at,observed_at__lte=at).exists()
    row.update(status=('CHANGED'if changed else'UNCHANGED')if complete else'PENDING',
        reason=None if complete else 'GOLD_'+row['lane'].removeprefix('gold-').upper()+'_COVERAGE_INCOMPLETE',
        checked_at=row['checked_at']or run.finished_at)


def _calendar_no_check(run):
    from pam.jobs.models import JobBatch
    return JobBatch.objects.filter(run_id=run.pk, batch_key='calendar-cadence',
        checkpoint__reason='CALENDAR_NO_CHECK_DUE').exists()


def _calendar_result(row, run):
    """An HTTP response, a completed check and a published year are distinct."""
    from django.db import DatabaseError
    from pam.market.calendar_contracts import CALENDAR_SPECS
    from pam.market.calendar_models import CalendarCheck, CalendarRevision
    row['business_date'] = None
    try:
        end = run.finished_at or timezone.now()
        checks = list(CalendarCheck.objects.filter(slot_at=run.scheduled_slot,
            checked_at__gte=run.started_at, checked_at__lte=end).order_by('-checked_at', '-id'))
        if checks:
            row['checked_at'] = checks[0].checked_at
        requests = {}
        for check in checks:
            key = (check.source_key, check.request_url, check.request_key)
            previous = requests.get(key)
            if previous is None or previous.status == 'ATTEMPT' and check.status != 'ATTEMPT':
                requests[key] = check
        failed = sorted((check for check in requests.values() if check.status == 'FAILED'),
            key=lambda check: (check.checked_at, str(check.pk)), reverse=True)
        if failed:
            reason = failed[0].reason
            if reason and reason.startswith('CALENDAR_REVISION_UNRESOLVED:'):
                row.update(status='FAILED', reason='CALENDAR_REVISION_UNRESOLVED', error_summary=reason[:160])
            else:
                row.update(status='FAILED', reason=reason)
        elif run.status == 'FAILED':
            row.update(status='FAILED', reason=run.error_category or 'CALENDAR_COLLECTION_FAILED')
        elif not checks and run.status == 'SUCCEEDED' and _calendar_no_check(run):
            row.update(status='UNCHANGED', reason='CALENDAR_NO_CHECK_DUE')
        elif not checks:
            row.update(status='RUNNING' if run.status == 'RUNNING' else 'PENDING', reason='CALENDAR_NOT_CHECKED')
        elif any(check.status == 'ATTEMPT' for check in requests.values()):
            row.update(status='RUNNING' if run.status == 'RUNNING' else 'PENDING', reason='CALENDAR_CHECK_INCOMPLETE')
        elif run.status == 'RUNNING':
            row.update(status='RUNNING', reason=None)
        elif run.status == 'SUCCEEDED':
            sources = {check.source_key for check in requests.values()}
            identifiers = [identifier for identifier, (source, _) in CALENDAR_SPECS.items() if source in sources]
            revisions = CalendarRevision.objects.filter(calendar_id__in=identifiers, observed_at__lte=end)
            if not revisions.exists():
                row.update(status='PENDING', reason='CALENDAR_NOT_PUBLISHED')
            else:
                row.update(status='CHANGED' if revisions.filter(observed_at__gte=run.started_at).exists()
                    else 'UNCHANGED', reason=None)
    except (DatabaseError, ValueError, TypeError, KeyError):
        row.update(status='UNKNOWN', reason='CALENDAR_CHECKS_UNAVAILABLE', checked_at=None)


def _unresolved_calendar_check(at, *, active_from=None):
    from django.db.models import Exists, OuterRef
    from pam.market.calendar_models import CalendarCheck
    from pam.market.calendar_store import current_calendar_checks
    recovered = CalendarCheck.objects.filter(source_key=OuterRef('source_key'),
        request_url=OuterRef('request_url'), request_key=OuterRef('request_key'),
        checked_at__gt=OuterRef('checked_at'), checked_at__lte=at,
        status__in=('SUCCESS', 'NOT_MODIFIED'))
    from pam.jobs import weekly_fund_policy as weekly
    failures = current_calendar_checks(CalendarCheck.objects.all(), at)
    if active_from is not None:
        failures = failures.filter(slot_at__gte=active_from)
    if weekly.active_at(at):
        failures = failures.filter(source_key__in=weekly.CALENDAR_SOURCES)
    failed = failures.filter(~Exists(recovered), status='FAILED',
        checked_at__lte=at).order_by('checked_at', 'id').first()
    if failed:
        from pam.jobs.models import JobRun
        # A logical slot is unique within its definition. Calendar checks have no run FK.
        key = 'calendar-refresh'
        run_id = JobRun.objects.filter(
            definition__job_key=key, scheduled_slot=failed.slot_at,
        ).values_list('pk', flat=True).first()
        reason = failed.reason
        if reason.startswith('CALENDAR_REVISION_UNRESOLVED:'):
            reason = 'CALENDAR_REVISION_UNRESOLVED'
        return dict(checked_at=failed.checked_at, scheduled_slot=failed.slot_at, reason=reason,
                    job_key=key, run_id=str(run_id) if run_id else None)
    return None


def _unresolved_failure(lane, terminal, report=None):
    """Preserve the failure's real source check time when that proof exists."""
    value=dict(run_id=str(terminal.pk), job_key=terminal.definition.job_key,
        checked_at=terminal.finished_at,scheduled_slot=terminal.scheduled_slot,
        reason=terminal.error_category or 'JOB_ERROR')
    if report and report['run_id']==str(terminal.pk):
        value['checked_at']=report['checked_at']
    if lane in ('dividend-metadata','gold-metadata'):
        observed=dict(lane=lane,status='FAILED',reason=value['reason'])
        _weekly_profile(observed,terminal)
        value.update(checked_at=observed['checked_at'] or value['checked_at'],reason=observed['reason'])
    elif lane=='calendar' or lane.startswith('gold-'):
        observed=dict(lane=lane,status='FAILED',reason=value['reason'],checked_at=None,business_date=None)
        (_calendar_result if lane=='calendar' else _gold_result)(observed,terminal)
        value.update(checked_at=observed['checked_at'] or value['checked_at'],reason=observed['reason'])
    elif lane.startswith('dividend-'):
        from pam.market.fund_return_models import FundReturnResult
        prefix={'dividend-nav':'dividend-nav/','dividend-fees':'dividend-fee/',
                'dividend-returns':'dividend-report/'}[lane]
        failed=FundReturnResult.objects.filter(attempt__slot_at=terminal.scheduled_slot,
            attempt__request_key__startswith=prefix,status='FAILED',completed_at__lte=terminal.finished_at).order_by('-completed_at','-id').first()
        if failed:value.update(checked_at=failed.completed_at,reason=failed.reason)
    return value


def _fee_history(at):
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnResult

    revisions = DividendDataRevision.objects.filter(kind='FEE', observed_at__lte=at).only(
        'key', 'payload', 'observed_at').order_by('-observed_at')
    documents = FundReturnResult.objects.filter(attempt__request_key__startswith='dividend-fee/document/',
        completed_at__lte=at).select_related('attempt', 'evidence').only(
            'status', 'reason', 'completed_at', 'attempt__request_key', 'attempt__slot_at',
            'evidence__request_url', 'evidence__body_id').order_by('-completed_at')
    return revisions, documents


def _dividend_fee_month_complete(current,at,*,read_progress=True,allow_forward_documents=False,history=None):
    from pam.market import fee_monthly_policy as monthly
    from pam.market.dividend_data_store import verified_fee
    if not current or not all(map(verified_fee, current.values())):return False
    if not monthly.active(at):return True
    revisions, receipts = history or _fee_history(at)
    items=monthly.Progress('dividend-fees',at,None).read()['items'] if read_progress else {}
    month=at.astimezone(monthly.SHANGHAI).strftime('%Y-%m')
    verified={}
    for revision in revisions:
        if revision.observed_at > at:
            continue
        if revision.key not in verified and revision.payload == current.get(revision.key):
            verified[revision.key]=revision.observed_at
    documents={}
    for result in receipts:
        if (result.completed_at > at or result.status not in ('SUCCEEDED', 'UNCHANGED')
                or result.reason not in ('FUND_RETURN_DIVIDEND_FEE_PARSED', 'FUND_RETURN_DIVIDEND_FEE_NOT_AVAILABLE')
                or result.evidence_id is None):
            continue
        parts = result.attempt.request_key.split('/')
        key = (parts[2], result.evidence.request_url, result.evidence.body_id)
        if len(parts) == 5:
            documents.setdefault((*key, parts[4]), result.completed_at)
        elif result.reason == 'FUND_RETURN_DIVIDEND_FEE_PARSED' and (
                allow_forward_documents or not monthly.calendar.active_at(result.attempt.slot_at)):
            documents.setdefault(key,result.completed_at)
    for code,payload in current.items():
        state=items.get(code,{})
        document_key=(payload.get('catalog_row',{}).get('fundCode'),payload.get('document_url'),payload.get('document_sha256'))
        checked=max(filter(None,(verified.get(code),documents.get((*document_key, code)),
                                 documents.get(document_key))),default=None)
        if state.get('debt') or not (state.get('month')==month or
                checked and checked.astimezone(monthly.SHANGHAI).strftime('%Y-%m')==month):return False
    return bool(current)


def _first_possible_fund_fee_recovery():
    """Every healthy share needs an accepted summary with a rate and subscription terms."""
    from django.db.models import Min
    from pam.market.fund_fee_contracts import fee_codes
    from pam.market.fund_product_summary_models import FundProductSummaryResult

    codes = set(fee_codes())
    results = FundProductSummaryResult.objects.filter(
        status='SUCCEEDED', attempt__code__in=codes,
        snapshot__payload__comprehensive_rate__isnull=False,
        snapshot__payload__subscription__isnull=False,
    ).exclude(snapshot__payload__comprehensive_rate=None).exclude(snapshot__payload__subscription=None)
    first = dict(results.values_list('attempt__code').annotate(first_seen=Min('completed_at')))
    return max(first.values()) if first and first.keys() == codes else None


def _fee_recovery(lane,terminals,first_fault):
    """Find complete historical recovery, never a partial/no-op job alone.

    Rebuild at each successful boundary, excluding future receipts and mutable
    month/debt state. A new attempt cannot resurrect an already cleared fault.
    """
    candidates=terminals.filter(status='SUCCEEDED',scheduled_slot__gt=first_fault.scheduled_slot).order_by('-scheduled_slot','-id')
    if lane == 'fund-fees':
        # This lower bound can only rule out impossible rounds. Later candidates
        # still undergo the complete check against evidence available at that time.
        earliest = _first_possible_fund_fee_recovery()
        if earliest is None:
            return None, None
        from .fund_product_summary_health import recovered_summary
        return recovered_summary(candidates.filter(finished_at__gte=earliest)), None

    from pam.market.dividend_data_store import current_fee_payloads
    if not candidates:
        return None, None
    history = _fee_history(max(row.finished_at for row in candidates))
    uncertain = previous = None
    for candidate in candidates:
        # Reuse the canonical verifier only across identical evidence boundaries.
        # Month/debt decisions still use the exact finish time of each candidate.
        boundary = (next((r.observed_at for r in history[0] if r.observed_at <= candidate.finished_at), None),
                    next((r.completed_at for r in history[1] if r.completed_at <= candidate.finished_at), None))
        if boundary != previous:
            current = current_fee_payloads(candidate.finished_at)
            previous = boundary
        covered=len(current)==149
        complete=covered and _dividend_fee_month_complete(current,candidate.finished_at,read_progress=False,history=history)
        # Forward document-only receipts cannot prove which shares were processed.
        if covered and not complete and uncertain is None and _dividend_fee_month_complete(
                current,candidate.finished_at,read_progress=False,allow_forward_documents=True,history=history):
            uncertain=candidate
        if complete:return candidate,uncertain
    return None,uncertain


def _lane_runs(runs, order):
    from django.db.models import F, Window
    from django.db.models.functions import RowNumber

    ranked = runs.annotate(lane_rank=Window(
        RowNumber(), partition_by=F('definition_id'), order_by=order)).filter(lane_rank=1)
    return {run.definition_id: run for run in ranked}


def _lane_faults(terminals, lanes):
    from django.db.models import Exists, OuterRef, Q
    from pam.jobs.models import JobBatch

    # Fees need independent coverage evidence. A quiet calendar slot cannot restore a failure.
    fees = [pk for pk, lane in lanes.items() if lane in ('fund-fees', 'dividend-fees')]
    calendars = [pk for pk, lane in lanes.items() if lane == 'calendar']
    quiet = JobBatch.objects.filter(batch_key='calendar-cadence',
        checkpoint__reason='CALENDAR_NO_CHECK_DUE').values('run_id')
    recovery = terminals.filter(status='SUCCEEDED', definition_id=OuterRef('definition_id'),
        scheduled_slot__gte=OuterRef('scheduled_slot')).exclude(definition_id__in=calendars, pk__in=quiet)
    faults = terminals.filter(Q(definition_id__in=fees) | ~Exists(recovery), status='FAILED')
    fx_ids = [pk for pk, lane in lanes.items() if lane == FX_LANE]
    if fx_ids:
        candidates = faults.filter(definition_id__in=fx_ids, error_category='FX_NOT_PUBLISHED_TODAY')
        faults = faults.exclude(pk__in=[run.pk for run in candidates if closed_fx_run(run)])
    return _lane_runs(faults.select_related('definition'), ['scheduled_slot', 'id'])


def read_lanes(profile, *, reports=None, at=None, fee_items=(), job_lanes=None, active_from=None):
    from pam.jobs import collection_scope
    if job_lanes is None:
        if not collection_scope.enabled(profile):return None
        job_lanes = collection_scope.active_lanes()
    from pam.jobs.models import JobDefinition,JobRun
    from pam.market.collection_reports import read_collection_reports
    from pam.market.fund_product_summary_models import FundProductSummaryResult
    from pam.market.yield_models import YieldCollectionResult
    root=profile.data_root/'source-collection'
    if reports is None:reports=read_collection_reports(profile)if root.exists()else{}
    sources={'fund-nav':'SOURCE01','fund-metadata':'SOURCE02','fund-announcements':'SOURCE04','abc-bond':'SOURCE05'}
    from .collection_day_health import day_state
    from .fund_collection_monitor import (
        ANNOUNCEMENT_LANES, FREQUENCIES, SHARED_FUND_TASKS, additional_notice_rows, apply_component_skip,
        combine_shared_rows, independent_announcement_row, index_rows, ROLLING_NOTICE_LANES,
    )
    at=at or timezone.now()
    from pam.jobs import weekly_fund_policy as weekly
    independent_groups = {ANNOUNCEMENT_LANES[lane] for lane in job_lanes.values() if lane in ANNOUNCEMENT_LANES}
    announcement_receipts = {}
    if independent_groups:
        from pam.market.announcement_checks import latest

        announcement_receipts = latest(at)
        if active_from is not None:
            announcement_receipts = {code: item for code, item in announcement_receipts.items()
                                     if item['checked_at'] >= active_from}
    rows=[]
    producers = {}
    definitions = JobDefinition.objects.in_bulk(job_lanes, field_name='job_key')
    lanes = {definition.pk: job_lanes[key] for key, definition in definitions.items()}
    runs = JobRun.objects.filter(definition_id__in=lanes).defer('result', 'checkpoint', 'version_bindings')
    if active_from is not None:
        runs = runs.filter(scheduled_slot__range=(active_from, at))
    started = _lane_runs(runs.filter(started_at__lte=at), ['-started_at', '-id'])
    scheduled_runs = _lane_runs(runs.filter(scheduled_slot__lte=at), ['-scheduled_slot', '-id'])
    terminals = runs.filter(finished_at__lte=at)
    nav_batches = _nav_batches(started, lanes)
    lane_receipts = _lane_receipts((lanes[pk], run.scheduled_slot) for pk, run in started.items())
    lane_faults = None
    for job,lane in job_lanes.items():
        definition = definitions.get(job)
        run = started.get(definition.pk) if definition else None
        producers[job] = run
        name = LABELS['fund-announcements' if lane in ANNOUNCEMENT_LANES or lane in ROLLING_NOTICE_LANES else lane]
        row=dict(lane=lane,name=name,producer_job_key=job,status='PENDING',scheduled_slot=run.scheduled_slot if run else None,
            next_slot=definition.next_slot if definition else None,checked_at=None,business_date=None,reason=None)
        if lane == FX_LANE:
            row['source_label'] = '中国货币网（CFETS）'
        scheduled = scheduled_runs.get(definition.pk) if definition else None
        if lane in ANNOUNCEMENT_LANES:
            rows.append(independent_announcement_row(row, definition, run, scheduled, announcement_receipts,
                                                     at, active_from=active_from))
            continue
        if lane in ROLLING_NOTICE_LANES:
            rows.extend(additional_notice_rows(row, definition, run, scheduled, at, active_from=active_from,
                                               groups={ROLLING_NOTICE_LANES[lane]}, dedicated=True))
            continue
        if lane == 'fund-announcements':
            shared_groups = {group for lane, group in ROLLING_NOTICE_LANES.items() if lane not in job_lanes.values()}
            if shared_groups:
                rows.extend(additional_notice_rows(row, definition, run, scheduled, at, active_from=active_from,
                                                   groups=shared_groups))
            if independent_groups == set(ANNOUNCEMENT_LANES.values()):
                continue
        if weekly.active_at(at):
            if lane in ('dividend-nav','gold-nav'):
                row['name'] = {'dividend-nav':'红利基金净值','gold-nav':'黄金基金净值'}[lane]
        split = (active_from is not None or weekly.active_at(at)) and lane in FREQUENCIES
        if split:
            rows.extend(item for item in index_rows(row, definition, run, scheduled, reports, at, fee_items,
                                                   active_from=active_from)
                        if lane != 'fund-announcements' or item['groups'][0] not in independent_groups)
        if run and lane=='fund-nav' and active_from is None:
            from pam.jobs.models import JobBatch
            gap = JobBatch.objects.filter(run=run,batch_key='scheduled-nav-demand',checkpoint__unmapped__gt=0).first()
            if gap:
                issue={**row,'status':'PENDING','reason':'NAV_SOURCE_UNMAPPED','checked_at':gap.committed_at,
                       'business_date':None,'groups':[]}
                issue['today']=day_state(issue,at=at,enabled=getattr(definition,'enabled',None),run=scheduled)
                issue.update(lane='nav-unmapped',name='待绑定净值来源')
                rows.append(issue)
        if split:
            continue
        if run:
            row.update(status={'RUNNING':'RUNNING','FAILED':'FAILED'}.get(run.status,'UNKNOWN'),
                business_date=run.last_success_data_date,reason=run.error_category or None)
            if lane == 'fund-portfolio' and run.status == 'SUCCEEDED':
                from pam.market.models import FundPortfolioResult
                published = FundPortfolioResult.objects.filter(attempt__slot_at=run.scheduled_slot,
                    disclosure__observed_at__gte=run.started_at, completed_at__lte=at).exists()
                row.update(status='CHANGED' if published else 'UNCHANGED', checked_at=run.finished_at)
            if lane == FX_LANE:
                _fx_result(row, run, at)
            report=reports.get(sources.get(lane))
            if report and report['run_id']==str(run.pk):
                row.update(checked_at=report['checked_at'],business_date=max(report['business_dates'],default=None))
                if run.status=='SUCCEEDED' and report['status'] in ('PUBLISHED','UNCHANGED_RECONFIRMED'):
                    row['status']='CHANGED'if report['counts']['published']else'UNCHANGED'
                if lane=='fund-nav' and run.status=='SUCCEEDED' and report.get('reason')=='NO_ACTIVE_NAV_TARGETS':
                    row.update(status='UNCHANGED', reason='NO_ACTIVE_NAV_TARGETS')
                if lane=='abc-bond':
                    reference=reports.get('SOURCE06')
                    if run.status=='SUCCEEDED'and not row['reason']and(not reference or reference['run_id']!=str(run.pk)):
                        row['reason']='REFERENCE_PHASE_NOT_OBSERVED'
            if lane=='calendar':
                _calendar_result(row, run)
            if lane in ('gold-metadata','dividend-metadata'):
                _weekly_profile(row, run, lane_receipts[lane, run.scheduled_slot], at=at)
            elif lane.startswith('gold-'):
                _gold_result(row, run, formal=active_from is not None, nav_batches=nav_batches,
                             receipts=lane_receipts[lane, run.scheduled_slot])
            if lane=='fund-fees' and run.status=='SUCCEEDED':
                receipts = list(FundProductSummaryResult.objects.filter(attempt__slot_at=run.scheduled_slot)
                                .order_by('-completed_at').values('status', 'reason', 'completed_at'))
                if receipts:
                    from pam.market.fund_data_status import outcome_health
                    row.update(checked_at=receipts[0]['completed_at'], **outcome_health(receipts))
                else:
                    from pam.jobs.models import JobBatch
                    if JobBatch.objects.filter(run=run,batch_key='official-product-summary-daily',
                            checkpoint__source='EID_PRODUCT_SUMMARIES',checkpoint__attempted=0,checkpoint__succeeded=0).exists():
                        row.update(status='UNCHANGED',checked_at=run.finished_at)
                if row['status'] in ('CHANGED','UNCHANGED'):
                    from .fund_product_summary_health import product_summary_health
                    coverage=product_summary_health(at=run.finished_at)
                    from pam.market import fee_monthly_policy as monthly
                    if coverage['status']=='HEALTHY' and monthly.active(run.finished_at):
                        row['verified_fee_month']=run.finished_at.astimezone(monthly.SHANGHAI).strftime('%Y-%m')
                    if coverage['status']!='HEALTHY':
                        row.update(status=
                            'FAILED' if coverage['reason']=='EID_SUMMARY_COLLECTION_FAILED' else 'PENDING',
                            checked_at=run.finished_at,reason=coverage['reason'])
            if lane=='yield-curve' and run.status in ('SUCCEEDED', 'FAILED'):
                from pam.market.yield_runtime import SHANGHAI, retry_receipt

                result = YieldCollectionResult.objects.filter(attempt__claimed_at__gte=run.started_at,
                    completed_at__lte=min(run.finished_at or at, at)).select_related('snapshot').order_by('-completed_at').first()
                terminal = None
                if result:
                    terminal = dict(status=result.status, completed_at=result.completed_at, reason=result.reason,
                                    business_date=result.snapshot.business_date if result.snapshot else None)
                else:
                    retry = retry_receipt(run.scheduled_slot.astimezone(SHANGHAI).date())
                    if (retry and retry['slot'] == run.scheduled_slot and retry['result']
                            and run.started_at <= retry['claimed_at']
                            <= retry['result']['completed_at'] <= min(run.finished_at or at, at)):
                        terminal = retry['result']
                if terminal and (run.status == 'SUCCEEDED' or terminal['status'] == 'FAILED'):
                    row.update(status={'SUCCEEDED': 'CHANGED', 'SKIPPED': 'UNCHANGED', 'FAILED': 'FAILED'}[terminal['status']],
                               checked_at=terminal['completed_at'], business_date=terminal['business_date'],
                               reason=None if terminal['status'] == 'SUCCEEDED' else terminal['reason'])
                elif active_from is not None and run.status == 'SUCCEEDED':
                    row.update(status='PENDING', reason='YIELD_RESULT_UNVERIFIED', business_date=None)
            if lane=='valuation' and run.status=='SUCCEEDED':
                from pam.jobs.models import JobBatch
                batches=JobBatch.objects.filter(run=run)
                if batches.filter(checkpoint__reason='NO_INPUT_GENERATION_CHANGE').exists():
                    row.update(status='UNCHANGED',checked_at=run.finished_at)
                elif batches.exists():row.update(status='CHANGED',checked_at=run.finished_at)
            if lane=='fund-returns' and run.status=='SUCCEEDED':
                from pam.market.fund_return_models import FundReturnComparison,FundReturnResult
                snapshot=FundReturnComparison.objects.order_by('-observed_at','-id').first()
                row.update(status='PENDING' if snapshot is None or any(r['status']=='PENDING' for r in snapshot.payload['rows']) else
                    'CHANGED' if snapshot.observed_at>=run.started_at else 'UNCHANGED',checked_at=run.finished_at)
                if snapshot and any(r['domestic_return_pct'] is not None for r in snapshot.payload['rows']):
                    from datetime import date
                    row['business_date']=date.fromisoformat(snapshot.payload['bounds']['end'])
            if lane in ('dividend-nav','dividend-fees','dividend-returns'):
                from django.db.models import Max
                from pam.market.dividend_data_models import DividendDataRevision
                receipts = lane_receipts[lane, run.scheduled_slot]
                checked = receipts[0].completed_at if receipts else None
                failure = next((item for item in receipts if item.status == 'FAILED'), None)
                if checked:row['checked_at']=checked
                scope = nav_batches.get((run.pk, 'scheduled-nav-scope')) if lane == 'dividend-nav' else None
                if scope is not None and checked is None and not scope['target_count'] and not scope['profile_count']:
                    row.update(status='UNCHANGED', reason='NO_ACTIVE_NAV_TARGETS')
                elif failure and lane == 'dividend-fees' and _dividend_replay_complete(lane, run, receipts, at):
                    row.update(status='CHANGED', reason=None)
                elif failure:
                    row.update(status='FAILED', reason=failure.reason)
                elif run.status=='SUCCEEDED':
                    row['checked_at']=checked or run.finished_at
                    changed=False
                    if lane=='dividend-nav':
                        from datetime import date
                        from pam.market.dividend_live_nav import new_codes
                        from pam.market.dividend_research import live_research_snapshot
                        if scope is None:
                            members=[s for p in live_research_snapshot()['records'] for s in p['shares']if s['code']in new_codes()]
                            complete=len(members)==147 and all(s['live_nav']['status']=='ACCEPTED'for s in members)
                            row['business_date']=max((date.fromisoformat(s['live_nav']['as_of_date'])
                                for s in members if s['live_nav']['as_of_date']),default=None)
                        else:
                            complete = scope['accepted_count'] == scope['target_count']
                            if checked is None:
                                row['checked_at'] = None
                        from pam.market.models import Observation
                        observed = Observation.objects.filter(source__identifier__startswith='official-dividend-nav-',
                            evidence__fetched_at__range=(run.started_at, run.finished_at))
                        if active_from is not None:
                            latest = observed.aggregate(latest=Max('as_of_date'))['latest']
                            row['business_date'] = latest
                            changed = latest is not None
                        else:
                            changed = observed.exists()
                    elif lane=='dividend-fees':
                        from pam.market.dividend_data_store import current_fee_payloads
                        current=current_fee_payloads(run.finished_at)
                        complete=len(current)==149
                        complete=complete and _dividend_fee_month_complete(current,run.finished_at)
                        from pam.market import fee_monthly_policy as monthly
                        if complete and monthly.active(run.finished_at):
                            row['verified_fee_month']=run.finished_at.astimezone(monthly.SHANGHAI).strftime('%Y-%m')
                        changed=DividendDataRevision.objects.filter(
                            kind='FEE', observed_at__range=(run.started_at, run.finished_at)).exists()
                    else:
                        from pam.market.dividend_return_store import build_comparisons
                        from pam.market.fund_return_collection import target_periods
                        comparisons=[build_comparisons(p,'TRACKED_TOTAL_RETURN',at=run.finished_at)
                                     for p in target_periods(run.scheduled_slot)]
                        complete=all(all(r['status']=='AVAILABLE'for r in c['rows'])for c in comparisons)
                        from pam.market.dividend_return_models import DividendReturnObservation
                        changed=(DividendDataRevision.objects.filter(kind='BENCHMARK',observed_at__gte=run.started_at).exists()
                            or DividendReturnObservation.objects.filter(observed_at__gte=run.started_at).exists())
                    row.update(status=('CHANGED'if changed else'UNCHANGED')if complete else'PENDING',
                        reason=None if complete else{'dividend-nav':'DIVIDEND_NAV_COVERAGE_INCOMPLETE',
                            'dividend-fees':'DIVIDEND_FEE_COVERAGE_INCOMPLETE',
                            'dividend-returns':'DIVIDEND_COMPARISON_COVERAGE_INCOMPLETE'}[lane])
            # Handler SOURCE_FAILED still has durable per-input results. Read
            # them even when the parent job failed, rather than hide the cause.
            if run.status in ('FAILED','SUCCEEDED') and lane in ('fund-fees','fund-returns'):
                if lane=='fund-fees':
                    detailed=FundProductSummaryResult.objects.filter(attempt__slot_at=run.scheduled_slot,status='FAILED').order_by('-completed_at').first()
                else:
                    from pam.market.fund_return_models import FundReturnResult
                    detailed=FundReturnResult.objects.filter(attempt__slot_at=run.scheduled_slot,status='FAILED',
                        attempt__request_key__regex=r'^(eid\.csrc\.gov\.cn|workplace\.vanguard\.com|personal1\.vanguard\.com|www\.invesco\.com|dng-api\.invesco\.com|www\.safe\.gov\.cn)/').order_by('-completed_at').first()
                if detailed:row.update(status='FAILED',reason=detailed.reason,checked_at=detailed.completed_at)
            if lane=='abc-bond':
                from .quote_diagnostic import for_run
                diagnostic=for_run(profile.data_root,run)
                if diagnostic['checked_at']:
                    row.update(checked_at=diagnostic['checked_at'])
                    if diagnostic['outcome']in('FAILED','PARTIAL'):row.update(status='FAILED',reason=diagnostic['reason'])
                    elif diagnostic['outcome']=='SUCCEEDED' and (active_from is None or run.status != 'FAILED'):
                        row.update(status={'NO_RECORDS':'UNCHANGED','UNCHANGED':'UNCHANGED','CHANGED':'CHANGED'}.get(diagnostic['update_state'],'PENDING'),
                            reason=diagnostic['reason'])
                elif (diagnostic['reason'] in ('SOURCE05_DIAGNOSTIC_INVALID', 'SOURCE05_NOT_OBSERVED')
                      and (active_from is None or run.status != 'FAILED')):
                    row.update(status='UNKNOWN', reason=diagnostic['reason'])
        unresolved=None
        calendar_no_check = lane=='calendar' and row['reason']=='CALENDAR_NO_CHECK_DUE'
        replayed = (run and lane in ('dividend-metadata', 'dividend-fees')
                    and run.status == 'FAILED' and row['status'] == 'CHANGED')
        if run and (calendar_no_check or replayed or row['status'] not in ('CHANGED','UNCHANGED')
                and (run.status!='SUCCEEDED' or lane in ('fund-fees','dividend-fees'))):
            if lane_faults is None:
                lane_faults = _lane_faults(terminals, lanes)
            terminal = lane_faults.get(definition.pk)
            recovery_unknown = False
            if terminal and lane in ('fund-fees', 'dividend-fees'):
                history = terminals.filter(definition=definition)
                restored, uncertain = _fee_recovery(lane, history, terminal)
                faults = history.filter(status='FAILED').select_related('definition').order_by('scheduled_slot', 'id')
                if restored:
                    faults = faults.filter(scheduled_slot__gt=restored.scheduled_slot)
                    terminal = faults.first()
                if uncertain:
                    newer = faults.filter(scheduled_slot__gt=uncertain.scheduled_slot).first()
                    recovery_unknown = newer is None
                    terminal = newer or terminal
            if terminal and lane in ('dividend-metadata', 'dividend-fees'):
                terminal = _remaining_dividend_fault(lane, terminals, terminal, at, run, replayed)
            if terminal:
                unresolved=_unresolved_failure(lane,terminal,reports.get(sources.get(lane)))
                if replayed:
                    row.update(status='FAILED', reason=unresolved['reason'], checked_at=unresolved['checked_at'])
                if recovery_unknown and row['status']=='FAILED' and run.scheduled_slot>uncertain.scheduled_slot:
                    unresolved=dict(run_id=str(run.pk),job_key=job,checked_at=row['checked_at'],scheduled_slot=run.scheduled_slot,reason=row['reason'])
                    recovery_unknown=False
                if recovery_unknown:
                    unresolved['recovery_status']='UNKNOWN'
                    if row['status']=='PENDING':row['reason']='FEE_RECOVERY_TIME_UNVERIFIED'
                elif lane in ('fund-fees','dividend-fees') and row['status']=='PENDING':
                    row.update(status='FAILED',reason=unresolved['reason'],checked_at=unresolved['checked_at'])
        if lane=='calendar' and run:
            unresolved = _unresolved_calendar_check(at, active_from=active_from) or unresolved
        if run and lane in ('fund-nav','dividend-nav','gold-nav') and run.status=='SUCCEEDED':
            demand = nav_batches.get((run.pk, 'scheduled-nav-demand'))
            if demand and demand['calendar_unknown'] and row['status']!='FAILED':
                row.update(status='PENDING',reason='NAV_CALENDAR_UNKNOWN')
            elif demand and demand['closed'] and row['reason']=='NO_ACTIVE_NAV_TARGETS':
                row.update(reason='NAV_MARKET_CLOSED')
        row['today']=day_state(row,at=at,enabled=getattr(definition,'enabled',None),
            start_at=getattr(definition,'start_at',None),run=scheduled,unresolved=unresolved,active_from=active_from)
        if lane in SHARED_FUND_TASKS and weekly.active_at(at):
            apply_component_skip(row, scheduled)
        row.pop('verified_fee_month',None)
        rows.append(row)
    for row in rows:
        lane = row['lane']
        if 'frequency' in row:
            continue
        if lane in weekly.HOURS and weekly.active_at(at):
            row['frequency'] = 'WEEKLY'
        elif lane.endswith('-fees'):
            row['frequency'] = 'MONTHLY'
        elif lane.endswith('-returns'):
            row['frequency'] = 'REPORT'
        elif lane in ('calendar','valuation','abc-bond'):
            row['frequency'] = 'INTRADAY'
        else:
            row['frequency'] = 'DAILY'
        if 'groups' not in row:
            row['groups'] = (['DIVIDEND'] if lane.startswith('dividend-') else ['GOLD'] if lane.startswith('gold-')
                             else ['SP500','NASDAQ100'] if lane.startswith('fund-') else [])
    # The combined row selects one component. Restore each child's own identity
    # after combine_shared_rows projects its fixed list of public fields.
    identities = {}
    for row in rows:
        key = row.get('producer_job_key')
        run = producers.get(key)
        stamp = row.get('checked_at')
        checked = datetime.fromisoformat(stamp) if isinstance(stamp, str) else stamp
        matched = (run and checked and run.started_at and run.started_at <= checked <= (run.finished_at or at)
                   and row['scheduled_slot'] == run.scheduled_slot and row.get('round_checked') != 0)
        identity = dict(producer_job_key=key, observed_at=stamp,
                        evidence_run_id=str(run.pk) if matched else None)
        identities[row['lane']] = identity
        row.update(identity)
    combined = combine_shared_rows(rows)
    for row in combined:
        for check in row.get('source_checks', ()):
            check.update(identities[check['lane']])
    return combined
