from django.apps import AppConfig
from django.db.backends.signals import connection_created


def install_guard(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        from .guards import allowed
        connection.connection.create_function("pam_market_allowed", 2, allowed)


class MarketConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pam.market"

    def ready(self):
        connection_created.connect(install_guard, dispatch_uid="market-connection-guard", weak=False)
