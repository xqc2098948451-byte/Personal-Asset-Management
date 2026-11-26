"""Dedicated PostgreSQL settings for a formally authorized managed-account deployment."""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403


def required(name, pattern, *, default=''):
    value = os.environ.get(name, default)
    if not re.fullmatch(pattern, value):
        raise ImproperlyConfigured(f'Invalid formal setting: {name}.')
    return value


if ENVIRONMENT != 'formal' or not PAM_AUTH_KEY_CONFIGURED or len(SECRET_KEY) < 50:  # noqa: F405
    raise ImproperlyConfigured('Formal settings require PAM_ENVIRONMENT=formal and a dedicated secret key.')

ORIGIN = required('PAM_FORMAL_ORIGIN', r'https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?')
PAM_FORMAL_OPERATIONS_ROOT = os.environ.get('PAM_FORMAL_OPERATIONS_ROOT') or None
PAM_PG_COLLECTION_DATA_ROOT = (str(Path(PAM_FORMAL_OPERATIONS_ROOT) / 'collection-data')
                               if PAM_FORMAL_OPERATIONS_ROOT else None)
try:
    origin = urlsplit(ORIGIN)
    if origin.port is not None and origin.port == 0:
        raise ValueError()
except ValueError:
    raise ImproperlyConfigured('Invalid formal HTTPS origin.') from None
ALLOWED_HOSTS = [origin.hostname]
CSRF_TRUSTED_ORIGINS = [ORIGIN]
ROOT_URLCONF = 'pam.config.formal_urls'
INSTALLED_APPS = [*INSTALLED_APPS, 'pam.managed_accounts']  # noqa: F405
PAM_MANAGED_ACCOUNTS = True
PAM_DISPLAY_SNAPSHOTS_ENABLED = required('PAM_DISPLAY_SNAPSHOTS_ENABLED', r'true|false', default='true') == 'true'
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = 'pam_formal_session'
CSRF_COOKIE_NAME = 'pam_formal_csrf'
PAM_TRANSPORT_MODE = 'https'
PAM_PG_CAPABILITY_KEY = required('PAM_PG_CAPABILITY_KEY', r'[0-9a-f]{64}')

database = required('PAM_FORMAL_PG_DATABASE', r'pam_formal_[a-z0-9_]{1,48}')
database_user = required('PAM_FORMAL_PG_USER', r'pam_formal_[a-z0-9_]{1,48}')
port = positive_security_value('PAM_FORMAL_PG_PORT', 5432)  # noqa: F405
if port > 65535:
    raise ImproperlyConfigured('Invalid formal database port.')
PAM_MANAGED_RESTORE_DATABASE = os.environ.get('PAM_MANAGED_RESTORE_DATABASE') or None
if PAM_MANAGED_RESTORE_DATABASE is not None and (PAM_MANAGED_RESTORE_DATABASE != database
                                                   or not database.startswith('pam_formal_restore_')):
    raise ImproperlyConfigured('Restore is restricted to its dedicated formal database.')
PAM_PG_SCHEDULER_ENABLED = (required('PAM_FORMAL_SCHEDULER_ENABLED', r'[01]', default='0') == '1'
                            and PAM_MANAGED_RESTORE_DATABASE is None
                            and not database.startswith('pam_formal_restore_'))
connection_age = int(required('PAM_FORMAL_CONN_MAX_AGE', r'0*[0-9]{1,4}', default='0').lstrip('0') or '0')
if connection_age > 3600:
    raise ImproperlyConfigured('Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.')
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': database,
    'USER': database_user,
    'PASSWORD': required('PAM_FORMAL_PG_PASSWORD', r'[^\x00\r\n]{16,256}'),
    'HOST': '127.0.0.1',
    'PORT': str(port),
    'CONN_MAX_AGE': connection_age,
    'OPTIONS': {'connect_timeout': 5,
                'options': '-c search_path=public -c lock_timeout=5000 -c statement_timeout=30000'},
}}
