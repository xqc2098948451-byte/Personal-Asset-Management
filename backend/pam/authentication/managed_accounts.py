"""Identity, activation and scoped membership for the formal application."""

import re
import secrets
from datetime import timedelta
from hashlib import sha256
from unicodedata import category

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from pam.core import security_audit
from pam.core.errors import PersistenceError
from pam.core.security_audit import audit_event
from pam.core.transactions import run_short_write

from .account_purge import purge_account_data, revoke_account_sessions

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


def account_view(account, *, has_asset_data=False):
    return {
        'id': account.user_id,
        'username': account.user.username,
        'status': account.state,
        'created_at': _timestamp(account.created_at),
        'activated_at': _timestamp(account.activated_at),
        'last_login_at': _timestamp(account.user.last_login),
        'invite_expires_at': _timestamp(account.activation_expires_at) if account.state == account.PENDING else None,
        'note': account.note,
        'has_asset_data': bool(has_asset_data),
        'reset_expires_at': _timestamp(account.reset_expires_at) if account.state == account.ACTIVE else None,
    }


def _has_asset_data(*, owner_id):
    from pam.accounts.models import AccountConfirmation, BondHolding, CashPosition, DCAPlan, Holding

    checks = iter(Exists(model.objects.filter(owner_id=owner_id))
                  for model in (Holding, BondHolding, CashPosition, DCAPlan, AccountConfirmation))
    result = next(checks)
    for check in checks:
        result |= check
    return result


def _updated_account_view(account):
    has_assets = type(account).objects.filter(pk=account.pk).filter(_has_asset_data(owner_id=account.pk)).exists()
    return account_view(account, has_asset_data=has_assets)


def list_accounts(actor, after, *, query='', status=''):
    from pam.managed_accounts.models import ManagedAccount

    administrator(actor)
    accounts = ManagedAccount.objects.filter(role=INVESTOR)
    counts = accounts.aggregate(
        total=Count('pk'),
        ACTIVE=Count('pk', filter=Q(state=ManagedAccount.ACTIVE)),
        PENDING=Count('pk', filter=Q(state=ManagedAccount.PENDING)),
        DISABLED=Count('pk', filter=Q(state=ManagedAccount.DISABLED)),
    )
    accounts = accounts.filter(user_id__gt=after)
    if query:
        accounts = accounts.filter(Q(user__username__icontains=query) | Q(note__icontains=query))
    if status:
        accounts = accounts.filter(state=status)
    rows = list(accounts.annotate(has_asset_data=_has_asset_data(owner_id=OuterRef('user_id')))
                .select_related('user').only(
        'user', 'user__username', 'user__last_login', 'state', 'created_at', 'activated_at', 'activation_expires_at',
        'note', 'reset_expires_at',
    ).order_by('user_id')[:51])
    return {'accounts': [account_view(row, has_asset_data=row.has_asset_data) for row in rows[:50]], 'counts': counts,
            'next_after': rows[49].user_id if len(rows) == 51 else None}


def _audit(account, action, actor=None):
    from pam.managed_accounts.models import ManagedAccountEvent

    ManagedAccountEvent.objects.create(account=account, action=action, actor=actor)


def _require_audit_event(event):
    if event not in security_audit.EVENTS:
        raise PersistenceError()


@sensitive_variables('token')
def _issue(account, now, actor, action):
    token = secrets.token_urlsafe(32)
    account.activation_digest = sha256(token.encode('ascii')).hexdigest()
    account.activation_expires_at = now + timedelta(hours=24)
    account.save()
    _audit(account, action, actor)
    return {'account': account_view(account), 'token': token, 'expires_at': account.activation_expires_at.isoformat()}


def _normalized_note(note):
    if not isinstance(note, str) or len(note := note.strip()) > 120 or any(
            category(char) in ('Cc', 'Cs') for char in note):
        raise AccountRejected('INVALID_NOTE')
    return note


def _investor_account(identity):
    from pam.managed_accounts.models import ManagedAccount

    account = ManagedAccount.objects.select_related('user').filter(pk=identity, role=INVESTOR).first()
    if account is None:
        raise AccountRejected('ACCOUNT_NOT_FOUND', 404)
    return account


def open_account(actor, username, *, note=''):
    from pam.managed_accounts.models import ManagedAccount

    username = normalized_username(username)
    note = _normalized_note(note)
    users = get_user_model().objects

    def write():
        administrator(actor)
        if users.filter(username=username).exists():
            raise AccountRejected('USERNAME_TAKEN', 409)
        user = users.create_user(username=username, is_active=False)
        account = ManagedAccount(user=user, state=ManagedAccount.PENDING, note=note)
        return _issue(account, timezone.now(), actor, 'OPEN')

    result = run_short_write(write)
    audit_event('account_issued', actor_role=ACCOUNT_ADMIN, subject_id=result['account']['id'], status=201)
    return result


