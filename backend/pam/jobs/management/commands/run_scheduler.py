"""Explicit independent entry point; web app startup never calls this command."""

from django.core.management.base import BaseCommand, CommandError

from pam.jobs.lease import LeaseUnavailable
from pam.jobs.scheduler import SchedulerRuntime


class Command(BaseCommand):
    help = "Run the independent scheduler foundation (no collectors registered by WU-019)."
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--log-path", help="Private operational log path, outside the web root.")
        parser.add_argument('--trial-profile', help='Exact private config/trial-profile.json; no implicit activation.')

    def handle(self, *args, **options):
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
        else:
            runtime = SchedulerRuntime(log_path=options["log_path"])
        try:
            runtime.run()
        except LeaseUnavailable:
            raise CommandError("Another scheduler owns the process lock or database lease.") from None
        except KeyboardInterrupt:
            self.stdout.write("Scheduler stopped.")
        finally:
            runtime.close()
