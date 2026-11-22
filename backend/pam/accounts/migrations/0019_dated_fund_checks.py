import django.db.models.deletion
import pam.core.models
import pam.core.values
import uuid
from django.db import migrations, models
from pam.core.immutability import immutable_sql

OUTCOME_GUARDS = (
    """CREATE TRIGGER zz_accounts_dated_resolution_guard BEFORE INSERT ON accounts_investmentresolution
       WHEN EXISTS(SELECT 1 FROM accounts_datedfundcheck WHERE preview_id=NEW.preview_id)
       BEGIN SELECT RAISE(ABORT,'completed preview cannot be abandoned'); END""",
    """CREATE TRIGGER zz_accounts_dated_preview_guard BEFORE INSERT ON accounts_datedfundcheck
       WHEN EXISTS(SELECT 1 FROM accounts_investmentresolution WHERE preview_id=NEW.preview_id)
       OR EXISTS(SELECT 1 FROM accounts_accountconfirmation WHERE preview_id=NEW.preview_id)
       BEGIN SELECT RAISE(ABORT,'preview already resolved'); END""",
    """CREATE TRIGGER zz_accounts_dated_confirmation_guard BEFORE INSERT ON accounts_accountconfirmation
       WHEN EXISTS(SELECT 1 FROM accounts_datedfundcheck WHERE preview_id=NEW.preview_id)
       BEGIN SELECT RAISE(ABORT,'preview already resolved'); END""",
)


def grant_evidence_access(connection):
    """Use the previous check table's non-owner grantees, scoped to read/append."""
    from psycopg import sql
    privileges = """
        SELECT a.grantee, r.rolname, a.privilege_type, a.is_grantable
        FROM pg_catalog.pg_class c
        CROSS JOIN LATERAL pg_catalog.aclexplode(coalesce(c.relacl, pg_catalog.acldefault('r', c.relowner))) a
        LEFT JOIN pg_catalog.pg_roles r ON r.oid = a.grantee
        WHERE c.oid = %s::regclass AND a.grantee <> c.relowner
    """
    with connection.cursor() as cursor:
        cursor.execute(privileges, ['public.accounts_fundcalculationcheck'])
        expected = {(oid, name, right, False) for oid, name, right, _ in cursor.fetchall()
                    if oid and name and right in ('SELECT', 'INSERT')}
        for _, name, right, _ in sorted(expected):
            cursor.execute(sql.SQL('GRANT {} ON public.accounts_datedfundcheck TO {}').format(
                sql.SQL(right), sql.Identifier(name)))
        cursor.execute(privileges, ['public.accounts_datedfundcheck'])
        if set(cursor.fetchall()) != expected:
            raise ValueError('Unexpected privileges on the new historical fund check table')


def protect_evidence(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        from pam.core.postgresql_guards import install_dated_fund_guards
        install_dated_fund_guards(schema_editor.connection)
        grant_evidence_access(schema_editor.connection)
    elif schema_editor.connection.vendor == 'sqlite':
        # Earlier SQLite table rebuilds recreate triggers alphabetically. Match
        # their peer order on fresh installs and upgrades of an existing database.
        for sql in sorted((*immutable_sql('accounts_datedfundcheck'), *OUTCOME_GUARDS)):
            schema_editor.execute(sql)
    else:
        raise ValueError('Unsupported fund check storage backend')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0018_investment_resolution'),
    ]

    operations = [
        migrations.CreateModel(
            name='DatedFundCheck',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('as_of_date', models.DateField()),
                ('preview_id', models.UUIDField(unique=True)),
                ('idempotency_key', models.CharField(max_length=128)),
                ('content_hash', models.CharField(max_length=64)),
                ('request_hash', models.CharField(max_length=64)),
                ('published_generation', models.PositiveBigIntegerField()),
                ('payload', models.JSONField()),
                ('payload_hash', models.CharField(max_length=64)),
                ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
                ('anchor_revision', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='accounts.holdingrevision')),
                ('holding', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='accounts.holding')),
            ],
            options={
                'indexes': [models.Index(fields=['holding', 'as_of_date'], name='dated_fund_check_day')],
                'constraints': [models.UniqueConstraint(fields=('holding', 'idempotency_key'), name='dated_fund_check_key')],
            },
        ),
        migrations.RunPython(protect_evidence),
    ]
