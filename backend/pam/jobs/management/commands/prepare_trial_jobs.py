"""Operator-only exact trial registration; process startup has no activation side effect."""
import os
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    help = 'Prepare the two admitted synthetic trial jobs; explicit --activate advances their version.'

    def add_arguments(self, parser):
        parser.add_argument('--trial-profile', required=True)
        parser.add_argument('--activate', action='store_true')

    def handle(self, *args, **options):
        from pam.config.trial_profile import load_trial_profile, assert_trial_operation_allowed
        from pam.jobs.lease import ProcessLock
        from pam.jobs.models import JobDefinition, SchedulerLease, SystemSetting
        from pam.jobs.scheduler import set_setting
        from pam.jobs.trial_runtime import configure_trial_jobs
        config = Path(os.environ.get('PAM_CONFIG_ROOT', ''))
        path = Path(options['trial_profile'])
        if not path.is_absolute() or path != config / 'trial-profile.json':
            raise CommandError('Exact configured private trial profile required.')
        profile = load_trial_profile(config, config.parent)
        if getattr(profile, 'schema_version', 1) == 2:
            raise CommandError('V2 must carry existing jobs without registration or activation.')
        assert_trial_operation_allowed(profile, operation='start')
        with ProcessLock.for_database(profile.db_path):
            if SchedulerLease.objects.filter(expires_at__gt=timezone.now()).exists():
                raise CommandError('An active scheduler lease blocks operator preparation.')
            setting = SystemSetting.objects.filter(pk='trial-runtime').first()
            expected = {'scope_sha256':profile.scope_sha256}
            if setting is None:
                set_setting('trial-runtime', expected)
            elif setting.version != 1 or setting.value != expected:
                raise CommandError('Existing trial runtime setting differs.')
            starts = set(JobDefinition.objects.filter(job_key__in=[j['key'] for j in profile.jobs])
                .values_list('start_at', flat=True))
            if len(starts) > 1:
                raise CommandError('Trial job start bindings differ.')
            start = next(iter(starts)) if starts else timezone.now()
            configure_trial_jobs(profile, start_at=start, activate=options['activate'])
        self.stdout.write('Trial jobs activated with version CAS.' if options['activate'] else 'Trial jobs prepared disabled.')
