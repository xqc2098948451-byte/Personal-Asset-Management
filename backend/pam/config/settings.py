"""Development/test base settings; limited Linux overrides live in production.py."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

ENVIRONMENT = os.environ.get("PAM_ENVIRONMENT", "development")
if ENVIRONMENT not in {"development", "test", "isolated_linux_test", "formal"}:
    raise ImproperlyConfigured("Unsupported PAM environment.")
if ENVIRONMENT == "isolated_linux_test" and os.environ.get("DJANGO_SETTINGS_MODULE") != "pam.config.production":
    raise ImproperlyConfigured("Isolated Linux test requires pam.config.production settings.")
if ENVIRONMENT == 'formal' and os.environ.get('DJANGO_SETTINGS_MODULE') != 'pam.config.formal':
    raise ImproperlyConfigured('Formal environments require pam.config.formal settings.')

PAM_AUTH_KEY_CONFIGURED = bool(os.environ.get("PAM_SECRET_KEY"))
SECRET_KEY = os.environ.get("PAM_SECRET_KEY") or get_random_secret_key()
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
ROOT_URLCONF = "pam.config.urls"
WSGI_APPLICATION = "pam.config.wsgi.application"
BASE_DIR = Path(__file__).resolve().parents[2]
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "pam.authentication.apps.AuthenticationConfig",
    "pam.core.apps.CoreConfig",
    "pam.strategy.apps.StrategyConfig",
    "pam.accounts.apps.AccountsConfig",
    "pam.market.apps.MarketConfig",
    "pam.jobs.apps.JobsConfig",
    "pam.calculation.apps.CalculationConfig",
    "pam.history.apps.HistoryConfig",
    "pam.backup.apps.BackupConfig",
]
MIDDLEWARE = [
    "pam.core.request_logging.RequestLoggingMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "pam.authentication.middleware.SecurityHeadersMiddleware",
    "django.middleware.common.CommonMiddleware",
    "pam.authentication.middleware.AuthenticationSessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "pam.authentication.middleware.OwnerSessionMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "message": {"format": "%(message)s"},
        "waitress": {"()": "pam.core.request_logging.WaitressLogFormatter"},
    },
    "handlers": {
        "json_stdout": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout", "formatter": "message"},
        "transport_stderr": {"class": "logging.StreamHandler", "stream": "ext://sys.stderr", "formatter": "waitress"},
        "discard": {"class": "logging.NullHandler"},
    },
    "loggers": {
        "pam.http": {"handlers": ["json_stdout"], "level": "INFO", "propagate": False},
        "pam.audit": {"handlers": ["json_stdout"], "level": "INFO", "propagate": False},
        "waitress": {"handlers": ["transport_stderr"], "level": "WARNING", "propagate": False},
        # Django's request/security records can include raw paths, headers and exception details.
        "django.request": {"handlers": ["discard"], "propagate": False},
        "django.security": {"handlers": ["discard"], "propagate": False},
        "django.server": {"handlers": ["discard"], "propagate": False},
    },
}
# The legacy local and trial settings still open the original SQLite artifacts.
# Formal and rehearsal settings each supply their PostgreSQL connection directly.
_canonical_db_path = os.environ.get("PAM_DB_PATH")
_legacy_db_path = os.environ.get("PAM_AUTH_DB_PATH")
if _canonical_db_path and _legacy_db_path and Path(_canonical_db_path).resolve() != Path(_legacy_db_path).resolve():
    raise ImproperlyConfigured("PAM_DB_PATH and PAM_AUTH_DB_PATH conflict.")
# Trial PostgreSQL backup still binds to the frozen SQLite path for its restore marker.
PAM_DB_PATH = _canonical_db_path or _legacy_db_path or str(BASE_DIR.parent / "ops/local/.artifacts/auth.sqlite3")
if os.environ.get("DJANGO_SETTINGS_MODULE") not in {"pam.config.formal", "pam.config.postgresql_settings"}:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": PAM_DB_PATH,
        "OPTIONS": {
            "timeout": 5,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=DELETE; PRAGMA recursive_triggers=ON;",
        },
        "TEST": {"NAME": str(BASE_DIR.parent / "ops/local/.artifacts/auth-test.scratch.sqlite3")},
    }}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "pam.authentication.errors.csrf_failure"
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# HTTPS cookie behavior is configurable; this is not a production runtime or HTTPS Gate.
PAM_TRANSPORT_MODE = os.environ.get("PAM_TRANSPORT_MODE", "loopback_http")
if PAM_TRANSPORT_MODE not in {"loopback_http", "https"}:
    raise ImproperlyConfigured("PAM_TRANSPORT_MODE must be loopback_http or https.")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = PAM_TRANSPORT_MODE == "https"


def positive_security_value(name, default):
    try:
        value = int(os.environ.get(name, default))
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be a positive integer.") from exc
    if value <= 0:
        raise ImproperlyConfigured(f"{name} must be a positive integer.")
    return value


# Development/test defaults, not final production policy.
PAM_SESSION_IDLE_SECONDS = positive_security_value("PAM_SESSION_IDLE_SECONDS", 1800)
PAM_SESSION_ABSOLUTE_SECONDS = positive_security_value("PAM_SESSION_ABSOLUTE_SECONDS", 28800)
SESSION_COOKIE_AGE = PAM_SESSION_ABSOLUTE_SECONDS
PAM_LOGIN_ACCOUNT_LIMIT = positive_security_value("PAM_LOGIN_ACCOUNT_LIMIT", 5)
PAM_LOGIN_IP_LIMIT = positive_security_value("PAM_LOGIN_IP_LIMIT", 10)
PAM_LOGIN_COOLDOWN_SECONDS = positive_security_value("PAM_LOGIN_COOLDOWN_SECONDS", 300)
PAM_LOGIN_FAILURE_WINDOW_SECONDS = positive_security_value("PAM_LOGIN_FAILURE_WINDOW_SECONDS", 900)
PAM_HTTP_SLOW_REQUEST_MS = positive_security_value("PAM_HTTP_SLOW_REQUEST_MS", 500)
DATA_UPLOAD_MAX_MEMORY_SIZE = 32768  # Bounded complete typed strategy + preview binding.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["pam.authentication.permissions.IsOwner"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "UNAUTHENTICATED_TOKEN": None,
    "EXCEPTION_HANDLER": "pam.authentication.errors.api_exception_handler",
}
USE_TZ = True
TIME_ZONE = "Asia/Shanghai"

# Requires core.0003 and an independently supervised display snapshot worker.
_display_snapshots = os.environ.get('PAM_DISPLAY_SNAPSHOTS_ENABLED', 'false')
if _display_snapshots not in {'true', 'false'}:
    raise ImproperlyConfigured('PAM_DISPLAY_SNAPSHOTS_ENABLED must be true or false.')
PAM_DISPLAY_SNAPSHOTS_ENABLED = _display_snapshots == 'true'
