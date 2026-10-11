"""Forward carry invariant enforcement without rebuilding immutable SQLite tables."""

from django.db import migrations, models


def validate_existing_carry(apps, schema_editor):
    confirmation = apps.get_model("accounts", "AccountConfirmation")
    invalid = models.Q(source_kind="USER_MANUAL", carry_from__isnull=False) | models.Q(
        source_kind="USER_CARRY_FORWARD_CONFIRMATION", carry_from__isnull=True)
    if confirmation.objects.using(schema_editor.connection.alias).filter(invalid).exists():
        # Accepted history cannot be rewritten automatically to invent a carry parent.
        raise RuntimeError("INVALID_EXISTING_ACCOUNT_CONFIRMATION_CARRY: reviewed forward repair required.")


SQL = """CREATE TRIGGER accounts_confirmation_carry_guard BEFORE INSERT ON accounts_accountconfirmation
    WHEN (NEW.source_kind='USER_MANUAL' AND NEW.carry_from_id IS NOT NULL)
      OR (NEW.source_kind='USER_CARRY_FORWARD_CONFIRMATION' AND NEW.carry_from_id IS NULL)
    BEGIN SELECT RAISE(ABORT,'INVALID_ACCOUNT_CONFIRMATION_CARRY'); END;"""


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_account_guards")]
    operations = [
        migrations.RunPython(validate_existing_carry, migrations.RunPython.noop),
        # SQLite constraint alteration would rebuild the table and lose existing immutable triggers.
        # Keep its published check plus the equivalent stricter insert guard; align model state only.
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunSQL(SQL)],
            state_operations=[
                migrations.RemoveConstraint(model_name="accountconfirmation", name="accounts_confirmation_source"),
                migrations.AddConstraint(model_name="accountconfirmation", constraint=models.CheckConstraint(
                    condition=(models.Q(source_kind="USER_MANUAL", carry_from__isnull=True)
                        | models.Q(source_kind="USER_CARRY_FORWARD_CONFIRMATION", carry_from__isnull=False)),
                    name="accounts_confirmation_source")),
            ],
        ),
    ]
