"""Explicit native preparation; imports and application startup never activate jobs."""
from datetime import datetime
import json
import os
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.core.values import require_utc


class Command(BaseCommand):
    help='Prepare the authorized official EID daily product-summary job without running it.'

    def add_arguments(self,parser):
        parser.add_argument('--scope-manifest')
        parser.add_argument('--start-at')

    def handle(self,*args,**options):
        from pam.market import fund_product_summary_scope as scope
        from pam.jobs.models import JobDefinition, SchedulerLease, SystemSetting
        from pam.jobs.lease import ProcessLock
        if not scope.enabled():
            path=Path(options['scope_manifest']) if options['scope_manifest'] else Path(os.environ.get('PAM_CONFIG_ROOT',''))/(scope.SETTING_KEY+'.json')
            try:
                if path.is_symlink() or not path.is_file():raise ValueError('Explicit reviewed scope manifest required.')
                scope.install_scope(json.loads(path.read_bytes()))
            except (OSError,ValueError,TypeError) as exc:raise CommandError(str(exc)) from None
        try:
            start=datetime.fromisoformat(options['start_at']) if options['start_at'] else scope.next_start(timezone.now())
            require_utc(start)
            fields=scope.job_fields()
            def prepare():
                if SchedulerLease.objects.filter(expires_at__gt=timezone.now()).exists():
                    raise ValueError('An active scheduler lease blocks job preparation.')
                setting=SystemSetting.objects.filter(pk=scope.SETTING_KEY).first()
                if setting is None:SystemSetting.objects.create(key=scope.SETTING_KEY,version=1,value=scope.expected_manifest())
                scope.require_live_setting()
                row=JobDefinition.objects.filter(job_key=scope.JOB_KEY).first()
                if row is None:row=JobDefinition.objects.create(job_key=scope.JOB_KEY,start_at=start,**fields)
                elif options['start_at'] and row.start_at != start:raise ValueError('Existing daily job anchor differs.')
                scope.validate_job(row)
                return row
            with ProcessLock.for_database(Path(connection.settings_dict['NAME'])):
                row=run_short_write(prepare)
        except (OSError,ValueError,TypeError) as exc:raise CommandError(str(exc)) from None
        self.stdout.write(f'Official EID daily job prepared: {row.job_key}; no collection executed.')
