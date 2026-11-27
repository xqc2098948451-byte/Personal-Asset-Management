from django.db import migrations, models


def _owned_by(column, parent, *, key='id', owner_column='owner_id'):
    return f'{column} IN (SELECT {key} FROM {parent} WHERE {owner_column} = @owner@)'


# Frozen SQL predicates, ordered child before parent. Shared entities such as
# instruments, market inputs and the baseline strategy are outside this graph.
_RUN = _owned_by('run_id', 'calculation_valuationrun')
_ASSESSMENT = f'SELECT id FROM calculation_riskassessment WHERE {_RUN}'
_HOLDING_REVISION = _owned_by('holding_id', 'accounts_holding')
_PLAN = _owned_by('plan_id', 'accounts_dcaplan')
_STRATEGY = _owned_by('strategy_version_id', 'strategy_strategyversion', owner_column='created_by_id')
_OWNER = 'owner_id = @owner@'


def _pin_reference(namespace, table, predicate):
    return (f"(owner_id = '{namespace}' AND replace(reference, '-', '') IN "
            f"(SELECT replace(CAST(id AS text), '-', '') FROM {table} WHERE {predicate}))")


_PRIVATE_PINS = ' OR '.join((
    _pin_reference('WU021_VALUATION_CURRENT', 'calculation_inputcapture', _OWNER),
    _pin_reference('WU021_EXACT_REPLAY', 'calculation_exactreplayevidence', _RUN),
    _pin_reference('WU023_HISTORICAL_EVIDENCE', 'history_historicalreplayevidence', _OWNER),
))

PURGE_PLAN = (
    ('market_pinrelease', f'"group" IN (SELECT "group" FROM market_retentionpin WHERE {_PRIVATE_PINS})'),
    ('market_retentionpin', _PRIVATE_PINS),
    ('history_historicalevidencerelease', _owned_by('evidence_id', 'history_historicalreplayevidence')),
    ('history_snapshotamendment', _OWNER),
    ('history_monthlysnapshotitem', _owned_by('snapshot_id', 'history_monthlysnapshot')),
    ('history_historicalreportitem', _owned_by('report_id', 'history_historicalreport')),
    ('history_historicalreplayevidence', _OWNER),
    ('calculation_resolvedriskevent', f'new_assessment_id IN ({_ASSESSMENT})'),
    ('history_monthlysnapshot', _OWNER),
    ('calculation_finding', f'assessment_id IN ({_ASSESSMENT})'),
    ('calculation_currentassessment', _OWNER),
    ('accounts_investmentsettlement', _OWNER),
    ('calculation_riskassessment', _RUN),
    ('calculation_exactreplayevidence', _RUN),
    ('calculation_calculatedmetric', _RUN),
    ('accounts_dcadeductionrecord', _PLAN),
    ('accounts_cashflowevent', _OWNER),
    ('calculation_valuationrun', _OWNER),
    ('calculation_captureclosure', _owned_by('capture_id', 'calculation_inputcapture')),
    ('accounts_fundcalculationcheck',
     f'holding_revision_id IN (SELECT revision_id FROM accounts_holdingrevision WHERE {_HOLDING_REVISION})'),
    ('accounts_datedfundcheck', _HOLDING_REVISION),
    ('accounts_dcaplanrevision', _PLAN),
    ('accounts_dcacashbinding', _PLAN),
    ('strategy_strategyparameter', _STRATEGY),
    ('strategy_strategyactivation', _STRATEGY),
    ('strategy_goaldefinition', _STRATEGY),
    ('managed_accounts_managedstrategyactivation', _OWNER),
    ('calculation_inputcapture', _OWNER),
    ('managed_accounts_managedaccountevent', 'account_id = @owner@ OR actor_id = @owner@'),
    ('history_reportamendment', _OWNER),
    ('backup_restoretestrecord',
     f"{_OWNER} OR (owner_id IS NULL AND {_owned_by('backup_id', 'backup_backuprecord')})"),
    ('backup_backuplease', _owned_by('record_id', 'backup_backuprecord')),
    ('accounts_holdingrevision', _HOLDING_REVISION),
    ('accounts_dcaplan', _OWNER),
    ('accounts_cashpositionrevision', _owned_by('position_id', 'accounts_cashposition')),
    ('accounts_bondholdingrevision', _owned_by('holding_id', 'accounts_bondholding')),
    ('strategy_strategyversion', 'created_by_id = @owner@'),
    ('managed_accounts_managedaccount', 'user_id = @owner@'),
    ('history_historycorrectionrun', _OWNER),
    ('history_historicalreport', _OWNER),
    ('core_displaysnapshot', _OWNER),
    ('core_coreaudit', 'actor_id = @owner@'),
    ('core_apimutationreceipt', _OWNER),
    ('backup_backuprecord', _OWNER),
    ('auth_user_user_permissions', 'user_id = @owner@'),
    ('auth_user_groups', 'user_id = @owner@'),
    ('accounts_investmentresolution', _OWNER),
    ('accounts_holding', _OWNER),
    ('accounts_financialstaterevision', _OWNER),
    ('accounts_cashposition', _OWNER),
    ('accounts_bondholding', _OWNER),
    ('accounts_accountconfirmation', _OWNER),
    ('auth_user', 'id = @owner@'),
)


