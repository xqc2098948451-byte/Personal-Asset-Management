"""Run one naturally due reference round using the protected formal binding."""

import json
import shutil
import subprocess

from django.core.management.base import BaseCommand, CommandError

from pam.core.values import utc_now
from pam.jobs.collection_resources import maintenance_clear
from pam.market.formal_reference_schedule import deployment_binding
from pam.market.intraday_reference_runtime import run_intraday_references


LEGACY_UNITS = ('pam-intraday-reference.timer', 'pam-intraday-reference.service')
DISK_FLOOR = 10 * 1024**3


def check_host(root, *, run=subprocess.run):
    if shutil.disk_usage(root).free < DISK_FLOOR:
        raise ValueError('FORMAL_REFERENCE_DISK_HEADROOM')
    old = run(['/usr/bin/systemctl', '--user', 'show', '--property=Id,LoadState,ActiveState', *LEGACY_UNITS],
              check=True, timeout=3, capture_output=True, text=True)
    states = {}
    for block in old.stdout.strip().split('\n\n'):
        values = dict(line.split('=', 1) for line in block.splitlines())
        states[values['Id']] = (values['LoadState'], values['ActiveState'])
    if states != {name: ('loaded', 'inactive') for name in LEGACY_UNITS}:
        raise ValueError('FORMAL_REFERENCE_LEGACY_PRODUCER_NOT_QUIESCENT')
    if not maintenance_clear(run=run):
        raise ValueError('FORMAL_REFERENCE_MAINTENANCE_NOT_CLEAR')


class Command(BaseCommand):
    help = 'Run one formal display-only reference round at the original UTC half-hour window.'

    def handle(self, *args, **options):
        try:
            _, _, root = deployment_binding()
            check_host(root)
            result = run_intraday_references(at=utc_now(), guard=lambda: check_host(root), formal=True)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            raise CommandError('FORMAL_REFERENCE_ROUND_NOT_ADMITTED') from exc
        self.stdout.write(json.dumps(result, sort_keys=True))
