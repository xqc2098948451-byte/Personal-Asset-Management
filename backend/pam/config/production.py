"""WU-040 limited, non-production Linux HTTPS settings.

Never select this module for a real personal or production database.
"""

import os

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403 - frozen application settings remain the base
from .runtime import test_origin, validate_config_root, validate_storage_layout
from .postgresql_production import load_production_postgresql, local_socket_selected, production_postgresql_selected


if ENVIRONMENT != "isolated_linux_test":  # noqa: F405
    raise ImproperlyConfigured("Limited runtime requires PAM_ENVIRONMENT=isolated_linux_test.")
if not PAM_AUTH_KEY_CONFIGURED or len(SECRET_KEY) < 50:  # noqa: F405
    raise ImproperlyConfigured("A dedicated PAM_SECRET_KEY of at least 50 characters is required.")
if any(not os.environ.get(name) for name in ("PAM_DB_PATH", "PAM_DATA_ROOT", "PAM_RELEASE_ROOT", "PAM_CONFIG_ROOT")):
    raise ImproperlyConfigured("Explicit release, data, config and test DB paths are required.")
try:
    release, data, frozen_db = validate_storage_layout(
        os.environ["PAM_RELEASE_ROOT"], os.environ["PAM_DATA_ROOT"], os.environ["PAM_DB_PATH"])
    config = validate_config_root(release, data, os.environ["PAM_CONFIG_ROOT"])
    host = test_origin(os.environ["PAM_TEST_ORIGIN"])
    PAM_PG_PRODUCTION = production_postgresql_selected(config)
    if PAM_PG_PRODUCTION:
        binding = load_production_postgresql(config)
        if data != config.parent / 'data' or frozen_db != data / 'sqlite/pam-test.sqlite3':
            raise ValueError('Limited PostgreSQL frozen database binding differs.')
        if frozen_db.stat().st_mode & 0o222:
            raise ValueError('Limited PostgreSQL requires the original SQLite file to be frozen.')
        local_socket = local_socket_selected()
        session_name = os.environ.get('PAM_PG_SESSION_NAME', 'pam-runtime')
        if os.environ.get('PAM_COLLECTION_RUN'):
            session_name = 'pam-collection'
        DATABASES = {'default': binding.database_settings(local_socket=local_socket, session_name=session_name)}
        PAM_PG_TRIAL_PROFILE_SHA256 = binding.profile_sha256
        PAM_PG_CAPABILITY_KEY = binding.capability_key
        PAM_PG_SCHEDULER_ENABLED = binding.scheduler_enabled and not local_socket
        PAM_PG_COLLECTION_DATA_ROOT = str(data)
except (KeyError, OSError, ValueError) as exc:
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
