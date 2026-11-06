from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts','0013_fund_calculation_check')]
    operations = [migrations.AddField(model_name='dcaplanrevision',name='purchase_terms',
                                     field=models.JSONField(null=True,blank=True))]
