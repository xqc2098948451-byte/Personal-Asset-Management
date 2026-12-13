"""One bounded worker iteration. No remote operations during API or assessment reads."""
import json

from django.core.management.base import BaseCommand, CommandError

from pam.core.email_alerts import deliver_due
from pam.jobs.capital_services import fmsa_configured, refresh_failure, refresh_fmsa


class Command(BaseCommand):
    help = 'Deliver pending alerts before optional FMSA synchronization.'

    def add_arguments(self, parser):
        parser.add_argument('--sync-fmsa', action='store_true')
        parser.add_argument('--auto-sync-fmsa', action='store_true')

    def handle(self, *args, **options):
        sync = options['sync_fmsa'] or (options['auto_sync_fmsa'] and fmsa_configured())
        stats = deliver_due()
        failed = refresh_failure(refresh_fmsa) if sync else None
        self.stdout.write(json.dumps(dict(email_alerts=stats,
            fmsa_error=failed, fmsa_sync='FAILED' if failed else 'OK' if sync else 'SKIPPED')))
        errors = []
        if failed:
            errors.append('FMSA_REFRESH_FAILED')
        if stats['failed']:
            errors.append('EMAIL_DELIVERY_FAILED')
        if errors:
            raise CommandError(', '.join(errors))
