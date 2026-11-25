import os

from django.core.wsgi import get_wsgi_application
from django.conf import settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
application = get_wsgi_application()
if settings.SETTINGS_MODULE in ('pam.config.postgresql_settings', 'pam.config.formal'):
    from .postgresql_preflight import verify_local_database

    verify_local_database()
elif getattr(settings, 'PAM_PG_PRODUCTION', False):
    from .postgresql_preflight import verify_limited_database

    verify_limited_database()
