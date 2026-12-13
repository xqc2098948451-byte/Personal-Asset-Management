"""Read-only archival planning. No apply mode."""

import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from pam.api.system_retention import historical_inventory


class Command(BaseCommand):
    help = 'Inspect historical table growth and formal backup verification ages (dry-run only).'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=365, help='Strict age threshold in days (1–36500).')
        parser.add_argument('--dry-run', action='store_true', help='Explicitly request the only supported mode.')

    def handle(self, *args, **options):
        try:
            inventory = historical_inventory(days=options['days'])
        except (DatabaseError, ValueError) as exc:
            raise CommandError('Inventory unavailable. Check the database and --days (1–36500).') from exc
        return json.dumps(inventory, sort_keys=True)
