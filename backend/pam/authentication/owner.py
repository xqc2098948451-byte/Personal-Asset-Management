"""Django's user is the only identity. An inconsistent owner store fails closed."""

from contextvars import ContextVar
import getpass
import warnings

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.db import OperationalError, transaction

from pam.core.transactions import lock_transaction_writes
from . import managed_accounts as managed

OWNER_USERNAME = "owner"


def get_owner():
    if managed.enabled():
        return None
    users = list(get_user_model().objects.order_by("pk")[:2])
    if len(users) == 1 and users[0].username == OWNER_USERNAME and users[0].is_active:
        return users[0]
    return None


# Middleware binds only the current request. Direct calls and mutations recheck the store.
owner_request = ContextVar('owner_request', default=None)


def is_owner(user):
    request = owner_request.get()
    if (request is not None and request.method in ('GET', 'HEAD')
            and user is getattr(request, "_pam_checked_user", None) and user is request.user
            and user.is_authenticated and user.is_active
            and getattr(request, 'pam_subject_id', None) == user.pk
            and hasattr(request, 'pam_user_role')):
        return request.pam_user_role == (managed.INVESTOR if managed.enabled() else 'OWNER')
    if managed.enabled():
        return managed.role_for(user) == managed.INVESTOR
    if not user or not user.is_authenticated or not user.is_active:
        return False
    owner = get_owner()
    return owner is not None and owner.pk == user.pk


def change_owner_password(*, create):
    """Only management commands call this interactive local operator entry point."""
    if managed.enabled():
        raise CommandError('Single-owner commands are unavailable in managed account mode.')
    if not settings.PAM_AUTH_KEY_CONFIGURED:
        raise CommandError("Inject a stable PAM_SECRET_KEY through a controlled local secret channel first.")
    user_model = get_user_model()
    if create and user_model.objects.exists():
        raise CommandError("Owner bootstrap requires an empty user store.")
    if not create and get_owner() is None:
        raise CommandError("Recovery requires exactly one active owner.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("New owner password: ")
            confirmation = getpass.getpass("Confirm owner password: ")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning) as exc:
        raise CommandError("An interactive terminal with hidden password input is required.") from exc
    if password != confirmation:
        raise CommandError("Password confirmation did not match.")
    candidate = user_model(username=OWNER_USERNAME)
    try:
        validate_password(password, candidate)
    except ValidationError as exc:
        raise CommandError("Password does not meet the configured policy.") from exc
    candidate.set_password(password)
    try:
        with transaction.atomic():
            lock_transaction_writes()
            if create:
                if user_model.objects.exists():
                    raise CommandError("Owner bootstrap requires an empty user store.")
                candidate.save()
            else:
                owner = get_owner()
                if owner is None:
                    raise CommandError("Recovery requires exactly one active owner.")
                owner.password = candidate.password
                owner.save(update_fields=["password"])
                # Only a single owner can have valid sessions. Explicitly revoke all DB sessions.
                Session.objects.all().delete()
    except OperationalError as exc:
        raise CommandError("Authentication store is temporarily unavailable; retry locally.") from exc
