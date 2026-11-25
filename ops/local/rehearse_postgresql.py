"""Rehearse SQLite data transfer and unconditional immutability on loopback PostgreSQL."""

import argparse
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, time
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from uuid import UUID


IMMUTABLE_STATEMENT = re.compile(
    r'CREATE TRIGGER\s+(?:"(?P<quoted>[a-z0-9_]+)"|(?P<plain>[a-z0-9_]+))'
    r'\s+BEFORE\s+(?P<event>UPDATE|DELETE)\s+ON\s+'
    r'(?:"(?P<table_quoted>[a-z0-9_]+)"|(?P<table_plain>[a-z0-9_]+))'
    r"\s+BEGIN\s+SELECT\s+RAISE\(ABORT,\s*'IMMUTABLE_RECORD'\);\s+END;?",
    re.IGNORECASE,
)
IMMUTABLE_FUNCTION = """BEGIN
    RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'IMMUTABLE_RECORD';
END;"""
JOB_GUARD_STATEMENT = re.compile(
    r'CREATE TRIGGER\s+(?P<name>jobs_[a-z0-9_]+)\s+BEFORE\s+(?P<event>UPDATE|DELETE)'
    r'\s+ON\s+(?P<table>jobs_[a-z0-9_]+)(?:\s+WHEN\s+(?P<condition>.*?))?'
    r"\s+BEGIN\s+SELECT\s+RAISE\(ABORT,\s*'(?P<message>[a-z ]+)'\);\s+END;?",
    re.DOTALL,
)


def encode(value):
    if isinstance(value, datetime):
        return {"datetime": value.isoformat(timespec="microseconds")}
    if isinstance(value, (date, time, Decimal, UUID)):
        return {type(value).__name__: str(value)}
    if isinstance(value, (bytes, memoryview)):
        return {"bytes": bytes(value).hex()}
    raise TypeError(f"Unsupported comparison type {type(value).__name__}")


