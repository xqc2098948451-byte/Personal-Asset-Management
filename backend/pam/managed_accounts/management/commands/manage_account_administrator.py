"""Bootstrap or recover the formal account administrator from an operator console."""

import getpass
import warnings

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from pam.authentication import managed_accounts as managed
from pam.core.transactions import run_short_write
from pam.managed_accounts.models import ManagedAccount, ManagedAccountEvent


class Command(BaseCommand):
    help = 'Bootstrap or recover the formal account administrator using hidden password input.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--recover', action='store_true')

    @sensitive_variables('password', 'confirmation', 'encoded')
    def handle(self, username, recover, **options):
        if not managed.enabled() or not settings.PAM_AUTH_KEY_CONFIGURED:
            raise CommandError('Formal account settings and a stable secret key are required.')
        try:
            username = managed.normalized_username(username)
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                password = getpass.getpass('Administrator password: ')
                confirmation = getpass.getpass('Confirm password: ')
            if password != confirmation or len(password) > 1024:
                raise CommandError('Password confirmation or length is invalid.')
            user_model = get_user_model()
            validate_password(password, user_model(username=username))
        except (EOFError, KeyboardInterrupt, getpass.GetPassWarning) as exc:
            raise CommandError('A terminal with hidden password input is required.') from exc
        except (ValidationError, managed.AccountRejected):
            raise CommandError('Username or password policy rejected the request.') from None

        encoded = make_password(password)

        def write():
            rows = ManagedAccount.objects.filter(role=ManagedAccount.ACCOUNT_ADMIN).select_related('user')
            if recover:
                account = rows.filter(user__username=username, state=ManagedAccount.ACTIVE, user__is_active=True).first()
                if account is None:
                    raise CommandError('Recovery requires the existing active administrator.')
                account.user.password = encoded
                account.user.save(update_fields=('password',))
                action = 'ADMIN_RECOVER'
            else:
                if rows.exists() or user_model.objects.filter(username=username).exists():
                    raise CommandError('The administrator or username already exists.')
                user = user_model.objects.create(username=username, password=encoded)
                account = ManagedAccount.objects.create(user=user, role=ManagedAccount.ACCOUNT_ADMIN,
                    state=ManagedAccount.ACTIVE, activated_at=timezone.now())
                action = 'ADMIN_BOOTSTRAP'
            ManagedAccountEvent.objects.create(account=account, action=action)

        run_short_write(write)
        self.stdout.write('Administrator account updated.')
