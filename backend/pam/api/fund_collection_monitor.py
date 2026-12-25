"""Attribute collection evidence to the fund group it actually covers."""
from datetime import datetime

from django.db.models import Q

from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_LANES, ROLLING_ANNOUNCEMENT_LANES, nav_catchup_slot
from pam.jobs.models import JobBatch, SystemSetting
from pam.market.fund_return_contracts import INDEX_TICKERS, share_scope

from .collection_day_health import day_state


GROUP_NAMES = {'SP500': '标普500', 'NASDAQ100': '纳指100'}
ANNOUNCEMENT_LANES = {lane: group for group, lane in ANNOUNCEMENT_GROUP_LANES.items()}
ROLLING_NOTICE_LANES = {lane: group for group, lane in ROLLING_ANNOUNCEMENT_LANES.items()}
FREQUENCIES = {'fund-nav': 'DAILY', 'fund-metadata': 'WEEKLY', 'fund-fees': 'MONTHLY',
               'fund-returns': 'REPORT', 'fund-announcements': 'DAILY'}
NAV_CATCHUP_ALREADY_COVERED = 'NAV_CATCHUP_ALREADY_COVERED'
SOURCE_SKIPS = frozenset(('SOURCE_BUDGET_UNAVAILABLE', 'NO_ACTIVE_NAV_TARGETS', 'NAV_MARKET_CLOSED',
                          NAV_CATCHUP_ALREADY_COVERED))
NORMAL_JOB_SKIPS = SOURCE_SKIPS | {
    'SKIPPED_CALENDAR', 'SKIPPED_BUDGET', 'SOURCE_BUDGET', 'SOURCE_BUDGET_INTERVAL',
    'SOURCE_BUDGET_BACKOFF', 'SOURCE_BUDGET_HOST_BACKOFF', 'FEE_MONTH_VERIFIED',
    'WEEKLY_FUND_NO_OPEN_DAY', 'WEEKLY_FUND_NO_SLOT_TODAY', 'EID_SUMMARY_MONTHLY_CHECK_PENDING',
    'FUND_GROUP_NO_FEE_ATTEMPT',
}
ROLLING_PENDING = frozenset(('PURCHASE_MONITOR_NOT_YET_CHECKED', 'PURCHASE_MONITOR_IN_PROGRESS'))
SHARED_FUND_TASKS = {
    'dividend-nav': ('fund-nav-DIVIDEND', '红利基金净值', '共用净值采集'),
    'gold-nav': ('fund-nav-GOLD', '黄金基金净值', '共用净值采集'),
    'dividend-fees': ('fund-fees-DIVIDEND', '红利基金交易费率', '共用产品资料复核'),
    'gold-fees': ('fund-fees-GOLD', '黄金基金交易费率', '共用产品资料复核'),
}
_CHECK_FIELDS = ('lane', 'status', 'reason', 'checked_at', 'business_date', 'scheduled_slot', 'next_slot',
                 'round_checked', 'round_expected', 'today')


def _check_priority(row):
    today = row.get('today') or {}
    if today.get('phase') == 'DISABLED':
        return 0
    unresolved = today.get('unresolved')
    if row['status'] == 'FAILED' or today.get('status') in ('FAILED', 'OVERDUE'):
        return 8
    if unresolved:
        return 7
    if today.get('status') == 'UNKNOWN' or row['status'] == 'UNKNOWN':
        return 6
    if row['status'] == 'RUNNING' or today.get('status') == 'RUNNING':
        return 5
    if today.get('status') == 'NOT_DUE':
        return 2 if today.get('reason') == NAV_CATCHUP_ALREADY_COVERED else 1
    if row['status'] == 'PENDING' and row['reason']:
        return 4
    if row['status'] == 'CHANGED':
        return 3
    if row['status'] == 'PENDING':
        return 2
    return 1


