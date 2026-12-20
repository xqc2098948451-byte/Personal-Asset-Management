"""Allow previously installed timers to exit successfully without polling."""
import json

from django.core.management.base import BaseCommand

from pam.core.values import utc_now
from pam.market.intraday_reference_runtime import run_intraday_references


class Command(BaseCommand):
    help = 'Report retirement of the display-only intraday feeds.'
    requires_system_checks = []

    def handle(self, *args, **options):
        result = run_intraday_references(at=utc_now(), guard=None, formal=True)
        self.stdout.write(json.dumps(result, sort_keys=True))
