from django.core.management.base import BaseCommand
from django.utils import timezone
import json
from pam.market.evidence import BodyStore
from pam.market.fund_return_bundle import import_bundle


class Command(BaseCommand):
    help='Import an operator-reviewed, hashed public report bundle (no network).'
    def add_arguments(self,parser):
        parser.add_argument('--manifest',required=True)
        parser.add_argument('--sha256',required=True)
        parser.add_argument('--body-root',required=True)
    def handle(self,*args,**options):
        result=import_bundle(options['manifest'],options['sha256'],store=BodyStore(options['body_root']),at=timezone.now(),write_guard=lambda:None)
        self.stdout.write(json.dumps(result))