def combine_shared_rows(rows):
    """Publish one fund-group task, with both jobs' original evidence attached."""
    by_lane = {row['lane']: row for row in rows}
    combined = {}
    for lane, (shared_lane, name, shared_label) in SHARED_FUND_TASKS.items():
        shared = by_lane.get(shared_lane)
        if shared is None:
            continue
        dedicated = by_lane.get(lane)
        checks = [('基金池采集', dedicated), (shared_label, shared)] if dedicated else [(shared_label, shared)]
        selected = max((check for _, check in checks), key=_check_priority)
        row = {**selected, 'lane': lane, 'name': name}
        row.pop('round_checked', None)
        row.pop('round_expected', None)
        # The component checks can cover different slots, and fee share
        # scopes can overlap. Preserve their counters independently.
        row['source_checks'] = [dict(name=label, **{key: check[key] for key in _CHECK_FIELDS if key in check})
                                for label, check in checks]
        combined[lane if dedicated else shared_lane] = row
        if dedicated:
            combined[shared_lane] = None
    return [merged for row in rows if (merged := combined.get(row['lane'], row)) is not None]


def apply_component_skip(row, scheduled):
    """Only the job behind this specific component can establish a skip."""
    today = row['today']
    if (scheduled and scheduled.status == 'SKIPPED' and scheduled.scheduled_slot == today['window_start']
            and today['status'] == 'OVERDUE' and row['status'] != 'FAILED'
            and scheduled.error_category in NORMAL_JOB_SKIPS):
        today.update(status='NOT_DUE', reason=scheduled.error_category)


def _window(row, definition, scheduled, at, *, active_from=None):
    if scheduled is not None and scheduled.status == 'FAILED':
        scheduled = None
    today = day_state(row, at=at, enabled=getattr(definition, 'enabled', None),
                      start_at=getattr(definition, 'start_at', None), run=scheduled, active_from=active_from)
    if row['scheduled_slot'] and row['scheduled_slot'] == today['window_start'] and row['reason'] in SOURCE_SKIPS:
        today.update(status='NOT_DUE', reason=row['reason'])
    elif (today['status'] == 'OVERDUE' and row['reason'] in ROLLING_PENDING
          and (active_from is None or scheduled is not None and scheduled.started_at is not None)):
        today.update(status='NOT_DUE', reason=row['reason'])
    elif (today['phase'] in ('WITHIN', 'BETWEEN', 'AFTER') and
            (today['status'] == 'COMPLETED' or row['scheduled_slot'] == today['window_start']) and
            row['status'] in ('PENDING', 'UNKNOWN') and row['reason'] and
            row['reason'] not in ROLLING_PENDING and
            getattr(scheduled, 'status', None) not in ('RUNNING', 'QUEUED')):
        today.update(status='UNKNOWN', reason=row['reason'])
    return today


def _receipt(report, codes, run):
    if not report or report['run_id'] != str(run.pk):
        return {}
    if report.get('status') == 'SKIPPED' and report['reason'] in SOURCE_SKIPS:
        return dict(status='UNCHANGED', reason=report['reason'])
    items = [item for item in report.get('items', ()) if item['code'] in codes]
    if not items:
        return {}
    failed = next((item for item in items if item['status'] == 'FAILED'), None)
    accepted = [item for item in items if item['status'] in ('PUBLISHED', 'UNCHANGED_RECONFIRMED')]
    status = ('FAILED' if failed else
              'PENDING' if len(accepted) < len(codes) else
              'CHANGED' if any(item['status'] == 'PUBLISHED' for item in accepted) else 'UNCHANGED')
    return dict(status=status, reason=(failed['reason'] if failed else
                'FUND_GROUP_COVERAGE_INCOMPLETE' if status == 'PENDING' else None),
                checked_at=report['checked_at'], business_date=max(
                    (item['business_date'] for item in accepted if item['business_date']), default=None),
                round_checked=len(items), round_expected=len(codes))


