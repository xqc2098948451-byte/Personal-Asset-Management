"""Local/operator entry point, never registers or enables a collection job."""
import json
import time

from django.core.management.base import BaseCommand, CommandError
from pam.api.display_snapshots import enabled
from pam.api.display_snapshot_worker import refresh_round


class Command(BaseCommand):
    help = 'Build persisted display snapshots once, or loop under an external supervisor.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--interval', type=int, default=10)
        parser.add_argument('--scope', choices=('PUBLIC', 'ACCOUNT', 'SYSTEM'), action='append')

    def handle(self, *args, **options):
        if not enabled():
            raise CommandError('DISPLAY_SNAPSHOTS_DISABLED')
        if not 5 <= options['interval'] <= 60:
            raise CommandError('DISPLAY_INTERVAL_INVALID')
        if options['loop'] and (not options['scope'] or len(set(options['scope'])) != 1):
            raise CommandError('DISPLAY_LOOP_REQUIRES_ONE_SCOPE')
        while True:
            self.stdout.write(json.dumps(refresh_round(scopes=options['scope']), sort_keys=True))
            if not options['loop']:
                return
            time.sleep(options['interval'])
