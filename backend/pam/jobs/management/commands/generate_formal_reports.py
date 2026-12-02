"""Backfill historical originals for active formal investors."""
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from pam.authentication import managed_accounts
from pam.config.postgresql_preflight import verify_local_database
from pam.history.snapshots import period_bounds
from pam.jobs.formal_inputs import investors
from pam.jobs.health import JobFailure
from pam.jobs.snapshot import ensure_formal_reports
from pam.market.retention import OwnerRegistry


class Command(BaseCommand):
    help = 'Backfill a closed YYYY-MM period and any reports that close in that month.'

    def add_arguments(self, parser):
        parser.add_argument('--period', required=True)

    def handle(self, *args, **options):
        if (settings.SETTINGS_MODULE != 'pam.config.formal' or not managed_accounts.enabled()
                or connection.vendor != 'postgresql' or settings.PAM_MANAGED_RESTORE_DATABASE is not None
                or connection.settings_dict['NAME'].startswith('pam_formal_restore_')):
            raise CommandError('FORMAL_ACCOUNT_MODE_REQUIRED')
        at, period = timezone.now(), options['period']
        try:
            _, eligible_at = period_bounds(period)
        except (ValueError, OverflowError) as exc:
            raise CommandError('A valid YYYY-MM period is required.') from exc
        if at < eligible_at:
            raise CommandError('Formal snapshots open on next-month Beijing day 2.')
        verify_local_database(component='formal_reports')

        owners = OwnerRegistry()
        counts = {}
        for owner_id in investors().values_list('pk', flat=True).iterator():
            try:
                statuses = ensure_formal_reports(owner_id=owner_id, period=period, owners=owners, at=at)
            except JobFailure as exc:
                if exc.category != 'ACCOUNT_INACTIVE':
                    raise
                continue
            for label, status in statuses.items():
                total = counts.setdefault(label, {})
                total[status] = total.get(status, 0) + 1
        self.stdout.write(json.dumps({'period': period, 'reports': counts}, sort_keys=True))
