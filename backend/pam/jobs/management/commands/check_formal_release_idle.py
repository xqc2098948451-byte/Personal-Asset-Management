"""Check whether a formal scheduler restart would interrupt market collection."""

import subprocess
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError

from pam.core.transactions import read_transaction
from pam.core.values import utc_now
from pam.jobs.formal_collection_scope import SUPPORTED_JOBS
from pam.jobs.models import JobDefinition, JobRun
from pam.market.formal_reference_schedule import deployment_binding


class Command(BaseCommand):
    help = 'Check that formal market collection is idle before restarting the scheduler.'

    def handle(self, *args, **options):
        try:
            deployment_binding()
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        at = utc_now()
        with read_transaction():
            if JobRun.objects.filter(definition__job_key__in=SUPPORTED_JOBS, status='RUNNING').exists():
                raise CommandError('FORMAL_RELEASE_COLLECTION_RUNNING')
            if JobDefinition.objects.filter(job_key__in=SUPPORTED_JOBS, enabled=True,
                    next_slot__lte=at + timedelta(seconds=90)).exists():
                raise CommandError('FORMAL_RELEASE_COLLECTION_DUE_SOON')

        try:
            active_units = subprocess.check_output([
                'systemctl', '--user', 'list-units', '--no-pager', '--no-legend', '--plain', '--full',
                '--type=service', '--state=active,activating,deactivating',
                'pam-formal-collection-*.service', 'pam-formal-intraday-reference.service',
            ], text=True, timeout=5)
        except (OSError, subprocess.SubprocessError) as exc:
            raise CommandError('FORMAL_RELEASE_COLLECTION_UNIT_CHECK_FAILED') from exc
        if active_units.strip():
            raise CommandError('FORMAL_RELEASE_COLLECTION_UNIT_ACTIVE')
