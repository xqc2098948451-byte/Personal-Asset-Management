from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pam.core"

    def ready(self):
        from pam.api.display_snapshots import connect_invalidation
        connect_invalidation()
