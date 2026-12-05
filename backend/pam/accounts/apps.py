from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "pam.accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.db.models.signals import pre_save
        from .holding_funding import protect_consumed_reserve
        from .models import DCADeductionRecord

        pre_save.connect(protect_consumed_reserve, sender=DCADeductionRecord,
            dispatch_uid='accounts.protect_consumed_dca_reserve')
