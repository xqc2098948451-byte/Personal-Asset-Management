import json

from django.core.management.base import BaseCommand, CommandError

from pam.core.values import utc_now
from pam.jobs.formal_collection_scope import require_collection
from pam.market.archive_replay import replay_archived_parses, replay_purchase_monitor_pending
from pam.market.evidence import BodyStore
from pam.market.formal_collection_window import slot_allowed


class Command(BaseCommand):
    help = 'Reparse retained public evidence offline without scheduling collection requests.'

    def add_arguments(self, parser):
        parser.add_argument('--include-purchase-monitor', action='store_true')

    def handle(self, **options):
        profile = require_collection(utc_now())

        def guard():
            now = utc_now()
            if require_collection(now) != profile or not slot_allowed(profile.operations_root, now):
                raise CommandError('ARCHIVE_REPLAY_SCOPE_CHANGED_OR_PAUSED')

        with profile.policy_context():
            store = BodyStore(profile.data_root / 'raw-bodies')
            store.require_private_root()
            totals = replay_archived_parses(store=store, guard=guard)
            if options.get('include_purchase_monitor'):
                totals['purchase_monitor'] = replay_purchase_monitor_pending(store=store, guard=guard)
        return json.dumps(totals, sort_keys=True)