def _nav_state(run, report, codes, frozen, *, covered_codes=None):
    if frozen and frozen['slot'] == run.scheduled_slot.isoformat():
        targets = codes.intersection(frozen['codes'])
        fact = _receipt(report, targets, run)
        if codes.intersection(frozen['unknown']) and fact.get('status') != 'FAILED':
            return {**fact, 'status': 'PENDING', 'reason': 'NAV_CALENDAR_UNKNOWN'}
        if run.status == 'SUCCEEDED' and not targets:
            reason = 'NAV_MARKET_CLOSED' if codes.intersection(frozen['closed']) else 'NO_ACTIVE_NAV_TARGETS'
            return dict(status='UNCHANGED', reason=reason)
        if (run.status == 'SUCCEEDED' and targets and report and report['run_id'] == str(run.pk)
                and fact.get('status') not in ('FAILED', 'CHANGED')
                and (not fact or fact.get('reason') in ('NO_ACTIVE_NAV_TARGETS', 'FUND_GROUP_COVERAGE_INCOMPLETE'))
                and nav_catchup_slot(run.scheduled_slot)):
            attempted = {item['code'] for item in report.get('items', ())}
            omitted = targets - attempted
            if covered_codes is None and omitted:
                # Older runs lack a skip checkpoint. Use only facts already known at the slot.
                from pam.market.nav_collection_scope import catchup_nav_codes

                covered_codes = omitted - catchup_nav_codes(
                    'fund-nav', omitted, run.scheduled_slot, captured_by=run.scheduled_slot)
            expected = targets - (omitted & set(covered_codes or ()))
            if not expected:
                return dict(status='UNCHANGED', reason=NAV_CATCHUP_ALREADY_COVERED,
                            checked_at=report['checked_at'])
            return _receipt(report, expected, run) or dict(
                status='PENDING', reason='FUND_GROUP_COVERAGE_INCOMPLETE', checked_at=report['checked_at'],
                round_checked=0, round_expected=len(expected))
        return fact
    # The freeze belongs to the latest slot only. A partial archived
    # receipt can supply dates and failures, but cannot prove coverage.
    fact = _receipt(report, codes, run)
    for key in ('round_checked', 'round_expected'):
        fact.pop(key, None)
    if fact and fact['status'] != 'FAILED' and fact['reason'] not in SOURCE_SKIPS:
        fact.update(status='PENDING', reason='FUND_GROUP_NAV_DEMAND_UNAVAILABLE')
    return fact


def _fee_state(run, codes, at, items):
    from pam.market.fund_product_summary_models import FundProductSummaryResult
    from pam.market.fund_data_status import outcome_health
    from pam.market import fee_monthly_policy as monthly

    results = list(FundProductSummaryResult.objects.filter(
        attempt__slot_at=run.scheduled_slot, attempt__code__in=codes, completed_at__lte=at
    ).order_by('-completed_at', '-id').values('status', 'reason', 'completed_at', 'snapshot__payload__publication_date'))
    scoped = [item for item in items if item['code'] in codes]
    failures = [item for item in scoped if item['status'] == 'DEGRADED' and item['last_attempt_at']]
    if failures:
        failed = max(failures, key=lambda item: item['last_attempt_at'])
        return dict(status='FAILED', reason=failed['reason'], checked_at=failed['last_attempt_at'])
    facts = {}
    if results:
        facts = dict(**outcome_health(results), checked_at=results[0]['completed_at'],
                     business_date=max((item['snapshot__payload__publication_date'] for item in results
                                        if item['snapshot__payload__publication_date']), default=None))
    if facts.get('status') == 'FAILED':
        return facts
    if scoped and len(scoped) == len(codes) and all(item['status'] == 'HEALTHY' for item in scoped):
        facts.setdefault('status', 'UNCHANGED')
        if monthly.active(at):
            facts['verified_fee_month'] = at.astimezone(monthly.SHANGHAI).strftime('%Y-%m')
    elif any(item['status'] != 'HEALTHY' and item['reason'] != 'EID_SUMMARY_MONTHLY_CHECK_PENDING' for item in scoped):
        facts.update(status='PENDING', reason='EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE')
    elif not facts and scoped and run.status == 'SUCCEEDED' and JobBatch.objects.filter(
            run=run, batch_key='official-product-summary-daily', checkpoint__source='EID_PRODUCT_SUMMARIES').exists():
        facts.update(status='UNCHANGED', reason='FUND_GROUP_NO_FEE_ATTEMPT')
    return facts


