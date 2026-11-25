import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from pam.backup.encryption import EncryptionError
from pam.backup.managed_shared import (
    create_identity_backup,
    create_shared_market_backup,
)
from pam.backup.package import BackupInvalid, _safe_root
from pam.backup.restore import RestoreInvalid
from pam.market.evidence import BodyStore


class Command(BaseCommand):
    help = 'Export formal account-control metadata or shared market evidence to separate ciphertexts.'

    def add_arguments(self, parser):
        parser.add_argument('scope', choices=('account-control', 'market'))
        parser.add_argument('--package-root', required=True)
        parser.add_argument('--recipient', required=True)
        parser.add_argument('--body-root')
        parser.add_argument('--age-executable', default='age')

    def handle(self, *args, **options):
        scope = options['scope']
        body_root = options['body_root']
        if (scope == 'market') != bool(body_root):
            raise CommandError('A body root is required for the market scope only.')
        arguments = (options['package_root'], options['recipient'])
        keywords = {'age_executable': options['age_executable']}
        try:
            package = (create_identity_backup(*arguments, **keywords) if scope == 'account-control'
                       else create_shared_market_backup(BodyStore(_safe_root(body_root)), *arguments, **keywords))
        except (BackupInvalid, RestoreInvalid, EncryptionError) as exc:
            raise CommandError(str(exc)) from None
        except (DatabaseError, OSError, ValueError):
            raise CommandError('Managed shared backup failed while verifying or writing its archive.') from None
        self.stdout.write(json.dumps({'scope': scope, 'package': str(package.path),
                                      'ciphertext_sha256': package.ciphertext_sha256}))
