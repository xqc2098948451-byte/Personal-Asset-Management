"""WU-040 limited, non-production Linux HTTPS settings.

Never select this module for a real personal or production database.
"""

import os

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403 - frozen application settings remain the base
from .runtime import test_origin, validate_config_root, validate_storage_layout


if ENVIRONMENT != "isolated_linux_test":  # noqa: F405
    raise ImproperlyConfigured("Limited runtime requires PAM_ENVIRONMENT=isolated_linux_test.")
if not PAM_AUTH_KEY_CONFIGURED or len(SECRET_KEY) < 50:  # noqa: F405
    raise ImproperlyConfigured("A dedicated PAM_SECRET_KEY of at least 50 characters is required.")
if any(not os.environ.get(name) for name in ("PAM_DB_PATH", "PAM_DATA_ROOT", "PAM_RELEASE_ROOT", "PAM_CONFIG_ROOT")):
    raise ImproperlyConfigured("Explicit release, data, config and test DB paths are required.")
try:
    release, data, _ = validate_storage_layout(
        os.environ["PAM_RELEASE_ROOT"], os.environ["PAM_DATA_ROOT"], os.environ["PAM_DB_PATH"])
    validate_config_root(release, data, os.environ["PAM_CONFIG_ROOT"])
    host = test_origin(os.environ["PAM_TEST_ORIGIN"])
except (KeyError, ValueError) as exc:
    raise ImproperlyConfigured(str(exc)) from exc

DEBUG = False
ALLOWED_HOSTS = [host]
CSRF_TRUSTED_ORIGINS = [os.environ["PAM_TEST_ORIGIN"]]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
USE_X_FORWARDED_HOST = False
# Waitress accepts X-Forwarded-Proto only from Caddy's loopback peer and
# sets wsgi.url_scheme itself. Do not trust a second, unvalidated header here.
SECURE_PROXY_SSL_HEADER = None