def _return_state(group, run, shares, at):
    from pam.market.fund_return_collection import target_periods
    from pam.market.fund_return_models import FundReturnComparison, FundReturnResult

    from pam.market.fund_return_contracts import period_bounds

    ticker = INDEX_TICKERS[group]
    periods = target_periods(run.scheduled_slot)
    endpoints = {period_bounds(period)[key] for period in periods for key in ('base', 'end')}
    identities = {item['parent_code'] for item in shares.values()} | {ticker} | endpoints
    # Domestic parser receipts name the exact parent. US providers are
    # benchmark-specific. Regulator fetch digests without identity stay shared.
    root = Q(attempt__request_key__regex=r'^eid\.csrc\.gov\.cn/parse/(' + '|'.join(sorted(identities)) + ')/')
    provider = r'^(workplace\.vanguard\.com|personal1\.vanguard\.com)/' if group == 'SP500' else r'^(www\.invesco\.com|dng-api\.invesco\.com)/'
    fx = Q(attempt__request_key__regex=r'^www\.safe\.gov\.cn/parse/(' + '|'.join(sorted(endpoints)) + ')/')
    provider_keys = Q(attempt__request_key__regex=provider + r'((?!parse/)|parse/' + ticker + '/)')
    results = list(FundReturnResult.objects.filter(root | fx | provider_keys,
        attempt__slot_at=run.scheduled_slot, completed_at__lte=at).order_by('-completed_at', '-id')
        .values('status', 'reason', 'completed_at'))
    failed = next((item for item in results if item['status'] == 'FAILED'), None)
    snapshots = FundReturnComparison.objects.filter(index=group, observed_at__lte=at).order_by('-observed_at', '-id')
    facts = [item for period in periods if (item := snapshots.filter(period=period).first())]
    day = max((item.payload['bounds']['end'] for item in facts
               if any(row['deviation_pp'] is not None for row in item.payload['rows'])), default=None)
    published = max((item.observed_at for item in facts if run.started_at <= item.observed_at <= (run.finished_at or at)),
                    default=None)
    if failed:
        return dict(status='FAILED', reason=failed['reason'], checked_at=failed['completed_at'], business_date=day)
    if not facts:
        return {}
    complete = len(facts) == len(periods) and all(row['status'] != 'PENDING' or row['reason'] == 'REPORT_PERIOD_NOT_COVERED'
        for item in facts for row in item.payload['rows'])
    checked = max(filter(None, (published, results[0]['completed_at'] if results else None)), default=None)
    if run.status != 'SUCCEEDED' or not checked:
        return dict(status='PENDING', reason='FUND_GROUP_RECEIPT_UNAVAILABLE', business_date=day, checked_at=checked)
    return dict(status=('CHANGED' if published else 'UNCHANGED') if complete else 'PENDING',
                reason=None if complete else 'FUND_GROUP_RETURN_COVERAGE_INCOMPLETE', business_date=day, checked_at=checked)


