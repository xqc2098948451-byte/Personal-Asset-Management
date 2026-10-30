"""One explicit request URLconf; all frozen production settings stay unchanged."""
import os
import django
from django.core.handlers.wsgi import WSGIHandler


class BondPublicHandler(WSGIHandler):
    def resolve_request(self, request):
        if request.path_info == '/api/v1/bonds/market-data/':
            request.urlconf = 'bond_public_urls'
        return super().resolve_request(request)


def create_application():
    if os.environ.get('DJANGO_SETTINGS_MODULE') != 'pam.config.production':
        raise ValueError('FROZEN_PRODUCTION_SETTINGS_REQUIRED')
    # Same initialization as django.core.wsgi.get_wsgi_application; the original
    # production module performs every environment/storage/auth/TLS check.
    django.setup(set_prefix=False)
    return BondPublicHandler()
