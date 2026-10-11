"""Development/test bootstrap. Production configuration is not authorized."""

import os

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

ENVIRONMENT = os.environ.get("PAM_ENVIRONMENT", "development")
if ENVIRONMENT not in {"development", "test"}:
    raise ImproperlyConfigured("WU-001 supports development/test only.")

SECRET_KEY = os.environ.get("PAM_SECRET_KEY") or get_random_secret_key()
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
ROOT_URLCONF = "pam.config.urls"
WSGI_APPLICATION = "pam.config.wsgi.application"
INSTALLED_APPS = ["rest_framework"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
# No application database or migrations in WU-001. SQLite smoke uses temporary files.
DATABASES = {"default": {"ENGINE": "django.db.backends.dummy"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
}
USE_TZ = True
TIME_ZONE = "Asia/Shanghai"
