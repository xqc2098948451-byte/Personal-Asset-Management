"""Stateless HMAC preview binding plus a distinct high-impact response purpose."""

import base64
import hashlib
import hmac
import json
from django.conf import settings
from pam.authentication.owner import is_owner
from pam.core.values import utc_now
from .errors import ConfirmationError
from .funds import canonical, HASH

PREVIEW_SECONDS = 600


def signing_key():
    if not settings.PAM_AUTH_KEY_CONFIGURED:
        raise ConfirmationError("AUTH_UNAVAILABLE", 503)
    return settings.SECRET_KEY.encode("utf-8")


def identity(actor, session_key):
    if not is_owner(actor):
        raise ConfirmationError("OWNER_REQUIRED", 403)
    if not isinstance(session_key, str) or not 1 <= len(session_key) <= 128:
        raise ConfirmationError("INVALID_PREVIEW", 409)
    fingerprint = hmac.new(signing_key(), ("account-session-v1:" + session_key).encode("utf-8"), hashlib.sha256).hexdigest()
    return {"owner": actor.pk, "session_fingerprint": fingerprint}


def token(binding, purpose):
    body = base64.urlsafe_b64encode(canonical(binding).encode("ascii")).decode("ascii").rstrip("=")
    signature = hmac.new(signing_key(), (purpose + ":" + body).encode("ascii"), hashlib.sha256).hexdigest()
    return body + "." + signature


def verify(value, expected, purpose, *, optional=()):
    try:
        if not isinstance(value, str) or not 1 <= len(value) <= 2048:
            raise ValueError()
        body, signature = value.split(".")
        if not HASH.fullmatch(signature):
            raise ValueError()
        actual = hmac.new(signing_key(), (purpose + ":" + body).encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, actual):
            raise ValueError()
        binding = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        required = set(expected) | {"expires_at"}
        if not isinstance(binding, dict) or not required <= set(binding) <= required | set(optional):
            raise ValueError()
        if any(binding[key] != value for key, value in expected.items()) or token(binding, purpose) != value:
            raise ValueError()
        expiry = binding["expires_at"]
        if type(expiry) is not int or expiry <= 0:
            raise ValueError()
        if int(utc_now().timestamp()) >= expiry:
            raise ConfirmationError("PREVIEW_EXPIRED", 409)
        return binding
    except (ValueError, TypeError, UnicodeError):
        raise ConfirmationError("INVALID_PREVIEW", 409) from None
