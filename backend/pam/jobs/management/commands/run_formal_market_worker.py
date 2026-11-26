"""Run an already claimed public market job under the formal scheduler fence."""

from django.core.management.base import BaseCommand

from pam.core.values import utc_now
from pam.jobs.formal_collection_runtime import FormalMarketRuntime
from pam.jobs.formal_collection_scope import require_collection


class Command(BaseCommand):
    help = 'Run one existing formal public collection attempt.'

    def handle(self, *args, **options):
        FormalMarketRuntime(require_collection(utc_now())).run_bound_worker()
