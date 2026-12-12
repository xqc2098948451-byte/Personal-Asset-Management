from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('strategy', '0009_reserve_horizon')]
    operations = [
        migrations.AddIndex(
            model_name='fmsasnapshot',
            index=models.Index(fields=['fetched_at', 'id'], name='fmsa_fetched_id_idx'),
        ),
    ]
