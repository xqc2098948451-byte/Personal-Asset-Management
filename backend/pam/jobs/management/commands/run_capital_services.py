"""One bounded worker iteration. No remote operations during API or assessment reads."""
from django.core.management.base import BaseCommand, CommandError

from pam.core.email_alerts import deliver_due
from pam.market.fmsa_sync import sync_fmsa


class Command(BaseCommand):
    help = 'Deliver pending alerts, optionally refresh the FMSA snapshot first.'

    def add_arguments(self, parser):
        parser.add_argument('--sync-fmsa', action='store_true')

    def handle(self, *args, **options):
        failed = options['sync_fmsa'] and sync_fmsa() is None
        self.stdout.write(f'Alert deliveries: {deliver_due()}')
        if failed:
            raise CommandError('FMSA_REFRESH_FAILED')
