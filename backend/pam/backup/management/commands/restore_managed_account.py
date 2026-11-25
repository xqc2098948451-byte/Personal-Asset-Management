import getpass
import json
import warnings

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.views.decorators.debug import sensitive_variables

from pam.authentication.managed_accounts import AccountRejected
from pam.backup.encryption import EncryptionError
from pam.backup.managed_private import _restore_gate, restore_private_backup
from pam.backup.package import BackupInvalid
from pam.backup.restore import RestoreInvalid


class Command(BaseCommand):
    help = 'Restore one investor into an unused, isolated formal PostgreSQL target.'

    def add_arguments(self, parser):
        parser.add_argument('--user-id', type=int, required=True)
        parser.add_argument('--username', required=True)
        parser.add_argument('--database-name', required=True)
        parser.add_argument('--ciphertext', required=True)
        parser.add_argument('--ciphertext-sha256', required=True)
        parser.add_argument('--identity-file', required=True)
        parser.add_argument('--age-executable', default='age')

    @sensitive_variables('password', 'confirmation')
    def handle(self, *args, **options):
        try:
            _restore_gate(options['database_name'])
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('New candidate account password: ')
                confirmation = getpass.getpass('Confirm candidate account password: ')
            if password != confirmation:
                raise CommandError('Password confirmation did not match.')
            user_id = restore_private_backup(options['ciphertext'], identity_path=options['identity_file'],
                expected_user_id=options['user_id'], username=options['username'], password=password,
                database_name=options['database_name'], ciphertext_sha256=options['ciphertext_sha256'],
                age_executable=options['age_executable'])
        except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
            raise CommandError('An interactive terminal with hidden password input is required.') from None
        except (AccountRejected, ValidationError):
            raise CommandError('Candidate username or password violates the configured policy.') from None
        except (BackupInvalid, RestoreInvalid, EncryptionError) as exc:
            raise CommandError(str(exc)) from None
        except (DatabaseError, OSError, ValueError):
            raise CommandError('Managed private restore failed while verifying or writing the target.') from None
        self.stdout.write(json.dumps({'user_id': user_id, 'database_name': options['database_name']}))