def index_rows(base, definition, run, scheduled, reports, at, fee_items, *, active_from=None):
    lane = base['lane']
    frozen = receipts = current = covered_codes = None
    if lane == 'fund-nav' and run:
        frozen = SystemSetting.objects.filter(pk='scheduled-nav-union-v1').values_list('value', flat=True).first()
        if nav_catchup_slot(run.scheduled_slot):
            demand = JobBatch.objects.filter(run=run, batch_key='scheduled-nav-demand').values_list('checkpoint', flat=True).first()
            covered_codes = (demand or {}).get('covered_codes')
    if lane == 'fund-announcements' and (active_from is None or run is not None):
        from pam.market.announcement_checks import for_run, group_state, latest
        current, receipts = for_run(run, at), latest(at)
        if active_from is not None:
            receipts = {code: receipt for code, receipt in receipts.items()
                        if receipt['checked_at'] >= active_from}
    rows = []
    groups = [(group, name + base['name'], share_scope(group)) for group, name in GROUP_NAMES.items()]
    if lane in ('fund-nav', 'fund-fees'):
        from pam.market.dividend_live_nav import OVERLAP, catalog as dividend_catalog
        from pam.market.gold_nav import new_codes, catalog as gold_catalog

        suffix = '净值补充' if lane == 'fund-nav' else '交易费率补充'
        dividend_shares = dividend_catalog()['shares']
        gold_new_codes = set(new_codes())
        groups.extend((
            ('DIVIDEND', '红利基金' + suffix, {code: dividend_shares[code] for code in OVERLAP}),
            ('GOLD', '黄金基金' + suffix, {code: item for code, item in gold_catalog()['shares'].items()
                                     if code not in gold_new_codes}),
        ))
    for group, name, shares in groups:
        codes = set(shares)
        row = {**base}
        if receipts is not None:
            row.update(group_state(group, receipts, at), round_checked=len(codes & current.keys()),
                       round_expected=len(codes))
        elif run:
            if lane == 'fund-nav':
                facts = _nav_state(run, reports.get('SOURCE01'), codes, frozen, covered_codes=covered_codes)
            elif lane == 'fund-metadata':
                facts = _receipt(reports.get('SOURCE02'), codes, run)
            elif lane == 'fund-fees':
                facts = _fee_state(run, codes, at, fee_items)
            else:
                facts = _return_state(group, run, shares, at)
            row.update(facts or dict(status='PENDING', reason='FUND_GROUP_RECEIPT_UNAVAILABLE'))
        row['today'] = _window(row, definition, scheduled, at, active_from=active_from)
        row.pop('verified_fee_month', None)
        row.update(lane=f'{lane}-{group}', name=name, groups=[group], frequency=FREQUENCIES[lane])
        if group in ('DIVIDEND', 'GOLD'):
            apply_component_skip(row, scheduled)
        rows.append(row)
    return rows


def independent_announcement_row(base, definition, run, scheduled, receipts, at, *, active_from=None):
    from pam.market.announcement_checks import for_run, group_state

    group = ANNOUNCEMENT_LANES[base['lane']]
    codes = share_scope(group)
    current = for_run(run, at)
    row = {**base, **group_state(group, receipts, at, independent=True),
           'round_checked': len(codes.keys() & current.keys()), 'round_expected': len(codes)}
    if row['status'] == 'UNKNOWN':
        if run and run.status == 'FAILED' and run.finished_at and run.finished_at <= at:
            row.update(status='FAILED', reason=run.error_category or 'TODAY_ATTEMPT_FAILED', checked_at=run.finished_at)
        elif not run and not row['checked_at']:
            row.update(status='PENDING', reason=None)
    row['today'] = day_state(row, at=at, enabled=getattr(definition, 'enabled', None),
                             start_at=getattr(definition, 'start_at', None), run=scheduled, active_from=active_from)
    apply_component_skip(row, scheduled)
    row.update(lane=f'fund-announcements-{group}', name=GROUP_NAMES[group] + base['name'],
               groups=[group], frequency='DAILY')
    return row


