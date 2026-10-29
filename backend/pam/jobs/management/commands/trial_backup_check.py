"""Bounded local-only check; does not migrate, prune, or start a scheduler."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from pam.backup.trial import TrialBackupError, run_trial_backup_check
from pam.config.trial_profile import load_trial_profile


class Command(BaseCommand):
    help = 'Create a synthetic LOCAL_ONLY encrypted trial backup; optionally restore with a separate test identity.'
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument('--trial-profile', required=True)
        parser.add_argument('--identity-path')
        parser.add_argument('--verify-existing', action='store_true')

    def handle(self, *args, **options):
        try:
            path = Path(options['trial_profile'])
            if not path.is_absolute() or path.name != 'trial-profile.json' or path.parent.name != 'config' or '..' in path.parts:
                raise ValueError('Canonical trial profile required.')
            profile = load_trial_profile(path.parent, path.parent.parent)
            report = run_trial_backup_check(profile, identity_path=options['identity_path'],
                verify_existing=options['verify_existing'])
        except Exception as exc:
            category = exc.category if isinstance(exc, TrialBackupError) else 'TRIAL_PROFILE_REJECTED'
            self.stderr.write(json.dumps(dict(schema_version=1, kind='PAMTrialBackupCheckFailure',
                status='FAILED', category=category, copy_scope='LOCAL_ONLY',
                failure_domain='NO_INDEPENDENT_FAILURE_DOMAIN', formal_gate5='BLOCKED_INDEPENDENT_COPY'), sort_keys=True))
            raise CommandError('TRIAL_BACKUP_CHECK_FAILED') from None
        self.stdout.write(json.dumps(report, sort_keys=True))
