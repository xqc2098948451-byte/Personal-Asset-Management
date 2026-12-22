"""Share-level SOURCE04 receipts from the fenced collection run."""
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from .fund_return_contracts import share_scope

SHANGHAI = ZoneInfo('Asia/Shanghai')
PREFIX = 'announcement-check:'


def group_parents(group):
    return {item['parent_code'] for item in share_scope(group).values()}


def due_parents(group, at):
    from pam.jobs.collection_schedule import ANNOUNCEMENT_EXPANSION_DATE, ANNOUNCEMENT_GROUP_LANES, announcement_times

    shares = share_scope(group)
    receipts = latest(at, group=group)
    local = at.astimezone(SHANGHAI)
    # A successful morning check must not suppress the final dedicated review.
    since = local.replace(hour=0, minute=0, second=0, microsecond=0)
    if local.date() >= ANNOUNCEMENT_EXPANSION_DATE:
        last = announcement_times(ANNOUNCEMENT_GROUP_LANES[group], local.date())[-1]
        if local.time() >= last:
            since = datetime.combine(local.date(), last, SHANGHAI)
    return {item['parent_code'] for code, item in shares.items()
            if code not in receipts or not since <= receipts[code]['checked_at'] <= at
            or receipts[code]['result'] == 'FAILED'}


def record_parent(context, parent, items, baseline, disclosures, day, checked_at):
    from pam.jobs.scheduler import BatchResult, commit_batch
    from .fund_disclosure_store import disclosure_index, select_current_channels

    indexed = disclosure_index(disclosures, day)
    shares = {}
    for item in items:
        code = item['code']
        channels = (select_current_channels(code, on_date=day, baseline=baseline[code], indexed=indexed)
                    if item['evidence_refs'] and item['status'] != 'FAILED' else {})
        fact = channels.get('direct') or {}
        shares[code] = dict(channels={channel: {'state': (channels.get(key) or {}).get('status')}
                                      for channel, key in (('MANAGER_OWN_DIRECT', 'direct'), ('OTHER', 'agent'))},
                            result=item['status'], date=fact.get('source_date'),
                            identity=fact.get('disclosure_identity'), state=fact.get('status'),
                            reason=item['reason'] if item['status'] == 'FAILED' else None)
    commit_batch(context, PREFIX+parent, {'shares':shares, 'checked_at':checked_at.isoformat()}, BatchResult)


def for_run(run, at):
    from pam.jobs.models import JobBatch
    if run is None:
        return {}
    receipts = {}
    for checkpoint in JobBatch.objects.filter(run=run, batch_key__startswith=PREFIX,
            committed_at__lte=at).values_list('checkpoint',flat=True):
        stamp = datetime.fromisoformat(checkpoint['checked_at'])
        receipts.update({code: {**item, 'checked_at': stamp} for code,item in checkpoint['shares'].items()})
    return receipts


def latest(at, *, code=None, group=None):
    """An unattempted parent retains its last check. A new failure replaces it."""
    from pam.jobs.models import JobBatch
    from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_JOBS

    expected = share_scope(group) if code is None else {code}
    receipts = {}
    batches = JobBatch.objects.all()
    if code is not None:
        batches = batches.filter(checkpoint__shares__has_key=code)
    history = batches.filter(run__definition__job_key__in=('purchase-constraint-refresh', *ANNOUNCEMENT_GROUP_JOBS),
        batch_key__startswith=PREFIX, committed_at__lte=at,run__scheduled_slot__lte=at).order_by(
        '-run__scheduled_slot','-committed_at','-id').values_list('checkpoint',flat=True)
    for checkpoint in history.iterator(chunk_size=64):
        stamp = datetime.fromisoformat(checkpoint['checked_at'])
        for share,item in checkpoint['shares'].items():
            if share in expected and share not in receipts:
                receipts[share] = {**item,'checked_at':stamp}
        if len(receipts)==len(expected):
            break
    return receipts


def fresh(item, at):
    checked = item['checked_at']
    return checked <= at and checked.astimezone(SHANGHAI).date() == at.astimezone(SHANGHAI).date()


def usable(receipts, code, identity, at):
    item = receipts.get(code)
    return bool(item and identity and fresh(item, at) and item['state'] == 'OPEN'
                and item['identity'] == identity and item['result'] in ('PUBLISHED','UNCHANGED_RECONFIRMED'))