def json_items(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON object keys")
    return result


def normalized_json(value):
    if isinstance(value, dict):
        return ["object", [(key, normalized_json(item)) for key, item in sorted(value.items())]]
    if isinstance(value, list):
        return ["array", [normalized_json(item) for item in value]]
    if isinstance(value, Decimal):
        return ["number", *value.as_integer_ratio()]
    return value


def json_fingerprint(value):
    if value is None:
        return None  # SQL NULL; JSON null is encoded as the string "null".
    parsed = json.loads(value, parse_float=Decimal, parse_int=Decimal,
                        parse_constant=Decimal, object_pairs_hook=json_items)
    return normalized_json(parsed)


def model_columns(model):
    from django.db.models import JSONField

    return tuple((field, isinstance(field, JSONField)) for field in model._meta.local_concrete_fields)


def rows(model, alias, columns, *, progress=None):
    from django.db.models import TextField
    from django.db.models.functions import Cast

    fields = (Cast(field.attname, TextField()) if json_field else field.attname
              for field, json_field in columns)
    from itertools import batched

    values = model._base_manager.using(alias).order_by().values_list(*fields).iterator(chunk_size=500)
    for batch in batched(values, 500):
        if progress is not None:
            progress()
        yield from batch


def fingerprints(values, columns):
    return Counter(
        sha256(json.dumps(
            [json_fingerprint(value) if json_field else value
             for (_, json_field), value in zip(columns, row, strict=True)],
            sort_keys=True, default=encode, allow_nan=False,
        ).encode()).digest()
        for row in values
    )


def copy_model(model, target, *, progress=None):
    from itertools import batched

    fields = model_columns(model)
    quote = target.ops.quote_name
    columns = ", ".join(quote(field.column) for field, _ in fields)
    placeholders = ", ".join("%s::jsonb" if json_field else "%s" for _, json_field in fields)
    statement = f"INSERT INTO {quote(model._meta.db_table)} ({columns}) VALUES ({placeholders})"
    with target.cursor() as cursor:
        for batch in batched(rows(model, "default", fields, progress=progress), 500):
            cursor.executemany(statement, [
                tuple(value if json_field else field.get_db_prep_save(value, target)
                      for (field, json_field), value in zip(fields, row, strict=True))
                for row in batch
            ])


def sqlite_inventory(source, models):
    from django.db.models import BooleanField
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(source)
    executor.loader.check_consistent_history(source)
    if executor.loader.applied_migrations.keys() - executor.loader.disk_migrations.keys():
        raise ValueError("SQLite fixture contains unknown migration records")
    if executor.migration_plan(executor.loader.graph.leaf_nodes()):
        raise ValueError("SQLite fixture has unapplied migrations")
    expected = {
        model._meta.db_table: {field.column for field in model._meta.local_concrete_fields}
        for model in models
    }
    with source.cursor() as cursor:
        if set(source.introspection.table_names(cursor)) != expected.keys() | {"django_migrations"}:
            raise ValueError("SQLite fixture tables differ from the final migration model state")
        for table, columns in expected.items():
            cursor.execute("SELECT name FROM pragma_table_xinfo(%s)", [table])
            if {name for (name,) in cursor.fetchall()} != columns:
                raise ValueError(f"SQLite fixture columns differ from the migration state: {table}")
        for model in models:
            table = source.ops.quote_name(model._meta.db_table)
            for field in model._meta.local_concrete_fields:
                if isinstance(field, BooleanField):
                    column = source.ops.quote_name(field.column)
                    cursor.execute(
                        f"SELECT 1 FROM {table} WHERE {column} IS NOT NULL AND "
                        f"(typeof({column}) != 'integer' OR {column} NOT IN (0, 1)) LIMIT 1"
                    )
                    if cursor.fetchone():
                        raise ValueError(f"SQLite fixture contains an invalid boolean: {table}.{column}")
        if cursor.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite fixture failed integrity_check")
        if cursor.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("SQLite fixture has foreign key errors")
        cursor.execute("SELECT tbl_name, name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY rowid DESC")
        triggers = cursor.fetchall()
    return triggers


def unconditional_immutability(triggers):
    for table, name, sql in triggers:
        match = IMMUTABLE_STATEMENT.fullmatch(sql)
        if match is None:
            continue
        if (name != (match["quoted"] or match["plain"]) or len(name) > 63
                or table != (match["table_quoted"] or match["table_plain"])):
            raise ValueError("Unexpected rehearsal trigger identifier")
        yield table, name, match["event"].upper()


def verify_immutability(target, guards, verify_only):
    with target.cursor() as cursor:
        if not verify_only:
            cursor.execute(
                "CREATE FUNCTION public.pam_rehearsal_immutable() RETURNS trigger "
                f"LANGUAGE plpgsql AS $guard${IMMUTABLE_FUNCTION}$guard$"
            )
            quote = target.ops.quote_name
            for table, name, event in guards:
                cursor.execute(
                    f"CREATE TRIGGER {quote(name)} BEFORE {event} ON public.{quote(table)} "
                    "FOR EACH ROW EXECUTE FUNCTION public.pam_rehearsal_immutable()"
                )
        cursor.execute("""
            SELECT event_object_table, trigger_name, event_manipulation, action_timing,
                   action_orientation, action_statement
            FROM information_schema.triggers WHERE trigger_schema='public'
              AND event_object_table NOT LIKE 'jobs_%'
        """)
        expected = {(*row, "BEFORE", "ROW", "EXECUTE FUNCTION pam_rehearsal_immutable()") for row in guards}
        if set(cursor.fetchall()) != expected:
            raise ValueError("Rehearsal trigger inventory differs")
        cursor.execute("""
            SELECT c.relname, t.tgname, t.tgtype FROM pg_trigger t
            JOIN pg_class c ON c.oid = t.tgrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname='public' AND NOT t.tgisinternal AND t.tgenabled='O'
              AND c.relname NOT LIKE 'jobs_%'
              AND t.tgqual IS NULL AND t.tgattr::text='' AND t.tgnargs=0
              AND t.tgfoid='public.pam_rehearsal_immutable()'::regprocedure
        """)
        expected_types = {(table, name, 19 if event == "UPDATE" else 11) for table, name, event in guards}
        if set(cursor.fetchall()) != expected_types:
            raise ValueError("Rehearsal trigger activation differs")
        cursor.execute("""
            SELECT p.prosrc, l.lanname, p.prosecdef, p.prorettype::regtype::text
            FROM pg_proc p JOIN pg_language l ON l.oid=p.prolang
            WHERE p.oid='public.pam_rehearsal_immutable()'::regprocedure
        """)
        body, language, elevated, result_type = cursor.fetchone()
        if " ".join(body.split()) != " ".join(IMMUTABLE_FUNCTION.split()) or (
            language, elevated, result_type
        ) != ("plpgsql", False, "trigger"):
            raise ValueError("Rehearsal trigger function differs")


def scheduler_guards(target, triggers, verify_only):
    """Exercise the current job trigger family on the rehearsal schema only."""
    statements = [(table, name, " ".join(sql.split())) for table, name, sql in triggers
                  if table.startswith("jobs_")]
    if sha256(json.dumps(statements, separators=(",", ":")).encode()).hexdigest() != (
        "124e07391945ae6dee69c8a9526e5f564be636f8afaf190ab9f405faf33cd3f4"
    ):
        raise ValueError("Rehearsal scheduler trigger source differs from jobs.0002")
    matches = [JOB_GUARD_STATEMENT.fullmatch(sql) for _, _, sql in statements]
    if any(match is None for match in matches):
        raise ValueError("Rehearsal scheduler trigger does not match the expected SQL form")
    with target.cursor() as cursor:
        for match in matches:
            table, name, event, condition, message = match.group(
                "table", "name", "event", "condition", "message"
            )
            predicate = condition or "TRUE"
            predicate = re.sub(
                r"OLD\.(generation|version|config_version) \+ 1",
                r"OLD.\1::numeric + 1", predicate,
            )
            body = f"""BEGIN
                IF ({predicate}) THEN
                    RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = '{message}';
                END IF;
                RETURN {'OLD' if event == 'DELETE' else 'NEW'};
            END;"""
            if not verify_only:
                cursor.execute(
                    f"CREATE FUNCTION public.{name}() RETURNS trigger LANGUAGE plpgsql AS $guard${body}$guard$"
                )
                cursor.execute(
                    f"CREATE TRIGGER {name} BEFORE {event} ON public.{table} "
                    f"FOR EACH ROW EXECUTE FUNCTION public.{name}()"
                )
            cursor.execute("""
                SELECT c.relname, t.tgtype, p.prosrc FROM pg_trigger t
                JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
                JOIN pg_proc p ON p.oid=t.tgfoid JOIN pg_language l ON l.oid=p.prolang
                WHERE n.nspname='public' AND t.tgname=%s AND NOT t.tgisinternal
                  AND t.tgenabled='O' AND t.tgqual IS NULL AND t.tgattr::text='' AND t.tgnargs=0
                  AND t.tgfoid=%s::regprocedure AND NOT p.prosecdef AND l.lanname='plpgsql'
            """, [name, f"public.{name}()"])
            found = cursor.fetchall()
            if len(found) != 1 or found[0][:2] != (table, 19 if event == "UPDATE" else 11):
                raise ValueError("Rehearsal scheduler trigger activation differs")
            if " ".join(found[0][2].split()) != " ".join(body.split()):
                raise ValueError("Rehearsal scheduler trigger function differs")
        cursor.execute("""
            SELECT c.relname, t.tgname FROM pg_trigger t
            JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND NOT t.tgisinternal AND left(c.relname, 5)='jobs_'
        """)
        if set(cursor.fetchall()) != {(match["table"], match["name"]) for match in matches}:
            raise ValueError("Rehearsal scheduler trigger inventory differs")
    return len(matches)


def check_sequences(source, target, models, verify_only):
    with source.cursor() as old, target.cursor() as new:
        old.execute("SELECT name, seq FROM sqlite_sequence")
        high_water = dict(old.fetchall())
        for model in models:
            field = model._meta.pk
            if field.get_internal_type() not in {"AutoField", "BigAutoField", "SmallAutoField"}:
                continue
            table = model._meta.db_table
            quoted_table = target.ops.quote_name(table)
            quoted_column = target.ops.quote_name(field.column)
            new.execute("SELECT pg_get_serial_sequence(%s, %s)", [quoted_table, field.column])
            sequence = new.fetchone()[0]
            if sequence is None:
                raise ValueError(f"Missing rehearsal sequence: {table}")
            new.execute(f"SELECT MAX({quoted_column}) FROM {quoted_table}")
            last_id = max(new.fetchone()[0] or 0, high_water.get(table, 0))
            expected = (max(last_id, 1), last_id > 0)
            if not verify_only:
                new.execute("SELECT setval(%s::regclass, %s, %s)", [sequence, *expected])
            namespace, name = sequence.split(".", 1)
            if not re.fullmatch(r"[a-z0-9_]+", namespace) or not re.fullmatch(r"[a-z0-9_]+", name):
                raise ValueError(f"Unexpected rehearsal sequence name: {table}")
            new.execute(f"SELECT last_value, is_called FROM {namespace}.{name}")
            if new.fetchone() != expected:
                raise ValueError(f"Rehearsal sequence reconciliation failed: {table}")


def transfer_migration_history(source, target, verify_only):
    from django.db.migrations.recorder import MigrationRecorder

    old = MigrationRecorder(source)
    new = MigrationRecorder(target)
    fields = ("id", "app", "name", "applied")
    baseline = list(old.migration_qs.order_by("id").values_list(*fields))
    if not verify_only:
        new.ensure_schema()
        new.migration_qs.bulk_create(new.Migration(**dict(zip(fields, row, strict=True))) for row in baseline)
        with target.cursor() as cursor:
            cursor.execute(
                "SELECT setval(pg_get_serial_sequence('public.django_migrations','id'), %s, true)",
                [baseline[-1][0]],
            )
    if list(new.migration_qs.order_by("id").values_list(*fields)) != baseline:
        raise ValueError("Rehearsal migration history differs.")


def configure_runtime_role(target, *, formal_role=None):
    from psycopg import sql

    name = formal_role if formal_role is not None else os.environ['PAM_PG_RUNTIME_ROLE']
    pattern = r'pam_formal_[a-z0-9_]{1,48}' if formal_role is not None else r'pam_rehearsal_[a-z0-9_]{1,32}'
    if not re.fullmatch(pattern, name):
        raise ValueError("Unexpected rehearsal runtime role name.")
    role = sql.Identifier(name)
    database = sql.Identifier(target.settings_dict["NAME"])
    with target.cursor() as cursor:
        cursor.execute("""
            SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls),
                   NOT pg_has_role(r.oid, d.datdba, 'MEMBER')
            FROM pg_roles r CROSS JOIN pg_database d WHERE r.rolname=%s AND d.datname=current_database()
        """, [name])
        if cursor.fetchone() != (True, True):
            raise ValueError("Unexpected rehearsal runtime role privileges.")
        for command in (
            sql.SQL("REVOKE CONNECT, TEMP ON DATABASE {} FROM PUBLIC").format(database),
            sql.SQL("REVOKE CONNECT, TEMP ON DATABASE {} FROM {}").format(database, role),
            sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC"),
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role),
            sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}").format(role),
            sql.SQL("REVOKE INSERT, UPDATE, DELETE ON public.django_migrations FROM {}").format(role),
            sql.SQL("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {}").format(role),
            sql.SQL("REVOKE ALL ON public.django_migrations_id_seq FROM {}").format(role),
        ):
            cursor.execute(command)
        cursor.execute("SELECT has_database_privilege(%s, current_database(), 'CONNECT')", [name])
        if cursor.fetchone() != (False,):
            raise ValueError("Unexpected rehearsal runtime role connection before write admission.")
        if formal_role is not None:
            for table in ('managed_accounts_managedaccountevent', 'managed_accounts_managedstrategyactivation'):
                cursor.execute(sql.SQL('REVOKE UPDATE, DELETE ON public.{} FROM {}').format(sql.Identifier(table), role))
            cursor.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(database, role))


