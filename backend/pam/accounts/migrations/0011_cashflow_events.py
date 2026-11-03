"""Add the UDR-015 cash book without rewriting any historical cash facts."""
import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import pam.core.models
import pam.core.values
from pam.core.immutability import immutable_sql


KINDS = ('BASELINE', 'INCOME', 'EXPENSE', 'BALANCE_CHECK', 'SALARY',
         'SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN', 'SIMULATED_INVESTMENT', 'RECONCILE_INVESTMENT', 'CANCEL_SIMULATION')
MAX = 9223372036854775807


class Migration(migrations.Migration):
    dependencies = [('accounts', '0010_remove_cashposition_accounts_cash_kind_and_more'),
                    migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name='CashflowEvent', fields=[
        ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
        ('kind', models.CharField(max_length=24, choices=[(kind, kind) for kind in KINDS])),
        ('as_of_date', pam.core.models.BusinessDateField()),
        ('amount_minor', models.BigIntegerField()),
        ('label', models.CharField(max_length=160, null=True, blank=True)),
        ('actual_revision_id', models.UUIDField(null=True, blank=True)),
        ('idempotency_key', models.CharField(max_length=128)),
        ('request_hash', models.CharField(max_length=64)),
        ('published_generation', models.BigIntegerField()),
        ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
        ('owner', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT)),
        ('simulation', models.ForeignKey(to='accounts.cashflowevent', on_delete=django.db.models.deletion.PROTECT,
                                        null=True, blank=True)),
        ('plan', models.ForeignKey(to='accounts.dcaplan', on_delete=django.db.models.deletion.PROTECT, null=True, blank=True)),
        ('plan_revision', models.ForeignKey(to='accounts.dcaplanrevision', on_delete=django.db.models.deletion.PROTECT, null=True, blank=True)),
    ], options={'ordering': ('published_generation',), 'constraints': [
        models.UniqueConstraint(fields=('owner', 'idempotency_key'), name='accounts_cashflow_key'),
        models.UniqueConstraint(fields=('owner', 'published_generation'), name='accounts_cashflow_generation'),
        models.UniqueConstraint(fields=('simulation',), condition=models.Q(simulation__isnull=False),
                                name='accounts_cashflow_settlement'),
        models.UniqueConstraint(fields=('owner', 'actual_revision_id'), condition=models.Q(actual_revision_id__isnull=False),
                                name='accounts_cashflow_actual'),
        models.UniqueConstraint(fields=('plan', 'as_of_date'), condition=models.Q(kind='SIMULATED_INVESTMENT'),
                                name='accounts_cashflow_simulated_date'),
        models.CheckConstraint(condition=models.Q(kind__in=KINDS), name='accounts_cashflow_kind'),
        models.CheckConstraint(condition=models.Q(amount_minor__gte=0, amount_minor__lte=MAX), name='accounts_cashflow_amount'),
        models.CheckConstraint(condition=models.Q(published_generation__gt=0, published_generation__lte=MAX),
                               name='accounts_cashflow_generation_bounds'),
        models.CheckConstraint(condition=(models.Q(kind='RECONCILE_INVESTMENT', simulation__isnull=False,
                                                   actual_revision_id__isnull=False)
            | models.Q(kind='CANCEL_SIMULATION', simulation__isnull=False, actual_revision_id__isnull=True)
            | ~models.Q(kind__in=('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION')) & models.Q(simulation__isnull=True, actual_revision_id__isnull=True)),
                               name='accounts_cashflow_reference_shape'),
    ]}), *[migrations.RunSQL(statement) for statement in immutable_sql('accounts_cashflowevent')],
    migrations.RunSQL('''CREATE TRIGGER accounts_cashflow_exact BEFORE INSERT ON accounts_cashflowevent
      WHEN typeof(NEW.amount_minor)!='integer' OR typeof(NEW.published_generation)!='integer'
      OR (NEW.plan_id IS NOT NULL AND NOT EXISTS(
        SELECT 1 FROM accounts_dcaplan p JOIN accounts_dcaplanrevision r ON r.plan_id=p.id
          WHERE p.id=NEW.plan_id AND p.owner_id=NEW.owner_id AND r.revision_id=NEW.plan_revision_id))
      OR (NEW.simulation_id IS NOT NULL AND NOT EXISTS(
        SELECT 1 FROM accounts_cashflowevent s WHERE s.id=NEW.simulation_id
          AND s.owner_id=NEW.owner_id AND s.kind='SIMULATED_INVESTMENT'
          AND s.amount_minor=NEW.amount_minor AND s.as_of_date<=NEW.as_of_date
          AND s.published_generation<NEW.published_generation))
      BEGIN SELECT RAISE(ABORT,'INVALID_CASHFLOW_EVENT'); END;''')]
