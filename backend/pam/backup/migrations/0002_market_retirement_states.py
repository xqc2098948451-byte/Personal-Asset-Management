"""Only audit status changes; PERSONAL's exact column contract is unchanged."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('backup', '0001_initial')]
    operations = [
        migrations.RemoveConstraint(model_name='backuprecord', name='backup_known_status'),
        migrations.AddConstraint(model_name='backuprecord', constraint=models.CheckConstraint(
            condition=models.Q(status__in=('RUNNING', 'READY', 'FAILED', 'RETIRING', 'RETIRED')),
            name='backup_known_status')),
    ]
