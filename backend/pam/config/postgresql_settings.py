"""Explicit settings for the local PostgreSQL migration rehearsal."""

import os
import re

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403


def required(name, pattern):
    value = os.environ.get(name, "")
    if not re.fullmatch(pattern, value):
        raise ImproperlyConfigured(f"Invalid local PostgreSQL setting: {name}.")
    return value


if ENVIRONMENT != "test":
    raise ImproperlyConfigured("PostgreSQL rehearsal settings require PAM_ENVIRONMENT=test.")

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": required("PAM_PG_DATABASE", r"pam_rehearsal_[a-z0-9_]{1,32}"),
    "USER": required("PAM_PG_USER", r"[a-z][a-z0-9_]{0,62}"),
    "PASSWORD": required("PAM_PG_PASSWORD", r"[^\x00\r\n]{16,256}"),
    "HOST": "127.0.0.1",
    "PORT": "55432",
    "OPTIONS": {
        "hostaddr": "127.0.0.1",
        "options": "-c search_path=public -c lock_timeout=5000 -c statement_timeout=30000",
    },
}}
PAM_PG_CAPABILITY_KEY = required("PAM_PG_CAPABILITY_KEY", r"[0-9a-f]{64}")
PAM_PG_SCHEDULER_ENABLED = os.environ.get("PAM_PG_SCHEDULER_ENABLED") == "1"
PAM_PG_COLLECTION_DATA_ROOT = os.environ.get("PAM_PG_COLLECTION_DATA_ROOT") or None
PAM_PG_TRIAL_PROFILE_SHA256 = (
    required("PAM_PG_TRIAL_PROFILE_SHA256", r"[0-9a-f]{64}")
    if os.environ.get("PAM_PG_TRIAL_PROFILE_SHA256") else None
)
