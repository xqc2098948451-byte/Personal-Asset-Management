"""Use a prepared local rehearsal for runtime and pytest PostgreSQL checks.

PAM_PG_PORT selects the loopback instance. Tests using pytest-django's DB
fixtures require a local role that can clone the prepared database (CREATEDB
and ownership or template access). Direct runtime tests can use a restricted role.
"""

import os
import re

from django.core.exceptions import ImproperlyConfigured

from .postgresql_connection import loopback_database
from .settings import *  # noqa: F403


def required(name, pattern):
    value = os.environ.get(name, "")
    if not re.fullmatch(pattern, value):
        raise ImproperlyConfigured(f"Invalid local PostgreSQL setting: {name}.")
    return value


if ENVIRONMENT != "test":
    raise ImproperlyConfigured("PostgreSQL rehearsal settings require PAM_ENVIRONMENT=test.")

port = positive_security_value("PAM_PG_PORT", 55432)  # noqa: F405
if port > 65535:
    raise ImproperlyConfigured("Invalid local PostgreSQL setting: PAM_PG_PORT.")
DATABASES = {"default": loopback_database(
    required("PAM_PG_DATABASE", r"pam_rehearsal_[a-z0-9_]{1,32}"),
    required("PAM_PG_USER", r"[a-z][a-z0-9_]{0,62}"),
    required("PAM_PG_PASSWORD", r"[^\x00\r\n]{16,256}"),
    port,
)}
DATABASES["default"]["OPTIONS"]["hostaddr"] = "127.0.0.1"
PAM_PG_CAPABILITY_KEY = required("PAM_PG_CAPABILITY_KEY", r"[0-9a-f]{64}")
PAM_PG_SCHEDULER_ENABLED = os.environ.get("PAM_PG_SCHEDULER_ENABLED") == "1"
PAM_PG_COLLECTION_DATA_ROOT = os.environ.get("PAM_PG_COLLECTION_DATA_ROOT") or None
PAM_PG_TRIAL_PROFILE_SHA256 = (
    required("PAM_PG_TRIAL_PROFILE_SHA256", r"[0-9a-f]{64}")
    if os.environ.get("PAM_PG_TRIAL_PROFILE_SHA256") else None
)