def copy_and_reconcile(source, models, target, triggers, verify_only, runtime=False, *, progress=None):
    from django.db import transaction

    expected_tables = {model._meta.db_table for model in models}
    if runtime:
        expected_tables.add("django_migrations")
    with transaction.atomic(using="rehearsal"):
        if verify_only:
            with target.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        if set(target.introspection.table_names()) != (expected_tables if verify_only else set()):
            raise ValueError("Expected an empty target for copy or exactly the rehearsed tables for verification")
        if not verify_only:
            with target.schema_editor() as editor:
                for model in models:
                    if not model._meta.auto_created:
                        editor.create_model(model)
            with target.cursor() as cursor:
                cursor.execute("SET CONSTRAINTS ALL DEFERRED")
            for model in models:
                copy_model(model, target, progress=progress)
            target.check_constraints()
        counts = reconcile(models, progress=progress)
        if progress is not None:
            progress()
        check_sequences(source, target, models, verify_only)
        if runtime:
            from pam.core.postgresql_guards import install_postgresql_guards, verify_postgresql_guards
            from pam.market.postgresql import install_market_capability_function, verify_market_capability_function

            if verify_only:
                verify_market_capability_function(target)
            else:
                install_market_capability_function(target)
            apply_guards = verify_postgresql_guards if verify_only else install_postgresql_guards
            guard_count = apply_guards(target, source_triggers=triggers)
            if guard_count != len(triggers):
                raise ValueError("Rehearsal full protection inventory differs.")
            transfer_migration_history(source, target, verify_only)
            if not verify_only:
                configure_runtime_role(target)
            return counts, guard_count, None
        guards = tuple(unconditional_immutability(triggers))
        verify_immutability(target, guards, verify_only)
        jobs = scheduler_guards(target, triggers, verify_only)
        return counts, len(guards), jobs


