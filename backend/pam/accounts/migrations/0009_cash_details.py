"""Keep cash entry identity immutable while allowing revision-scoped classification."""

from django.db import migrations, models
from pam.core.immutability import immutable_sql


def drop_cash_guards(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT type,name,sql FROM sqlite_master WHERE tbl_name IN ('accounts_cashposition','accounts_cashpositionrevision') AND type IN ('trigger','index') AND sql IS NOT NULL")
        schema_editor.connection._cash_details_objects = cursor.fetchall()
        for kind, name, _ in schema_editor.connection._cash_details_objects:
            if kind != 'trigger':
                continue
            schema_editor.execute(f'DROP TRIGGER "{name}"')


def backfill_revision_kind(apps, schema_editor):
    schema_editor.execute("""UPDATE accounts_cashpositionrevision
        SET cash_kind=(SELECT cash_kind FROM accounts_cashposition
                       WHERE accounts_cashposition.id=accounts_cashpositionrevision.position_id)
        WHERE cash_kind IS NULL""")


def restore_cash_guards(apps, schema_editor):
    for table, key in (("accounts_cashposition", "id"), ("accounts_cashpositionrevision", "revision_id")):
        for statement in immutable_sql(table, key):
            schema_editor.execute(statement)
    schema_editor.execute("""CREATE TRIGGER accounts_cash_revision_guard BEFORE INSERT ON accounts_cashpositionrevision
    WHEN NEW.logical_entity_id!=NEW.position_id OR NEW.previous_revision_id=NEW.revision_id
      OR typeof(NEW.amount_minor)!='integer'
      OR NEW.cash_kind NOT IN ('EMERGENCY','INVESTMENT','PENDING_ALLOCATION')
      OR (NEW.storage_label IS NOT NULL AND
          (typeof(NEW.storage_label)!='text' OR length(NEW.storage_label)>160))
      OR NEW.cash_kind!='PENDING_ALLOCATION' AND
          (NEW.intended_asset_class IS NOT NULL OR NEW.intended_equity_bucket IS NOT NULL)
      OR NEW.as_of_date IS NULL OR NEW.source_timezone IS NOT 'Asia/Shanghai' OR NEW.calendar_id IS NOT NULL
      OR NEW.source_reference IS NOT NULL OR NEW.evidence_reference IS NOT NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_cashposition p JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE p.id=NEW.position_id AND p.owner_id=c.owner_id AND c.module='cash'
          AND c.purpose='MANUAL_CONFIRMATION_V1' AND NEW.as_of_date=c.as_of_date AND NEW.created_at=c.confirmed_at)
      OR (NEW.previous_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_cashpositionrevision p
          JOIN accounts_accountconfirmation old ON old.id=p.confirmation_id
          JOIN accounts_accountconfirmation new ON new.id=NEW.confirmation_id
          WHERE p.revision_id=NEW.previous_revision_id AND p.position_id=NEW.position_id
            AND new.published_generation>old.published_generation))
    BEGIN SELECT RAISE(ABORT,'INVALID_CASH_REVISION'); END;""")
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger','index')")
        present = {row[0] for row in cursor.fetchall()}
    for kind, name, statement in schema_editor.connection._cash_details_objects:
        if name not in present and name not in {'accounts_unique_cash_kind', 'accounts_cash_revision_guard'}:
            schema_editor.execute(statement)
    del schema_editor.connection._cash_details_objects


class Migration(migrations.Migration):
    dependencies = [("accounts", "0008_independent_dca_plan")]
    operations = [
        migrations.RunPython(drop_cash_guards, migrations.RunPython.noop),
        migrations.RemoveConstraint("cashposition", "accounts_unique_cash_kind"),
        migrations.AddField("cashpositionrevision", "cash_kind", models.CharField(max_length=18, null=True)),
        migrations.AddField("cashpositionrevision", "storage_label", models.CharField(max_length=160, null=True, blank=True)),
        migrations.RunPython(backfill_revision_kind, migrations.RunPython.noop),
        migrations.AlterField("cashpositionrevision", "cash_kind", models.CharField(max_length=18,
            choices=[(kind, kind) for kind in ("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION")])),
        migrations.AddConstraint("cashpositionrevision", models.CheckConstraint(
            condition=models.Q(cash_kind__in=("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION")),
            name="accounts_cash_revision_kind")),
        migrations.RunPython(restore_cash_guards, migrations.RunPython.noop),
    ]
