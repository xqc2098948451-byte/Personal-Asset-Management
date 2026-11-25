import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from pam.backup.encryption import EncryptionError
from pam.backup.managed_private import create_private_backup
from pam.backup.package import BackupInvalid
from pam.backup.restore import RestoreInvalid


class Command(BaseCommand):
    help = 'Write an encrypted financial archive bound to one formal investor ID.'

    def add_arguments(self, parser):
        parser.add_argument('--user-id', type=int, required=True)
        parser.add_argument('--package-root', required=True)
        parser.add_argument('--recipient', required=True)
        parser.add_argument('--age-executable', default='age')

    def handle(self, *args, **options):
        try:
            package = create_private_backup(options['user_id'], options['package_root'], options['recipient'],
                                            age_executable=options['age_executable'])
        except (BackupInvalid, RestoreInvalid, EncryptionError) as exc:
            raise CommandError(str(exc)) from None
        except (DatabaseError, OSError, ValueError):
            raise CommandError('Managed private backup failed while capturing or writing the archive.') from None
        self.stdout.write(json.dumps({'user_id': package.user_id, 'package': str(package.path),
                                      'ciphertext_sha256': package.ciphertext_sha256}))
