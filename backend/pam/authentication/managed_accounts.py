"""Identity, activation and scoped membership for the formal application."""

import re
import secrets
from datetime import timedelta
from hashlib import sha256

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from pam.core.security_audit import audit_event
from pam.core.transactions import run_short_write

INVESTOR = 'INVESTOR'
ACCOUNT_ADMIN = 'ACCOUNT_ADMIN'
NAME = re.compile(r'[a-z0-9][a-z0-9._-]{0,149}', re.ASCII)
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}', re.ASCII)


class AccountRejected(Exception):
    def __init__(self, code, status=400):
        self.code = code
        self.status = status


def enabled():
    return getattr(settings, 'PAM_MANAGED_ACCOUNTS', False) is True


def normalized_username(value):
    if not isinstance(value, str) or not value.isascii() or not NAME.fullmatch(name := value.lower()):
        raise AccountRejected('INVALID_USERNAME')
    return name


def role_for(user):
    if not enabled() or not user or not user.is_authenticated or not user.is_active:
        return None
    from pam.managed_accounts.models import ManagedAccount

    return ManagedAccount.objects.filter(user_id=user.pk, user__is_active=True, state=ManagedAccount.ACTIVE
                                         ).values_list('role', flat=True).first()


def investor_ids():
    if not enabled():
        return ()
    from pam.managed_accounts.models import ManagedAccount

    return ManagedAccount.objects.filter(role=INVESTOR, state=ManagedAccount.ACTIVE, user__is_active=True
                                         ).order_by('user_id').values_list('user_id', flat=True)


def active_investor(owner_id):
    return enabled() and investor_ids().filter(user_id=owner_id).exists()


def administrator(actor):
    if role_for(actor) != ACCOUNT_ADMIN:
        raise AccountRejected('ACCOUNT_ADMIN_REQUIRED', 403)


def _timestamp(value):
    return value.isoformat() if value is not None else None


def account_view(account):
    return {
        'id': account.user_id,
        'username': account.user.username,
        'status': account.state,
        'created_at': _timestamp(account.created_at),
        'activated_at': _timestamp(account.activated_at),
        'last_login_at': _timestamp(account.user.last_login),
        'invite_expires_at': _timestamp(account.activation_expires_at) if account.state == account.PENDING else None,
    }


def list_accounts(actor, after, *, query='', status=''):
    from pam.managed_accounts.models import ManagedAccount

    administrator(actor)
    accounts = ManagedAccount.objects.filter(role=INVESTOR, user_id__gt=after)
    if query:
        accounts = accounts.filter(user__username__contains=query)
    if status:
        accounts = accounts.filter(state=status)
    rows = list(accounts.select_related('user').only(
        'user', 'user__username', 'user__last_login', 'state', 'created_at', 'activated_at', 'activation_expires_at',
    ).order_by('user_id')[:51])
    return {'accounts': [account_view(row) for row in rows[:50]],
            'next_after': rows[49].user_id if len(rows) == 51 else None}


def _audit(account, action, actor=None):
    from pam.managed_accounts.models import ManagedAccountEvent

    ManagedAccountEvent.objects.create(account=account, action=action, actor=actor)


@sensitive_variables('token')
def _issue(account, now, actor, action):
    token = secrets.token_urlsafe(32)
    account.activation_digest = sha256(token.encode('ascii')).hexdigest()
    account.activation_expires_at = now + timedelta(hours=24)
    account.save()
    _audit(account, action, actor)
    return {'account': account_view(account), 'token': token, 'expires_at': account.activation_expires_at.isoformat()}


def open_account(actor, username):
    from pam.managed_accounts.models import ManagedAccount

    username = normalized_username(username)
    users = get_user_model().objects

    def write():
        administrator(actor)
        if users.filter(username=username).exists():
            raise AccountRejected('USERNAME_TAKEN', 409)
        user = users.create_user(username=username, is_active=False)
        return _issue(ManagedAccount(user=user, state=ManagedAccount.PENDING), timezone.now(), actor, 'OPEN')

    result = run_short_write(write)
    audit_event('account_issued', actor_role=ACCOUNT_ADMIN, subject_id=result['account']['id'], status=201)
    return result


def change_pending_account(actor, identity, *, reissue):
    from pam.managed_accounts.models import ManagedAccount

    def write():
        administrator(actor)
        account = ManagedAccount.objects.select_related('user').filter(pk=identity, role=INVESTOR).first()
        if account is None:
            raise AccountRejected('ACCOUNT_NOT_FOUND', 404)
        if reissue:
            if account.state != ManagedAccount.PENDING:
                raise AccountRejected('ACCOUNT_NOT_PENDING', 409)
            return _issue(account, timezone.now(), actor, 'REISSUE'), 'account_reissued'
        changed = account.state != ManagedAccount.DISABLED
        if changed:
            account.state = ManagedAccount.DISABLED
            account.activation_digest = account.activation_expires_at = None
            account.user.is_active = False
            account.user.set_unusable_password()
            account.user.save(update_fields=('is_active', 'password'))
            account.save(update_fields=('state', 'activation_digest', 'activation_expires_at'))
            _audit(account, 'DISABLE', actor)
        return {'account': account_view(account)}, 'account_disabled' if changed else None

    result, event = run_short_write(write)
    if event is not None:
        audit_event(event, actor_role=ACCOUNT_ADMIN, subject_id=result['account']['id'], status=200)
    return result


@sensitive_variables('token', 'password', 'encoded')
def activate_account(token, password):
    from pam.managed_accounts.models import ManagedAccount

    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise AccountRejected('ACTIVATION_INVALID')
    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        raise AccountRejected('PASSWORD_POLICY')
    digest = sha256(token.encode('ascii')).hexdigest()

    def pending(now):
        account = ManagedAccount.objects.select_related('user').filter(activation_digest=digest,
            activation_expires_at__gt=now, state=ManagedAccount.PENDING, role=INVESTOR, user__is_active=False).first()
        if account is None:
            raise AccountRejected('ACTIVATION_INVALID')
        return account

    account = pending(timezone.now())
    try:
        validate_password(password, account.user)
    except ValidationError:
        raise AccountRejected('PASSWORD_POLICY') from None
    encoded = make_password(password)

    def write():
        now = timezone.now()
        account = pending(now)
        account.user.password, account.user.is_active = encoded, True
        account.user.save(update_fields=('password', 'is_active'))
        account.state, account.activated_at = ManagedAccount.ACTIVE, now
        account.activation_digest = account.activation_expires_at = None
        account.save(update_fields=('state', 'activated_at', 'activation_digest', 'activation_expires_at'))
        _audit(account, 'ACTIVATE', account.user)

    run_short_write(write)
