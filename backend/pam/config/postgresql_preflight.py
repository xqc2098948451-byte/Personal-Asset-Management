"""Verify the PostgreSQL schema before running migrated business paths."""

from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.db.migrations.loader import MigrationLoader

from pam.core.postgresql_diagnostics import Diagnostic
from pam.market.postgresql import validate_durable_connection, verify_market_capability_function
from .postgresql_production import IDENTITY_SQL, verify_postgresql_identity


def verify_local_database(*, component="web"):
    try:
        return _verify_database(Diagnostic("preflight", component))
    except DatabaseError:
        raise ValueError("PostgreSQL preflight failed. See the structured diagnostic.") from None


def verify_limited_database(*, component='web'):
    if (settings.SETTINGS_MODULE != 'pam.config.production' or not settings.PAM_PG_PRODUCTION
            or settings.ENVIRONMENT != 'isolated_linux_test'):
        raise ValueError('Limited PostgreSQL startup requires isolated production settings.')
    from pathlib import Path
    import os
    from .lifetime import validate_lifetime
    from .trial_profile import load_trial_profile
    from .trial_sources import is_all_confirmed

    config = Path(os.environ['PAM_CONFIG_ROOT'])
    validate_lifetime(config, config.parent)
    profile = load_trial_profile(config, config.parent, require_observation=True)
    if (profile.profile_sha256 != settings.PAM_PG_TRIAL_PROFILE_SHA256 or profile.schema_version != 2
            or not is_all_confirmed(profile) or profile.db_path != Path(settings.PAM_DB_PATH)
            or profile.data_root != Path(settings.PAM_PG_COLLECTION_DATA_ROOT)
            or profile.release_root != Path(os.environ['PAM_RELEASE_ROOT'])):
        raise ValueError('Limited PostgreSQL trial profile binding differs.')
    guards = verify_local_database(component=component)
    from pam.jobs.trial_runtime import validate_confirmed_source_database

    validate_confirmed_source_database(profile)
    return guards


def _verify_database(log):
    from pam.core.postgresql_guards import verify_postgresql_guards

    with log.stage("database_binding"):
        if connection.vendor != "postgresql" or connection.in_atomic_block:
            raise ValueError("The PostgreSQL preflight requires a fresh PostgreSQL transaction.")
    with log.stage("preflight_transaction"), transaction.atomic():
        with log.stage("readonly_snapshot"), connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        with connection.cursor() as cursor:
            with log.stage("server_identity"):
                cursor.execute(IDENTITY_SQL)
                config = connection.settings_dict
                verify_postgresql_identity(cursor.fetchone(), host=config['HOST'], port=config['PORT'],
                                           database=config['NAME'], user=config['USER'])
            with log.stage("role_privileges"):
                cursor.execute("""
                    SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls),
                           NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid),
                           NOT has_schema_privilege(current_user, 'public', 'CREATE'),
                           NOT has_schema_privilege(current_user, 'pam_private', 'USAGE'),
                           NOT pg_has_role(current_user, d.datdba, 'MEMBER'),
                           NOT has_database_privilege(current_user, current_database(), 'CREATE'),
                           NOT has_database_privilege(current_user, current_database(), 'TEMP'),
                           NOT EXISTS (
                               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                               WHERE n.nspname='public' AND c.relkind IN ('r','p')
                                 AND (pg_has_role(current_user, c.relowner, 'MEMBER')
                                      OR has_table_privilege(current_user, c.oid, 'TRUNCATE,TRIGGER'))
                           ),
                           NOT EXISTS (
                               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                               WHERE n.nspname='public' AND c.relkind='S'
                                 AND (c.relowner=r.oid OR has_sequence_privilege(current_user, c.oid, 'UPDATE'))
                           ),
                           NOT EXISTS (
                               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                               WHERE n.nspname IN ('public','pam_private') AND p.proowner=r.oid
                           )
                    FROM pg_roles r CROSS JOIN pg_database d
                    WHERE r.rolname=current_user AND d.datname=current_database()
                """)
                if cursor.fetchone() != (True,) * 10:
                    raise ValueError("The PostgreSQL application role can alter its protection boundary.")
            with log.stage("validated_constraints"):
                cursor.execute("""
                    SELECT conname FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
                    WHERE n.nspname='public' AND NOT convalidated LIMIT 1
                """)
                if cursor.fetchone() is not None:
                    raise ValueError("Unvalidated PostgreSQL constraint.")
        with log.stage("migration_history"):
            loader = MigrationLoader(connection)
            loader.check_consistent_history(connection)
            if loader.applied_migrations.keys() != loader.disk_migrations.keys():
                raise ValueError("The PostgreSQL migration history differs from the local code.")
        with log.stage("table_inventory"):
            expected = {
                model._meta.db_table for model in loader.project_state().apps.get_models(include_auto_created=True)
                if model._meta.can_migrate(connection)
            } | {"django_migrations"}
            if set(connection.introspection.table_names()) != expected:
                raise ValueError("The PostgreSQL table inventory differs from the migration graph.")
        with log.stage("wal_durability"):
            validate_durable_connection(connection)
        with log.stage("market_capability"):
            verify_market_capability_function(connection)
        with log.stage("guard_catalog"):
            return verify_postgresql_guards(connection)
