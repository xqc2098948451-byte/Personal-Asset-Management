from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0014_dca_purchase_terms')]
    operations = [migrations.AddField(model_name='bondholdingrevision', name='purchase_lots',
        field=models.JSONField(null=True, blank=True))]
