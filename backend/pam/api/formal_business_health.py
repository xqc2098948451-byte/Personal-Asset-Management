"""Global counts for operations. No account identifiers or financial values leave the database."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.utils import timezone

from pam.authentication.models import LoginAttempt
from pam.calculation.models import CurrentAssessment, Finding
from pam.history.models import DailyAssetSnapshot, MonthlySnapshot
from pam.jobs.models import JobDefinition
from pam.managed_accounts.models import ManagedAccount, ManagedAccountEvent


RULES = ('bond_duration', 'bond_ytm', 'purchase_execution')
MIN_GROUP = 3


def _shareable_count(count, total):
    if count is None or total < 2 * MIN_GROUP:
        return None
    if count == 0 or (count >= MIN_GROUP and total - count >= MIN_GROUP):
        return count
    return None


def _daily_snapshot(latest):
    # Publication and formal-account-refresh both write the valuation's date.
    # An unchanged valuation does not create an obligation for a new date.
    covered = DailyAssetSnapshot.objects.filter(owner_id=OuterRef('owner_id'),
        business_date=OuterRef('assessment__run__valuation_date'))
    counts = latest.aggregate(total=Count('pk'), missing=Count('pk', filter=~Exists(covered)))
    missing = _shareable_count(counts['missing'], counts['total'])
    if missing is None:
        status = 'UNKNOWN'
        reason = 'NO_CURRENT_ASSESSMENT' if counts['total'] == 0 else 'PRIVACY_THRESHOLD'
    else:
        status, reason = ('HEALTHY', None) if missing == 0 else ('PARTIAL', 'DAILY_SNAPSHOT_MISSING')
    return counts['total'], dict(status=status, reason=reason, missing=missing)


def read_security_audit(*, at):
    recent = ManagedAccountEvent.objects.filter(account_id=OuterRef('pk'),
        created_at__gte=at - timedelta(hours=24), created_at__lte=at)
    accounts = ManagedAccount.objects.aggregate(total=Count('pk'),
        pending=Count('pk', filter=Q(state=ManagedAccount.PENDING)),
        disabled=Count('pk', filter=Q(state=ManagedAccount.DISABLED)),
        changed=Count('pk', filter=Exists(recent)))
    buckets = {row['dimension']: row for row in LoginAttempt.objects.filter(dimension__in=('account', 'ip'))
        .values('dimension').annotate(total=Count('pk'), cooling_down=Count('pk', filter=Q(cooldown_until__gt=at)))}

    def cooldowns(dimension):
        row = buckets.get(dimension)
        return _shareable_count(row['cooling_down'], row['total']) if row else None

    return dict(pending_accounts=_shareable_count(accounts['pending'], accounts['total']),
        disabled_accounts=_shareable_count(accounts['disabled'], accounts['total']),
        accounts_changed_24h=_shareable_count(accounts['changed'], accounts['total']),
        account_cooldowns=cooldowns('account'), ip_cooldowns=cooldowns('ip'))


def read_formal_business(*, at=None):
    at = at or timezone.now()
    accounts = ManagedAccount.objects.filter(role=ManagedAccount.INVESTOR, state=ManagedAccount.ACTIVE,
                                             user__is_active=True)
    owners = Subquery(accounts.values('user_id'))
    latest = CurrentAssessment.objects.filter(owner_id__in=owners, assessment__run__owner_id=F('owner_id'))
    findings = Finding.objects.filter(assessment_id__in=Subquery(latest.values('assessment_id')),
        lifecycle='CURRENT', status='NOT_EVALUATED', rule_id__in=RULES).values('rule_id').annotate(
            affected=Count('assessment_id', distinct=True))
    risk = {row['rule_id']: row['affected'] for row in findings}

    zone = ZoneInfo('Asia/Shanghai')
    month_start = at.astimezone(zone).date().replace(day=1)
    month_end = month_start - timedelta(days=1)
    # Only report missing snapshots after a formally enabled snapshot job has
    # actually published a run for that month.
    due = JobDefinition.objects.filter(job_key='monthly-snapshot', enabled=True,
                                      last_success_data_date__gte=month_end).exists()
    missing, eligible = None, 0
    if due:
        covered = MonthlySnapshot.objects.filter(owner_id__in=owners, period_end=month_end, coverage_status='COMPLETE')
        before = datetime.combine(month_start, time.min, tzinfo=zone)
        cohort = accounts.filter(activated_at__lt=before)
        counts = cohort.aggregate(total=Count('pk'), missing=Count('pk', filter=~Exists(
            covered.filter(owner_id=OuterRef('user_id')))))
        eligible, missing = counts['total'], counts['missing']
    assessed, daily_snapshot = _daily_snapshot(latest)
    return dict(accounts=accounts.count(), assessed=assessed,
                **{rule: _shareable_count(risk.get(rule, 0), assessed) for rule in RULES},
                snapshot_period=month_end.isoformat()[:7], snapshot_due=due,
                snapshot_missing=_shareable_count(missing, eligible), daily_snapshot=daily_snapshot)
