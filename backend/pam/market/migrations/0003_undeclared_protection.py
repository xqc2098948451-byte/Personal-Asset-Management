"""Fail closed for fresh and previously created foundation-only states."""
from django.db import migrations, models


def invalidate_undeclared_coverage(apps, schema_editor):
    # No business owners were integrated in the foundation migration. Preserve
    # all records/pins and require the future owner contract to declare coverage.
    apps.get_model("market", "MarketState").objects.update(protection_complete=False)


class Migration(migrations.Migration):
    dependencies = [("market", "0002_market_guards")]
    operations = [
        # This changes only the ORM default, not a database column default.
        # Avoid SQLite table rebuilding, which would break the installed guards.
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.AlterField(model_name="marketstate", name="protection_complete",
                                  field=models.BooleanField(default=False)),
        ]),
        migrations.RunPython(invalidate_undeclared_coverage),
    ]
