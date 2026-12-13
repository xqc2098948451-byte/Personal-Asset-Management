"""Database-persisted owner-account and REMOTE_ADDR limits, serialized across processes."""

from datetime import timedelta
import math

from django.conf import settings
from django.contrib.auth import authenticate
from django.db import transaction
from django.db.models import Q
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_variables

from pam.authentication.models import LoginAttempt
from pam.authentication.owner import is_owner
from pam.core.transactions import lock_transaction_writes
from . import managed_accounts as managed


def expired_ip_buckets(current):
    cutoff = current - timedelta(seconds=max(86400, settings.PAM_LOGIN_FAILURE_WINDOW_SECONDS))
    return LoginAttempt.objects.filter(dimension="ip", last_attempt_at__lt=cutoff).filter(
        Q(cooldown_until__isnull=True) | Q(cooldown_until__lte=current)
    )


@sensitive_variables("password")
def authenticate_attempt(request, username, password, current):
    source_key = salted_hmac("pam.authentication.source-ip", request.META.get("REMOTE_ADDR", ""),
                             algorithm="sha256").hexdigest()
    # One owner-account bucket includes unknown usernames: aliases cannot bypass the limit.
    formal = managed.enabled()
    if formal:
        try:
            username = managed.normalized_username(username)
        except managed.AccountRejected:
            username = ''

    def dimensions_for_login():
        dimensions = [("ip", source_key, settings.PAM_LOGIN_IP_LIMIT)]
        if formal:
            from pam.managed_accounts.models import ManagedAccount

            identity = ManagedAccount.objects.filter(user__username=username).values_list('user_id', flat=True).first()
            if identity is not None:
                identifier = salted_hmac('pam.authentication.account', str(identity), algorithm='sha256').hexdigest()
                dimensions.insert(0, ('account', identifier, settings.PAM_LOGIN_ACCOUNT_LIMIT))
        else:
            dimensions.insert(0, ('account', 'owner', settings.PAM_LOGIN_ACCOUNT_LIMIT))
        return dimensions

    # Reject existing cooldowns cheaply. Re-read both identity and counters
    # under the writer after verification, since another attempt may win.
    for dimension, identifier, _ in dimensions_for_login():
        until = LoginAttempt.objects.filter(dimension=dimension, identifier=identifier,
            cooldown_until__gt=current).values_list('cooldown_until', flat=True).first()
        if until is not None:
            return None, None, math.ceil((until - current).total_seconds())
    user = authenticate(request=request, username=username, password=password)

    with transaction.atomic():
        lock_transaction_writes()
        # Keep only useful IP records. Never prune an active cooldown, even with long overrides.
        expired_ip_buckets(current).delete()
        dimensions = dimensions_for_login()
        if user is not None and not type(user).objects.filter(
                pk=user.pk, username=username, password=user.password, is_active=True).exists():
            user = None
        buckets = []
        for dimension, identifier, limit in dimensions:
            bucket, _ = LoginAttempt.objects.get_or_create(
                dimension=dimension, identifier=identifier,
                defaults={"last_attempt_at": current},
            )
            if bucket.cooldown_until is not None and bucket.cooldown_until > current:
                # Account is checked first: blocked traffic cannot grow the IP table.
                return None, None, math.ceil((bucket.cooldown_until - current).total_seconds())
            elif (bucket.cooldown_until is not None
                  or (current - bucket.last_attempt_at).total_seconds() >= settings.PAM_LOGIN_FAILURE_WINDOW_SECONDS):
                bucket.failures = 0
                bucket.cooldown_until = None
                bucket.save(update_fields=["failures", "cooldown_until"])
            buckets.append((bucket, limit))

        role = None
        if user is not None:
            if formal:
                managed_role = managed.role_for(user)
                if managed_role in (managed.ACCOUNT_ADMIN, managed.INVESTOR):
                    role = managed_role
            elif is_owner(user):
                role = "OWNER"
        accepted = role is not None
        for bucket, limit in buckets:
            bucket.last_attempt_at = max(current, bucket.last_attempt_at)
            if accepted:
                bucket.failures = 0
                bucket.cooldown_until = None
            else:
                bucket.failures = min(limit, bucket.failures + 1)
                if bucket.failures >= limit:
                    bucket.cooldown_until = bucket.last_attempt_at + timedelta(seconds=settings.PAM_LOGIN_COOLDOWN_SECONDS)
            bucket.save(update_fields=["failures", "last_attempt_at", "cooldown_until"])
        return (user, role, 0) if accepted else (None, None, 0)
