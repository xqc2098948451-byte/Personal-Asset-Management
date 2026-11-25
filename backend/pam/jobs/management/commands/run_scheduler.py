"""Explicit independent entry point; web app startup never calls this command."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from pam.jobs.lease import LeaseUnavailable
from pam.jobs.scheduler import SchedulerRuntime


class Command(BaseCommand):
    help = 'Run the independent scheduler with an explicitly selected runtime.'
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--log-path", help="Private operational log path, outside the web root.")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--trial-profile', help='Exact private config/trial-profile.json; no implicit activation.')
        mode.add_argument('--managed-accounts', action='store_true', help='Run formal account jobs without live collection.')
        parser.add_argument('--once', action='store_true', help='Run one due formal account batch and exit.')

    def handle(self, *args, **options):
        if options['once'] and not options['managed_accounts']:
            raise CommandError('FORMAL_ACCOUNT_MODE_REQUIRED')
        if getattr(settings, 'PAM_MANAGED_ACCOUNTS', False) is True and not options['managed_accounts']:
            raise CommandError('FORMAL_ACCOUNT_RUNTIME_REQUIRED')
        if options.get('trial_profile'):
            import os
            from pathlib import Path
            from pam.config.trial_profile import load_trial_profile
            from pam.jobs.trial_runtime import TrialSchedulerRuntime, build_trial_handlers
            path = Path(options['trial_profile'])
            config_root = Path(os.environ.get('PAM_CONFIG_ROOT', ''))
            if not path.is_absolute() or path != config_root / 'trial-profile.json':
                raise CommandError('Exact configured private trial profile path required.')
            profile = load_trial_profile(config_root, config_root.parent)
            runtime = TrialSchedulerRuntime(profile, handlers=build_trial_handlers(profile), log_path=options['log_path'])
        elif options['managed_accounts']:
            from pam.authentication import managed_accounts
            from pam.jobs.formal_runtime import FormalSchedulerRuntime
            if not managed_accounts.enabled():
                raise CommandError('FORMAL_ACCOUNT_MODE_REQUIRED')
            runtime = FormalSchedulerRuntime(log_path=options['log_path'])
        else:
            runtime = SchedulerRuntime(log_path=options["log_path"])
        try:
            if options['once']:
                runtime.run(once=True)
            else:
                runtime.run()
        except LeaseUnavailable:
            raise CommandError("Another scheduler owns the process lock or database lease.") from None
        except KeyboardInterrupt:
            self.stdout.write("Scheduler stopped.")
        finally:
            runtime.close()