def additional_notice_rows(base, definition, run, scheduled, at, *, active_from=None, groups=None, dedicated=False):
    from pam.market.purchase_monitor_collection import (
        ACTIVATION_KEY, ALREADY_COMPLETE, CHECK_BATCH_PREFIX, ROUND_BATCH, SHANGHAI, checks_state,
    )
    from pam.market.purchase_monitor_scope import universe
    from pam.market.purchase_monitor_store import latest_notices, latest_overrides

    if active_from is None and not SystemSetting.objects.filter(pk=ACTIVATION_KEY, value=True).exists():
        return []
    universe_by_parent = universe()
    groups = groups if groups is not None else ROLLING_ANNOUNCEMENT_LANES.keys()
    included = {parent for parent, entry in universe_by_parent.items() if entry['pool'] in groups}
    has_receipts = active_from is None or run is not None or dedicated
    overrides = latest_overrides(included, at=at) if has_receipts else {}
    checks = checks_state(overrides=overrides) if has_receipts else {}
    local_day = at.astimezone(SHANGHAI).date().isoformat()
    pending, source_dates, changed = set(), {}, set()
    for parent, document, payload, observed in latest_notices(included if has_receipts else (), at=at, since=active_from):
        day = payload['source_date']
        if document in overrides.get(parent, {}) or day > local_day:
            continue
        if payload['disposition'] == 'PENDING':
            pending.add(parent)
        elif payload['disposition'] == 'PARSED':
            source_dates[parent] = max(day, source_dates.get(parent, day))
            if run and run.started_at <= observed <= (run.finished_at or at):
                changed.add(parent)
    for parent, documents in overrides.items():
        for override in documents.values():
            day = override.published_on.isoformat()
            if override.disposition == 'APPLICABLE' and day <= local_day:
                source_dates[parent] = max(day, source_dates.get(parent, day))
    # First attempts have no suffix. Later attempts sort by zero-padded attempt number.
    batches = (JobBatch.objects.filter(run=run, batch_key__startswith=CHECK_BATCH_PREFIX,
        committed_at__lte=at).order_by('batch_key').values_list('batch_key', 'checkpoint') if run else ())
    latest = {key.removeprefix(CHECK_BATCH_PREFIX).partition(':')[0]: fact for key, fact in batches}
    completed = {parent for parent, fact in latest.items()
                 if fact.get('status') in ('CHECKED', 'CHECKED_WITH_PENDING_DOCUMENTS')}
    current_round = dedicated and run and run.scheduled_slot.astimezone(SHANGHAI).date().isoformat() == local_day
    round_receipt = (JobBatch.objects.filter(Q(batch_key=ROUND_BATCH) | Q(batch_key__startswith=ROUND_BATCH + ':'),
                     run=run, committed_at__lte=at).order_by('-batch_key')
                     .values_list('checkpoint', flat=True).first() if current_round else None) or {}
    rows = []
    for group, lane, name in (('DIVIDEND', 'dividend-announcements', '红利基金'),
                               ('GOLD', 'gold-announcements', '黄金基金')):
        if group not in groups:
            continue
        parents = {parent: entry['shares'] for parent, entry in universe_by_parent.items() if entry['pool'] == group}
        facts = []
        for parent in parents:
            fact = checks.get(parent, {})
            value = fact.get('attempt_at') or fact.get('checked_at')
            stamp = datetime.fromisoformat(value) if value else None
            if fact and (stamp is None or stamp <= at) and (active_from is None or stamp and stamp >= active_from):
                facts.append((fact, stamp))
        failed, failed_at = max(((fact, stamp) for fact, stamp in facts if fact['status'] == 'CHECK_FAILED'),
            key=lambda x: x[1] or datetime.min.replace(tzinfo=at.tzinfo), default=(None, None))
        unresolved = any(fact['status'] == 'CHECKED_WITH_PENDING_DOCUMENTS' for fact, _ in facts) or bool(pending & parents.keys())
        reviewed = any(fact['status'] in ('CHECKED', 'CHECKED_WITH_PENDING_DOCUMENTS') for fact, _ in facts)
        reason = (failed['reason'] if failed else
                  'PURCHASE_MONITOR_DOCUMENTS_PENDING' if unresolved else
                  'PURCHASE_MONITOR_NOT_YET_CHECKED' if not facts else
                  'PURCHASE_MONITOR_IN_PROGRESS' if not reviewed else None)
        status = ('FAILED' if failed else 'PENDING' if reason else 'CHANGED' if changed & parents.keys() else 'UNCHANGED')
        row = {**base, 'status': status,
               'reason': reason, 'checked_at': failed_at if failed else max((stamp for _, stamp in facts if stamp), default=None),
               'business_date': max((source_dates[parent] for parent in parents.keys() & source_dates.keys()), default=None),
               'round_checked': sum(len(shares) for parent, shares in parents.items() if parent in completed),
               'round_expected': sum(map(len, parents.values()))}
        if dedicated:
            today_checks = {parent: fact for parent in parents if (fact := checks.get(parent))
                            and (stamp := fact.get('attempt_at') or fact.get('checked_at'))
                            and datetime.fromisoformat(stamp) <= at
                            and (fact.get('attempt_on') == local_day or fact.get('reviewed_on') == local_day)}
            checked = {parent for parent, fact in today_checks.items() if fact.get('reviewed_on') == local_day}
            succeeded = {parent for parent in checked if today_checks[parent]['status'] == 'CHECKED'
                         and parent not in pending}
            failed_items = []
            for parent, fact in today_checks.items():
                if fact['status'] == 'CHECK_FAILED':
                    detail = fact['reason']
                elif (fact['status'] == 'CHECKED_WITH_PENDING_DOCUMENTS'
                      or fact.get('pending_documents') or parent in pending):
                    detail = next((item['reason'] for item in fact.get('pending_documents', {}).values()),
                                  'PURCHASE_MONITOR_DOCUMENTS_PENDING')
                else:
                    continue
                failed_items.extend(dict(code=code, reason=detail, checked_at=fact.get('attempt_at'))
                                    for code in sorted(parents[parent]))
            if round_receipt.get('reason') and (round_receipt['reason'] != 'PURCHASE_MONITOR_DOCUMENTS_PENDING'
                                                or len(succeeded) < len(parents)):
                reason = round_receipt['reason']
            elif len(succeeded) == len(parents):
                reason = None
            elif failed_items:
                reason = failed_items[0]['reason']
            else:
                reason = 'PURCHASE_MONITOR_IN_PROGRESS' if today_checks else 'PURCHASE_MONITOR_NOT_YET_CHECKED'
            status = ('CHANGED' if changed & parents.keys() else 'UNCHANGED') if len(succeeded) == len(parents) else (
                'PARTIAL' if failed_items and succeeded else 'FAILED' if failed_items else 'PENDING')
            if current_round and run.status == 'FAILED':
                status = 'PARTIAL' if succeeded else 'FAILED'
                reason = run.error_category or 'TODAY_ATTEMPT_FAILED'
            row.update(status=status, reason=reason,
                       parents_checked=len(checked), parents_expected=len(parents),
                       **({'round_requests': round_receipt['requests']} if 'requests' in round_receipt else {}),
                       succeeded_count=sum(len(parents[parent]) for parent in succeeded),
                       failed_count=len(failed_items), failed_items=failed_items)
        row['today'] = _window(row, definition, scheduled, at, active_from=active_from)
        if dedicated and run and run.status == 'SUCCEEDED' and run.scheduled_slot == row['today']['window_start']:
            if row['reason'] == ALREADY_COMPLETE:
                row['today'].update(status='NOT_DUE', reason=ALREADY_COMPLETE)
            elif row['reason'] == 'PURCHASE_MONITOR_IN_PROGRESS':
                row['today'].update(status='COMPLETED', reason=row['reason'])
        row.update(lane=lane, name=name + base['name'], groups=[group], frequency='DAILY')
        rows.append(row)
    return rows
