"""PostgreSQL implementation of transaction-bound market write capabilities."""

from hashlib import sha256
from contextlib import contextmanager
import hmac
import json
import re

from django.conf import settings
from django.db import transaction


FUNCTION_BODY = """
    SELECT COALESCE((
        SELECT CASE WHEN capability->>'mac' = encode(public.hmac(
            convert_to(pg_backend_pid()::text || ':' || pg_current_xact_id()::text || ':' ||
                (capability->>'operations'), 'UTF8'), key, 'sha256'), 'hex')
          THEN EXISTS (
                SELECT 1 FROM jsonb_array_elements((capability->>'operations')::jsonb) AS item(entry)
                WHERE entry = jsonb_build_array(operation, identity)
            )::integer
          ELSE 0 END
        FROM pam_private.market_capability_key
        CROSS JOIN LATERAL (
            SELECT NULLIF(current_setting('pam.market_capability', true), '')::jsonb AS capability
        ) AS session_data
        WHERE singleton
    ), 0)
"""


def install_market_capability_function(connection):
    key = settings.PAM_PG_CAPABILITY_KEY
    if connection.vendor != "postgresql" or not connection.in_atomic_block or not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("PostgreSQL capability installation requires an explicit guarded database transaction.")
    with connection.cursor() as cursor:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public")
        cursor.execute("CREATE SCHEMA pam_private")
        cursor.execute("REVOKE ALL ON SCHEMA pam_private FROM PUBLIC")
        cursor.execute("""
            CREATE TABLE pam_private.market_capability_key (
                singleton boolean PRIMARY KEY CHECK (singleton),
                key bytea NOT NULL CHECK (octet_length(key) = 32)
            )
        """)
        cursor.execute("INSERT INTO pam_private.market_capability_key VALUES (true, %s)", [bytes.fromhex(key)])
        cursor.execute(
            "CREATE FUNCTION public.pam_market_allowed(operation text, identity text) RETURNS integer "
            "LANGUAGE sql SECURITY DEFINER SET search_path TO pg_catalog, pg_temp "
            f"AS $pam${FUNCTION_BODY}$pam$"
        )
    verify_market_capability_function(connection)


def verify_market_capability_function(connection):
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT prosrc, prosecdef, proconfig FROM pg_proc
            WHERE oid = 'public.pam_market_allowed(text,text)'::regprocedure
        """)
        row = cursor.fetchone()
        if row is None or row[0] != FUNCTION_BODY or row[1:] != (True, ["search_path=pg_catalog, pg_temp"]):
            raise ValueError("PostgreSQL market capability function differs.")
        cursor.execute("SELECT public.pam_market_allowed('verify-default', 'verify-default')")
        if cursor.fetchone() != (0,):
            raise ValueError("PostgreSQL market capabilities must default to deny.")
        if connection.in_atomic_block:
            with transaction.atomic(using=connection.alias):
                put_capabilities(connection, {("verify-exact", "verify-identity")})
                cursor.execute("""
                    SELECT public.pam_market_allowed('verify-exact', 'verify-identity'),
                           public.pam_market_allowed('verify-identity', 'verify-exact')
                """)
                if cursor.fetchone() != (1, 0):
                    raise ValueError("PostgreSQL market capability key or exact operation binding differs.")
                put_capabilities(connection, ())


def put_capabilities(connection, operations):
    if not connection.in_atomic_block:
        raise ValueError("Market capabilities require the publishing transaction.")
    key = bytes.fromhex(settings.PAM_PG_CAPABILITY_KEY)
    value = json.dumps(sorted(operations), separators=(",", ":"), ensure_ascii=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_backend_pid(), pg_current_xact_id()::text")
        pid, transaction_id = cursor.fetchone()
        mac = hmac.new(key, f"{pid}:{transaction_id}:{value}".encode("ascii"), sha256).hexdigest()
        cursor.execute("SELECT set_config('pam.market_capability', %s, true)",
                       [json.dumps({"operations": value, "mac": mac}, separators=(",", ":"))])


def validate_durable_connection(connection):
    """Require synchronous local WAL durability for source/body boundaries."""
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT current_setting('fsync'), current_setting('synchronous_commit'),
                   current_setting('full_page_writes'), current_setting('session_replication_role'),
                   pg_is_in_recovery()
        """)
        fsync, commit, pages, role, recovery = cursor.fetchone()
    if (fsync, pages, role, recovery) != ("on", "on", "origin", False) or commit not in {
        "on", "local", "remote_write", "remote_apply",
    }:
        raise ValueError("DURABLE_POSTGRESQL_UNPROVEN")


@contextmanager
def lock_body_storage(connection):
    """Coordinate the database-specific body store with a session-scoped lock."""
    import time

    if connection.in_atomic_block or not connection.get_autocommit():
        raise ValueError("Body coordination requires autocommit.")
    # The dedicated connection keeps the lock through rollback/reconnects of
    # the application connection while files and prepared intents are reconciled.
    from pam.core.postgresql_diagnostics import Diagnostic

    diagnostic = Diagnostic("body_storage", "database")
    parameters = {**connection.get_connection_params(), "application_name": diagnostic.transaction_tag}
    try:
        lock_connection = connection.Database.connect(**parameters)
    except connection.Database.Error as error:
        diagnostic.emit("storage_connect", "FAILED", error=error)
        raise
    backend_pid = lock_connection.info.backend_pid
    try:
        lock_connection.autocommit = True
        lock_id = 734091729156225715
        started = time.monotonic()
        deadline = started + 5
        blocker = None
        waiting = False
        while not lock_connection.execute("SELECT pg_try_advisory_lock(%s)", [lock_id]).fetchone()[0]:
            if not waiting:
                waiting = True
                from pam.core.postgresql_guards import advisory_lock_holder
                try:
                    with lock_connection.cursor() as cursor:
                        blocker = advisory_lock_holder(cursor, lock_id)
                except connection.Database.Error:
                    pass
            if time.monotonic() >= deadline:
                diagnostic.emit("storage_lock", "FAILED", elapsed_ms=int((time.monotonic() - started) * 1000),
                                backend_pid=backend_pid, blocker=blocker)
                raise ValueError("BODY_COORDINATION_BUSY")
            time.sleep(0.01)
        acquired = time.monotonic()
        if waiting:
            diagnostic.emit("storage_lock", "WAITED", elapsed_ms=int((acquired - started) * 1000),
                            backend_pid=backend_pid, blocker=blocker)
        try:
            yield
        finally:
            elapsed = int((time.monotonic() - acquired) * 1000)
            if elapsed >= 250:
                diagnostic.emit("storage_hold", "SLOW", elapsed_ms=elapsed,
                                backend_pid=backend_pid)
    finally:
        lock_connection.close()
