"""One bounded worker iteration. No remote operations during API or assessment reads."""
import json

from django.core.management.base import BaseCommand, CommandError

from pam.core.email_alerts import deliver_due
from pam.jobs.capital_services import fmsa_configured
from pam.market.fmsa_sync import sync_fmsa


class Command(BaseCommand):
    help = 'Deliver pending alerts, optionally refresh the FMSA snapshot first.'

    def add_arguments(self, parser):
        parser.add_argument('--sync-fmsa', action='store_true')
        parser.add_argument('--auto-sync-fmsa', action='store_true')

    def handle(self, *args, **options):
        sync = options['sync_fmsa'] or (options['auto_sync_fmsa'] and fmsa_configured())
        failed = sync and sync_fmsa() is None
        stats = deliver_due()
        self.stdout.write(json.dumps(dict(email_alerts=stats,
            fmsa_sync='FAILED' if failed else 'OK' if sync else 'SKIPPED')))
        errors = []
        if failed:
            errors.append('FMSA_REFRESH_FAILED')
        if stats['failed']:
            errors.append('EMAIL_DELIVERY_FAILED')
        if errors:
            raise CommandError(', '.join(errors))