def _assessment_constraints(owner_id, day, at):
    from pam.calculation.models import CurrentAssessment
    selected = CurrentAssessment.objects.filter(owner_id=owner_id, assessment__run__valuation_date=day,
        assessment__run__valuation_at__lte=at).values_list(
        'assessment__rebalance',flat=True).first()
    return selected['execution_constraints'] if selected else ()


def require_simulation(owner_id,plan,day,at):
    from pam.accounts.errors import ConfirmationError
    from pam.jobs import weekly_fund_policy as weekly
    from pam.jobs.cash_simulation import permission_reason
    from pam.jobs.models import SystemSetting
    code = plan.plan.fund.fund_code
    reason = 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    row = SystemSetting.objects.filter(pk=weekly.KEY).values_list('version','value').first()
    if row is not None or weekly.enabled():
        if row is None or row[0] != 1:
            raise ConfirmationError(reason, 409)
        manifest = row[1]
        try:
            start = datetime.fromisoformat(manifest['effective_from_utc'])
            valid = manifest == weekly.expected_manifest(manifest['effective_from_utc'])
        except (KeyError, TypeError, ValueError):
            valid = False
        if not valid or weekly.enabled() and manifest != weekly._value:
            raise ConfirmationError(reason, 409)
        if at >= start and day != at.astimezone(SHANGHAI).date():
            raise ConfirmationError(reason, 409)
    if weekly.suspended() or SystemSetting.objects.filter(pk=weekly.STOP_KEY).exists():
        raise ConfirmationError(reason, 409)

    cutoff = min(at, datetime.combine(day, time.max, SHANGHAI).astimezone(timezone.utc))
    constraints = [item for item in _assessment_constraints(owner_id, day, cutoff) if item['code'] == code]
    if not constraints:
        raise ConfirmationError(reason, 409)
    receipts = latest(cutoff, code=code)
    for constraint in constraints:
        refusal = permission_reason({'purchase_terms': plan.purchase_terms}, constraint)
        if refusal or not usable(receipts, code, constraint.get('identity'), cutoff):
            raise ConfirmationError(refusal or reason, 409)


def group_state(group, receipts, at, *, independent=False):
    codes = share_scope(group)
    items = [receipts[code] for code in codes if code in receipts]
    checked = max((item['checked_at'] for item in items), default=None)
    day = max((item['date'] for item in items if item['date']), default=None)
    if independent:
        current = {code: receipts[code] for code in codes if code in receipts and fresh(receipts[code], at)}
        failures = [dict(code=code, reason=item['reason'], checked_at=item['checked_at'].isoformat())
                    for code, item in sorted(current.items()) if item['result'] == 'FAILED']
        succeeded = len(current) - len(failures)
        if failures:
            status = 'PARTIAL' if succeeded else 'FAILED'
            reason = max(failures, key=lambda item: item['checked_at'])['reason']
        elif len(current) == len(codes):
            status = 'CHANGED' if any(item['result'] == 'PUBLISHED' for item in current.values()) else 'UNCHANGED'
            reason = None
        elif succeeded:
            status, reason = 'PARTIAL', 'ANNOUNCEMENT_CHECK_INCOMPLETE'
        else:
            status = 'UNKNOWN'
            reason = 'ANNOUNCEMENT_CHECK_EXPIRED' if items else 'ANNOUNCEMENT_CHECK_UNAVAILABLE'
        return dict(status=status, reason=reason, business_date=day, checked_at=checked, failed_items=failures,
                    succeeded_count=succeeded, failed_count=len(failures))
    status, reason = 'UNKNOWN', 'ANNOUNCEMENT_CHECK_UNAVAILABLE'
    failures = [item for item in items if item['result'] == 'FAILED']
    if failures:
        status, reason = 'FAILED', max(failures,key=lambda item:item['checked_at'])['reason']
    elif items and len(items) == len(codes):
        if not all(fresh(item,at) for item in items):
            reason = 'ANNOUNCEMENT_CHECK_EXPIRED'
        elif all(item['identity'] and item['state'] not in ('UNKNOWN', None) for item in items):
            status = 'CHANGED' if any(item['result'] == 'PUBLISHED' for item in items) else 'UNCHANGED'
            reason = None
    return dict(status=status,reason=reason,business_date=day,checked_at=checked)