def change_pending_account(actor, identity, *, reissue):
    from pam.managed_accounts.models import ManagedAccount

    def write():
        administrator(actor)
        account = _investor_account(identity)
        if reissue:
            if account.state != ManagedAccount.PENDING:
                raise AccountRejected('ACCOUNT_NOT_PENDING', 409)
            return _issue(account, timezone.now(), actor, 'REISSUE'), 'account_reissued'
        changed = account.state != ManagedAccount.DISABLED
        if changed:
            account.state = ManagedAccount.DISABLED
            account.activation_digest = account.activation_expires_at = None
            account.reset_digest = account.reset_expires_at = None
            account.user.is_active = False
            account.user.set_unusable_password()
            account.user.save(update_fields=('is_active', 'password'))
            account.save(update_fields=('state', 'activation_digest', 'activation_expires_at',
                                        'reset_digest', 'reset_expires_at'))
            _audit(account, 'DISABLE', actor)
        revoke_account_sessions(identity)
        return {'account': _updated_account_view(account)}, 'account_disabled' if changed else None

    result, event = run_short_write(write)
    if event is not None:
        audit_event(event, actor_role=ACCOUNT_ADMIN, subject_id=result['account']['id'], status=200)
    return result


def update_account_note(actor, identity, note):
    note = _normalized_note(note)

    def write():
        administrator(actor)
        account = _investor_account(identity)
        _require_audit_event('account_note_updated')
        account.note = note
        account.save(update_fields=('note',))
        _audit(account, 'NOTE', actor)
        return {'account': _updated_account_view(account)}

    result = run_short_write(write)
    audit_event('account_note_updated', actor_role=ACCOUNT_ADMIN, subject_id=identity, status=200)
    return result


def enable_account(actor, identity):
    def write():
        administrator(actor)
        account = _investor_account(identity)
        if account.state != account.DISABLED:
            raise AccountRejected('ACCOUNT_NOT_DISABLED', 409)
        _require_audit_event('account_enabled')
        account.user.is_active = True
        account.user.save(update_fields=('is_active',))
        account.state = account.ACTIVE
        account.activated_at = account.activated_at or timezone.now()
        account.activation_digest = account.activation_expires_at = None
        account.save(update_fields=('state', 'activated_at', 'activation_digest', 'activation_expires_at'))
        _audit(account, 'ENABLE', actor)
        return {'account': _updated_account_view(account)}

    result = run_short_write(write)
    audit_event('account_enabled', actor_role=ACCOUNT_ADMIN, subject_id=identity, status=200)
    return result


@sensitive_variables('token', 'result')
def issue_password_reset(actor, identity):
    @sensitive_variables('token')
    def write():
        administrator(actor)
        account = _investor_account(identity)
        if account.state != account.ACTIVE or not account.user.is_active:
            raise AccountRejected('ACCOUNT_NOT_ACTIVE', 409)
        _require_audit_event('account_reset_issued')
        token = secrets.token_urlsafe(32)
        account.reset_digest = sha256(token.encode('ascii')).hexdigest()
        account.reset_expires_at = timezone.now() + timedelta(hours=24)
        account.save(update_fields=('reset_digest', 'reset_expires_at'))
        _audit(account, 'RESET_ISSUE', actor)
        return {'account': _updated_account_view(account), 'token': token,
                'expires_at': _timestamp(account.reset_expires_at)}

    result = run_short_write(write)
    audit_event('account_reset_issued', actor_role=ACCOUNT_ADMIN, subject_id=identity, status=200)
    return result


@sensitive_variables('token', 'password', 'encoded')
def complete_password_reset(token, password):
    from pam.managed_accounts.models import ManagedAccount

    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise AccountRejected('RESET_INVALID')
    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        raise AccountRejected('PASSWORD_POLICY')
    digest = sha256(token.encode('ascii')).hexdigest()

    def eligible():
        account = ManagedAccount.objects.select_related('user').filter(
            reset_digest=digest, reset_expires_at__gt=timezone.now(), state=ManagedAccount.ACTIVE,
            role=INVESTOR, user__is_active=True,
        ).first()
        if account is None:
            raise AccountRejected('RESET_INVALID')
        return account

    try:
        validate_password(password, eligible().user)
    except ValidationError:
        raise AccountRejected('PASSWORD_POLICY') from None
    encoded = make_password(password)

    def write():
        account = eligible()
        _require_audit_event('account_reset_completed')
        account.user.password = encoded
        account.user.save(update_fields=('password',))
        account.reset_digest = account.reset_expires_at = None
        account.save(update_fields=('reset_digest', 'reset_expires_at'))
        revoke_account_sessions(account.user_id)
        _audit(account, 'RESET_COMPLETE', account.user)
        return account.user_id

    identity = run_short_write(write)
    audit_event('account_reset_completed', actor_role=INVESTOR, subject_id=identity, status=200)
    return {'reset': True}


def _mutable_owner_models():
    # Added after the frozen purge function. These rows need no trigger changes.
    from pam.history.models import DailyAssetSnapshot
    from pam.strategy.models import CapitalState, SavingsReservation
    return CapitalState, SavingsReservation, DailyAssetSnapshot


def delete_account(actor, identity, confirmation_username):
    def write():
        administrator(actor)
        if actor.pk == identity:
            raise AccountRejected('ACCOUNT_NOT_FOUND', 404)
        account = _investor_account(identity)
        if account.state != account.DISABLED:
            raise AccountRejected('ACCOUNT_NOT_DISABLED', 409)
        username = account.user.username
        if confirmation_username != username:
            raise AccountRejected('CONFIRMATION_MISMATCH')
        _require_audit_event('account_deleted')
        for model in _mutable_owner_models():
            model.objects.filter(owner_id=identity).delete()
        purge_account_data(identity)
        return {'deleted': True, 'id': identity, 'username': username}

    result = run_short_write(write)
    audit_event('account_deleted', actor_role=ACCOUNT_ADMIN, subject_id=identity, status=200)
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
