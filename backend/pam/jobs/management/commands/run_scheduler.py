"""Explicit independent entry point; web app startup never calls this command."""

from django.core.management.base import BaseCommand, CommandError

from pam.jobs.lease import LeaseUnavailable
from pam.jobs.scheduler import SchedulerRuntime


class Command(BaseCommand):
    help = "Run the independent scheduler foundation (no collectors registered by WU-019)."
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--log-path", help="Private operational log path, outside the web root.")

    def handle(self, *args, **options):
        runtime = SchedulerRuntime(log_path=options["log_path"])
        try:
            runtime.run()
        except LeaseUnavailable:
            raise CommandError("Another scheduler owns the process lock or database lease.") from None
        except KeyboardInterrupt:
            self.stdout.write("Scheduler stopped.")
        finally:
            runtime.close()
