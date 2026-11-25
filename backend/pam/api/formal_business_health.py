"""Global counts for operations. No account identifiers or financial values leave the database."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, F, Subquery
from django.utils import timezone

from pam.calculation.models import CurrentAssessment, Finding
from pam.history.models import MonthlySnapshot
from pam.jobs.models import JobDefinition
from pam.managed_accounts.models import ManagedAccount


RULES = ('bond_duration', 'bond_ytm', 'purchase_execution')
MIN_GROUP = 3


def _shareable_count(count, total):
    if count is None or total < 2 * MIN_GROUP:
        return None
    if count == 0 or (count >= MIN_GROUP and total - count >= MIN_GROUP):
        return count
    return None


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
        eligible = cohort.count()
        missing = cohort.exclude(user_id__in=Subquery(covered.values('owner_id'))).count()
    assessed = latest.count()
    return dict(accounts=accounts.count(), assessed=assessed,
                **{rule: _shareable_count(risk.get(rule, 0), assessed) for rule in RULES},
                snapshot_period=month_end.isoformat()[:7], snapshot_due=due,
                snapshot_missing=_shareable_count(missing, eligible))