def reconcile(models, *, progress=None):
    counts = {}
    for model in models:
        columns = model_columns(model)
        source = fingerprints(rows(model, "default", columns, progress=progress), columns)
        if source != fingerprints(rows(model, "rehearsal", columns, progress=progress), columns):
            raise ValueError(f"Row reconciliation failed for {model._meta.db_table}")
        counts[model._meta.db_table] = source.total()
    return counts


def rehearse(source_path, name, port, verify_only, runtime=False, *, source_kind="synthetic", progress=None):
    import django
    from django.conf import settings

    source_path = source_path.resolve(strict=True)
    frozen_site = (source_kind == "site_frozen" and os.name == "posix" and os.getuid() == 1006
                   and source_path == Path("/home/pamtest/pam-wu040/data/sqlite/pam-test.sqlite3")
                   and source_path.stat().st_mode & 0o222 == 0)
    if not source_path.is_file() or not (source_path.name.endswith(".scratch.sqlite3") or frozen_site):
        raise ValueError("Supply the isolated synthetic .scratch.sqlite3 fixture")
    os.environ["DJANGO_SETTINGS_MODULE"] = "pam.config.settings"
    os.environ["PAM_ENVIRONMENT"] = "test"
    os.environ.pop("PAM_AUTH_DB_PATH", None)
    os.environ["PAM_DB_PATH"] = source_path.as_uri() + "?mode=ro"
    settings.DATABASES["default"]["OPTIONS"] = {"init_command": "PRAGMA query_only=ON;"}
    if runtime:
        settings.PAM_PG_CAPABILITY_KEY = os.environ["PAM_PG_CAPABILITY_KEY"]
    settings.DATABASES["rehearsal"] = deepcopy(settings.DATABASES["default"])
    settings.DATABASES["rehearsal"].update(
        ENGINE="django.db.backends.postgresql",
        HOST="127.0.0.1",
        PORT=port,
        NAME=name,
        USER="pam_lab",
        PASSWORD=os.environ["PGPASSWORD"],
        OPTIONS={
            "hostaddr": "127.0.0.1",
            "options": "-c search_path=public -c statement_timeout=30000 -c lock_timeout=5000",
        },
    )
    django.setup()
    from django.db import connections, transaction

    source, target = connections["default"], connections["rehearsal"]
    source.ensure_connection()
    with target.cursor() as cursor:
        cursor.execute("SELECT host(inet_server_addr()), current_database(), current_user")
        if cursor.fetchone() != ("127.0.0.1", name, "pam_lab"):
            raise ValueError("Unexpected rehearsal database identity")
    with transaction.atomic(using="default"):
        return rehearse_snapshot(source, target, verify_only, runtime, source_kind=source_kind, progress=progress)


