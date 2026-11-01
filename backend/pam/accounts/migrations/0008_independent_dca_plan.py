"""Allow a fund plan to exist without manufacturing a holding fact."""

from importlib import import_module

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def drop_plan_guards(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (name LIKE 'accounts_dcaplan_%' OR name='accounts_dca_revision_guard')")
        for (name,) in cursor.fetchall():
            schema_editor.execute(f'DROP TRIGGER "{name}"')


def backfill(apps, schema_editor):
    Plan = apps.get_model('accounts', 'DCAPlan')
    for plan in Plan.objects.select_related('holding').all():
        Plan.objects.filter(pk=plan.pk).update(owner_id=plan.holding.owner_id,
            module=plan.holding.module, fund_id=plan.holding.fund_id)


def restore_plan_guards(apps, schema_editor):
    old = import_module('pam.accounts.migrations.0002_account_guards')
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
        present = {row[0] for row in cursor.fetchall()}
    for statement in old.SQL:
        if statement.startswith(('CREATE TRIGGER "accounts_dcaplan_', 'CREATE TRIGGER "accounts_dcaplanrevision_')) and (
            statement.split('"')[1] not in present):
            schema_editor.execute(statement)
    schema_editor.execute("""CREATE TRIGGER accounts_dca_revision_guard BEFORE INSERT ON accounts_dcaplanrevision
    WHEN NEW.logical_entity_id!=NEW.plan_id OR NEW.previous_revision_id=NEW.revision_id
      OR typeof(NEW.amount_minor)!='integer' OR NEW.active NOT IN (0,1) OR typeof(NEW.active)!='integer'
      OR NEW.as_of_date IS NULL OR NEW.source_timezone IS NOT 'Asia/Shanghai'
      OR NEW.source_reference IS NOT NULL OR NEW.evidence_reference IS NOT NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_dcaplan p
          LEFT JOIN accounts_holding h ON h.id=p.holding_id
          JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE p.id=NEW.plan_id AND p.owner_id=c.owner_id AND p.module=c.module
          AND (p.holding_id IS NULL OR (h.owner_id=p.owner_id AND h.module=p.module
              AND h.fund_id=p.fund_id AND h.archived_at IS NULL))
          AND NEW.as_of_date=c.as_of_date AND NEW.created_at=c.confirmed_at
          AND (c.purpose='MANUAL_CONFIRMATION_V1' OR
              (c.purpose='HOLDING_ARCHIVE_V1' AND p.holding_id IS NOT NULL AND NEW.active=0)))
      OR (NEW.previous_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_dcaplanrevision p
          JOIN accounts_accountconfirmation old ON old.id=p.confirmation_id
          JOIN accounts_accountconfirmation new ON new.id=NEW.confirmation_id
          WHERE p.revision_id=NEW.previous_revision_id AND p.plan_id=NEW.plan_id
            AND new.published_generation>old.published_generation))
    BEGIN SELECT RAISE(ABORT,'INVALID_DCA_REVISION'); END;""")


class Migration(migrations.Migration):
    dependencies = [('accounts', '0007_cash_guards'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.RunPython(drop_plan_guards, migrations.RunPython.noop),
        migrations.AddField('dcaplan', 'owner', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
        migrations.AddField('dcaplan', 'module', models.CharField(max_length=6, null=True)),
        migrations.AddField('dcaplan', 'fund', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to='accounts.fundinstrument')),
        migrations.RunPython(backfill, migrations.RunPython.noop),
        migrations.AlterField('dcaplan', 'holding', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='dca_plan', to='accounts.holding')),
        migrations.AlterField('dcaplan', 'owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
        migrations.AlterField('dcaplan', 'module', models.CharField(max_length=6, choices=[('equity', 'equity'), ('gold', 'gold')])),
        migrations.AlterField('dcaplan', 'fund', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='accounts.fundinstrument')),
        migrations.AddConstraint('dcaplan', models.UniqueConstraint(fields=('owner', 'module', 'fund'), name='accounts_unique_dca_fund')),
        migrations.RunPython(restore_plan_guards, migrations.RunPython.noop),
    ]