def _purge_steps():
    tables = {table for table, _ in PURGE_PLAN}
    for table, predicate in PURGE_PLAN:
        # Every relation is explicitly public, including subqueries.
        for parent in tables:
            predicate = predicate.replace(f'FROM {parent} ', f'FROM public.{parent} ')
        predicate = predicate.replace('@owner@', 'target_owner_id')
        yield f"""
        IF EXISTS (SELECT FROM public.{table} WHERE {predicate}) THEN
            SELECT jsonb_object_agg(tgname, tgenabled) INTO trigger_modes
            FROM pg_catalog.pg_trigger WHERE tgrelid = 'public.{table}'::regclass AND NOT tgisinternal;
            IF trigger_modes IS NOT NULL THEN
                ALTER TABLE public.{table} DISABLE TRIGGER USER;
            END IF;
            DELETE FROM public.{table} WHERE {predicate};
            IF trigger_modes IS NOT NULL THEN
                ALTER TABLE public.{table} ENABLE TRIGGER USER;
                FOR trigger_name, trigger_mode IN
                    SELECT key, value FROM jsonb_each_text(trigger_modes) WHERE value <> 'O'
                LOOP
                    EXECUTE format('ALTER TABLE public.{table} %s TRIGGER %I',
                                   CASE trigger_mode WHEN 'D' THEN 'DISABLE'
                                     WHEN 'R' THEN 'ENABLE REPLICA' ELSE 'ENABLE ALWAYS' END,
                                   trigger_name);
                END LOOP;
            END IF;
        END IF;"""


INSTALL_PURGE = [
    'CREATE SCHEMA IF NOT EXISTS pam_private',
    'REVOKE ALL ON SCHEMA pam_private FROM PUBLIC',
    f"""
    CREATE FUNCTION pam_private.purge_managed_account(target_owner_id bigint) RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog, public AS $purge$
    DECLARE trigger_modes jsonb; trigger_name text; trigger_mode text;
    BEGIN
        -- Same writer lock as the PostgreSQL guard contract.
        PERFORM pg_advisory_xact_lock(734091729156225713);
        PERFORM 1 FROM public.managed_accounts_managedaccount
            WHERE user_id = target_owner_id AND role = 'INVESTOR' AND state = 'DISABLED' FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Purge requires a disabled investor' USING ERRCODE = 'check_violation';
        END IF;
        -- Keep FK triggers active and drain their events before re-enabling user triggers.
        SET CONSTRAINTS ALL IMMEDIATE;
        {''.join(_purge_steps())}
    END;
    $purge$
    """,
    'REVOKE ALL ON FUNCTION pam_private.purge_managed_account(bigint) FROM PUBLIC',
    # Formal preflight forbids runtime USAGE on pam_private.
    """
    CREATE FUNCTION public.pam_purge_managed_account(bigint) RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path TO pg_catalog, pg_temp
    AS $purge$ SELECT pam_private.purge_managed_account($1) $purge$
    """,
    'REVOKE ALL ON FUNCTION public.pam_purge_managed_account(bigint) FROM PUBLIC',
    """
    DO $grant$
    BEGIN
        IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'pam_formal_application') THEN
            GRANT EXECUTE ON FUNCTION pam_private.purge_managed_account(bigint) TO pam_formal_application;
            GRANT EXECUTE ON FUNCTION public.pam_purge_managed_account(bigint) TO pam_formal_application;
        END IF;
    END;
    $grant$
    """,
]


class PostgreSQLRunSQL(migrations.RunSQL):
    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == 'postgresql':
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == 'postgresql':
            super().database_backwards(app_label, schema_editor, from_state, to_state)


class Migration(migrations.Migration):
    dependencies = [('managed_accounts', '0001_initial')]

    operations = [
        migrations.AddField('managedaccount', 'note', models.CharField(blank=True, default='', max_length=120)),
        migrations.AddField('managedaccount', 'reset_digest',
                            models.CharField(blank=True, max_length=64, null=True, unique=True)),
        migrations.AddField('managedaccount', 'reset_expires_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddConstraint('managedaccount', models.CheckConstraint(name='managed_account_reset_state', condition=(
            models.Q(reset_digest__isnull=True, reset_expires_at__isnull=True)
            | models.Q(state='ACTIVE', role='INVESTOR', reset_digest__isnull=False, reset_expires_at__isnull=False)
        ))),
        PostgreSQLRunSQL(INSTALL_PURGE, [
            'DROP FUNCTION public.pam_purge_managed_account(bigint)',
            'DROP FUNCTION pam_private.purge_managed_account(bigint)',
        ]),
    ]