def rehearse_snapshot(source, target, verify_only, runtime=False, *, source_kind="synthetic", progress=None):
    from django.db.migrations.loader import MigrationLoader

    model_state = MigrationLoader(source).project_state()
    models = sorted(
        (model for model in model_state.apps.get_models(include_auto_created=True)
         if model._meta.can_migrate(target)),
        key=lambda model: model._meta.db_table,
    )
    triggers = sqlite_inventory(source, models)
    counts, guard_count, job_guards = copy_and_reconcile(source, models, target, triggers, verify_only, runtime,
                                                        progress=progress)
    return {
        "kind": f"{source_kind}_{'restore_reconciliation' if verify_only else 'data_copy'}",
        "tables": len(counts),
        "rows": sum(counts.values()),
        "nonempty_tables": sum(count > 0 for count in counts.values()),
        "per_table_rows": counts,
        "translated_immutable_record_update_delete_triggers": None if runtime else guard_count,
        "translated_scheduler_triggers": job_guards,
        "full_protection_catalog_count": guard_count if runtime else None,
        "source_sqlite_triggers": len(triggers),
        "runtime_compatibility_verified": False,
        "sqlite_trigger_inventory": [{"table": table, "name": name} for table, name, _ in triggers],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite_fixture", type=Path)
    parser.add_argument("postgres_database")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--runtime", action="store_true", help="Install and verify the complete runtime guard catalog.")
    args = parser.parse_args()
    if not re.fullmatch(r"pam_rehearsal_[a-z0-9_]{1,32}", args.postgres_database):
        parser.error("PostgreSQL database must have a pam_rehearsal_ name")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    try:
        result = rehearse(args.sqlite_fixture, args.postgres_database, 55432, args.verify_only, args.runtime)
    except Exception as error:
        # PostgreSQL constraint details can include row data. Only report sanitized metadata.
        detail = str(error) if type(error) is ValueError and str(error).startswith((
            "Supply the isolated", "SQLite fixture", "Row reconciliation", "Expected an empty",
            "Missing rehearsal", "Unexpected rehearsal", "Rehearsal ", "Duplicate JSON"
        )) else getattr(error.__cause__, "sqlstate", None)
        print(f"Rehearsal failed: {type(error).__name__} {detail or ''}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
