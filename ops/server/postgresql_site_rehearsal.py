"""Stage and reconcile the original site's SQLite data on the same host."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys


SITE = Path("/home/pamtest/pam-wu040")
RELEASE = Path(__file__).resolve().parents[2]
RUNTIME = SITE / "runtime/postgresql-16.15-rehearsal"
PACKAGES = RUNTIME / "packages"
BIN = PACKAGES / "usr/lib/postgresql/16/bin"
LIB = PACKAGES / "usr/lib/x86_64-linux-gnu"
PRIVATE = SITE / "data/postgresql-16.15"
CLUSTER = PRIVATE / "cluster"
SOCKET = PRIVATE / "socket"
SOURCE = SITE / "data/sqlite/pam-test.sqlite3"
PROOF = PRIVATE / "initial-proof"
ROLE = "pam_rehearsal_app"
DATABASE = "pam_rehearsal_live"
RESTORE_DATABASE = "pam_rehearsal_site_restore"
PRIVATE_LIMIT = 6 * 1024**3
FREE_LIMIT = 10 * 1024**3
MIB = 1024**2
START = datetime.fromisoformat("2026-10-29T16:08:51.590327+00:00")
END = datetime.fromisoformat("2026-11-29T16:08:51.590327+00:00")


def require(condition, code):
    if not condition:
        raise ValueError(code)


def guarded_file(path, *, private=False):
    require(not any(part.is_symlink() for part in (path, *path.parents)), "LINKED_INPUT")
    info = path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1,
            "UNEXPECTED_FILE")
    require(not private or info.st_mode & 0o077 == 0, "PRIVATE_FILE_MODE")
    return path


def private_value(name):
    value = guarded_file(PRIVATE / name, private=True).read_text()
    require(len(value) == 64 and all(c in "0123456789abcdef" for c in value), "PRIVATE_VALUE_FORMAT")
    return value


def systemctl(*arguments):
    return subprocess.check_output(
        ["/usr/bin/systemctl", "--user", *arguments], timeout=12, text=True,
    ).strip()


def private_bytes():
    from pam.config.storage_guard import directory_bytes

    data_bytes = directory_bytes(SITE / "data", allowed_socket=SOCKET / ".s.PGSQL.55432")
    return data_bytes + sum(directory_bytes(SITE / name) for name in ("config", "secrets"))


def check_capacity(reserve, *, private_limit=PRIVATE_LIMIT):
    used, free = private_bytes(), shutil.disk_usage(SITE).free
    require(used + reserve < private_limit and free - reserve >= FREE_LIMIT, "STAGING_CAPACITY")
    return {"private_bytes": used, "free_bytes": free, "reserved_bytes": reserve}


def check_lifetime():
    stop = SITE / "config/STOP_REQUESTED"
    require(not stop.exists() and not stop.is_symlink(), "TRIAL_STOP_PRESENT")
    record = json.loads(guarded_file(SITE / "config/test-lifetime.json", private=True).read_bytes())
    require(record.get("test_root") == str(SITE)
            and datetime.fromisoformat(record["starts_at"]) == START
            and datetime.fromisoformat(record["expires_at"]) == END
            and START <= datetime.now(timezone.utc) < END, "TRIAL_LIFETIME")


def check_live():
    check_lifetime()
    for unit in ("pam-web.service", "pam-scheduler.service", "pam-caddy.service", "pam-test-expiry.timer"):
        require(systemctl("is-active", unit) == "active", "TRIAL_SERVICE_UNAVAILABLE")
    for unit in ("pam-trial-backup-check.service", "pam-trial-restore-check.service"):
        state = systemctl("show", unit, "--property=ActiveState", "--value")
        require(state in {"inactive", "failed"}, "TRIAL_MAINTENANCE_ACTIVE")
    require(not (SOCKET / ".s.PGSQL.55432").exists(), "LIVE_POSTGRESQL_SOCKET_PRESENT")


def check_frozen():
    check_lifetime()
    require(guarded_file(SOURCE, private=True).stat().st_mode & 0o222 == 0, "SQLITE_NOT_FROZEN")
    for unit in ("pam-web.service", "pam-caddy.service", "pam-scheduler.service",
                 "pam-intraday-reference.service", "pam-intraday-reference.timer",
                 "pam-display-account.service", "pam-display-public.service", "pam-display-system.service",
                 "pam-trial-backup-check.service", "pam-trial-restore-check.service", "pam-trial-collection.slice"):
        require(systemctl("show", unit, "--property=ActiveState", "--value") in {"inactive", "failed"},
                "SQLITE_WRITER_ACTIVE")
    require(systemctl("is-active", "pam-test-expiry.timer") == "active", "TRIAL_EXPIRY_NOT_ARMED")


def check_paused_for_estimate():
    check_lifetime()
    for unit in ("pam-scheduler.service", "pam-intraday-reference.service", "pam-intraday-reference.timer",
                 "pam-trial-collection.slice", "pam-trial-backup-check.service",
                 "pam-trial-restore-check.service"):
        require(systemctl("show", unit, "--property=ActiveState", "--value") in {"inactive", "failed"},
                "COLLECTION_OR_MAINTENANCE_ACTIVE")
    require(systemctl("is-active", "pam-test-expiry.timer") == "active", "TRIAL_EXPIRY_NOT_ARMED")


def check_daily_split_capacity():
    from pam.config.storage_guard import approved_code_bytes, budget_allowed
    from pam.config.trial_resource_policy import expected_manifest, install_policy, install_postgresql_storage_policy

    check_lifetime()
    require(guarded_file(SITE / "config/PG_COLLECTION_PAUSED", private=True).is_file(), "COLLECTION_PAUSE_MISSING")
    install_policy(expected_manifest())
    install_postgresql_storage_policy(SITE / "config", rehearsal=True)
    capacity = dict(code_bytes=approved_code_bytes(SITE), private_bytes=private_bytes(),
                    free_bytes=shutil.disk_usage(SITE).free)
    require(budget_allowed(**capacity), "STAGING_CAPACITY")
    return {"state": "CAPACITY_ALLOWED", **capacity}


def write_private(path, value):
    from ops.local.postgresql_backup import write_file

    write_file(path, value.encode())


def connect(database="postgres"):
    import psycopg
    from ops.local.postgresql_backup import PG_CONFIG, PG_OPTIONS

    require(database in {"postgres", DATABASE, RESTORE_DATABASE}, "OPERATOR_DATABASE")
    os.environ["PGPASSWORD"] = private_value("operator.private")
    connection = psycopg.connect(dbname=database, **PG_CONFIG, password=os.environ["PGPASSWORD"],
                                 options=PG_OPTIONS, sslmode="disable", gssencmode="disable",
                                 connect_timeout=5, autocommit=True)
    try:
        require(connection.execute("SELECT current_setting('data_directory'), current_user").fetchone()
                == (str(CLUSTER), "pam_lab"), "CLUSTER_PATH")
    except BaseException:
        connection.close()
        raise
    return connection


def prepare(log):
    source = guarded_file(SOURCE)
    with log.stage("staging_capacity"):
        # Include the source snapshot, cluster base/WAL and a target roughly as large as SQLite.
        capacity = check_capacity(2 * source.stat().st_size + 72 * MIB)
        require(not PRIVATE.exists() and not PRIVATE.is_symlink(), "STAGING_DIRECTORY_EXISTS")
    with log.stage("initialize_distinct_cluster"):
        PRIVATE.mkdir(mode=0o700)
        SOCKET.mkdir(mode=0o700)
        for name in ("operator.private", "application.private", "capability.private"):
            write_private(PRIVATE / name, secrets.token_hex(32))
        result = subprocess.run(
            [BIN / "initdb", "-D", CLUSTER, "-U", "pam_lab", "--encoding=UTF8", "--locale=C.UTF-8",
             "--data-checksums", "--auth=scram-sha-256", f"--pwfile={PRIVATE / 'operator.private'}"],
            env={**os.environ, "LD_LIBRARY_PATH": str(LIB)}, capture_output=True, timeout=55,
        )
        result.check_returncode()
    with log.stage("pin_server_settings"):
        configuration = """
listen_addresses = '127.0.0.1'
port = 55432
unix_socket_directories = ''
unix_socket_permissions = 0700
max_connections = 16
shared_buffers = '48MB'
work_mem = '2MB'
maintenance_work_mem = '16MB'
min_wal_size = '32MB'
max_wal_size = '64MB'
max_slot_wal_keep_size = '32MB'
checkpoint_timeout = '2min'
wal_compression = 'on'
jit = off
log_destination = 'stderr'
log_min_messages = fatal
log_min_error_statement = panic
log_error_verbosity = terse
log_statement = 'none'
log_parameter_max_length = 0
log_parameter_max_length_on_error = 0
"""
        write_private(CLUSTER / "pam.conf", configuration)
        with (CLUSTER / "postgresql.conf").open("a") as handle:
            handle.write("\ninclude = 'pam.conf'\n")
            handle.flush()
            os.fsync(handle.fileno())
        write_private(PRIVATE / "settings-ready", "postgresql-16.15\n")
    return {"state": "PREPARED", **capacity}


def import_snapshot(log):
    from psycopg import sql
    from ops.local.postgresql_backup import (
        admission_receipt, hash_file, inventory, json_bytes, runtime_role_state,
        snapshot, sqlite_check, write_file,
    )
    from ops.local.rehearse_postgresql import rehearse
    from contextlib import closing
    import sqlite3

    guarded_file(PRIVATE / "settings-ready", private=True)
    source = guarded_file(SOURCE)
    with log.stage("staging_capacity"):
        check_capacity(2 * source.stat().st_size + 22 * MIB)
        require(not PROOF.exists(), "STAGING_PROOF_EXISTS")
        PROOF.mkdir(mode=0o700)
    with log.stage("online_sqlite_snapshot"):
        frozen = PROOF / "original.scratch.sqlite3"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=2)) as old:
            with closing(sqlite3.connect(frozen)) as new:
                old.backup(new, pages=512, sleep=0.05, progress=snapshot_progress())
        sqlite_check(frozen)
        frozen_hash = hash_file(frozen)
        check_capacity(source.stat().st_size + 22 * MIB)
    with log.stage("create_isolated_database"):
        with connect() as operator:
            operator.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                                     "NOREPLICATION NOBYPASSRLS PASSWORD {}").format(
                sql.Identifier(ROLE), sql.Literal(private_value("application.private"))))
            operator.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(DATABASE)))
            operator.execute(sql.SQL("REVOKE CONNECT,TEMP ON DATABASE {} FROM PUBLIC").format(
                sql.Identifier(DATABASE)))
    os.environ["PAM_PG_RUNTIME_ROLE"] = ROLE
    os.environ["PAM_PG_CAPABILITY_KEY"] = private_value("capability.private")
    with log.stage("copy_and_compare_every_table"):
        # A bulk import can temporarily retain WAL beyond max_wal_size. On
        # retry, stage only when there is room for that growth and the old site.
        check_capacity(source.stat().st_size + 160 * MIB)
        migrated = rehearse(frozen, DATABASE, 55432, False, True, source_kind="site_snapshot",
                            progress=stage_progress())
    with log.stage("verify_rollback_boundary"):
        require(hash_file(frozen) == frozen_hash, "FROZEN_SQLITE_CHANGED")
        with connect(DATABASE) as operator, snapshot(operator):
            role, can_connect = runtime_role_state(operator, ROLE)
            require(not can_connect and admission_receipt(operator) is None, "PREMATURE_WRITE_ADMISSION")
            verified = inventory(operator)
        result = {
            "state": "SITE_SNAPSHOT_RECONCILED",
            "tables": migrated["tables"],
            "rows": migrated["rows"],
            "guard_catalog": migrated["full_protection_catalog_count"],
            "postgresql_rows_including_internal": verified["rows"],
            "rollback": "SQLITE_ORIGINAL_REMAINS_ACTIVE",
            "pg_runtime_connect": False,
            "sqlite_snapshot_bytes": frozen.stat().st_size,
            "runtime_role_oid": role["oid"],
        }
        write_file(PROOF / "reconciliation.json", json_bytes(result))
    return result


def copy_frozen(log):
    from psycopg import sql
    from ops.local.postgresql_backup import admission_receipt, hash_file, json_bytes, runtime_role_state, write_file
    from ops.local.rehearse_postgresql import rehearse

    receipt_path = PRIVATE / "frozen-copy.json"
    require(not receipt_path.exists(), "FROZEN_COPY_ALREADY_RECORDED")
    require((PRIVATE / "original-intents-reconciled.json").is_file(), "ORIGINAL_EVIDENCE_PENDING")
    with log.stage("pin_frozen_sqlite"):
        digest = hash_file(SOURCE)
        check_capacity(150 * MIB)
    with log.stage("replace_only_unadmitted_rehearsal_database"):
        with connect(DATABASE) as old:
            require(not runtime_role_state(old, ROLE)[1] and admission_receipt(old) is None,
                    "PREMATURE_WRITE_ADMISSION")
        with connect() as operator:
            operator.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(DATABASE)))
            operator.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(DATABASE)))
            operator.execute(sql.SQL("REVOKE CONNECT,TEMP ON DATABASE {} FROM PUBLIC").format(
                sql.Identifier(DATABASE)))
    os.environ["PAM_PG_RUNTIME_ROLE"] = ROLE
    os.environ["PAM_PG_CAPABILITY_KEY"] = private_value("capability.private")
    with log.stage("copy_frozen_sqlite_and_reconcile"):
        migrated = rehearse(SOURCE, DATABASE, 55432, False, True, source_kind="site_frozen",
                            progress=stage_progress())
    with log.stage("verify_frozen_rollback_boundary"):
        check_frozen()
        require(hash_file(SOURCE) == digest, "FROZEN_SQLITE_CHANGED")
        with connect(DATABASE) as database:
            require(admission_receipt(database) is None and not runtime_role_state(database, ROLE)[1],
                    "PREMATURE_WRITE_ADMISSION")
        result = {"state": "FROZEN_SQLITE_RECONCILED", "tables": migrated["tables"], "rows": migrated["rows"],
                  "guard_catalog": migrated["full_protection_catalog_count"], "sqlite_sha256": digest,
                  "pg_runtime_connect": False}
        write_file(receipt_path, json_bytes(result))
    return result


def check_recovery(log, *, frozen=False):
    """Recover the database from ciphertext and independently verify the referenced body store."""
    from time import monotonic, sleep
    from psycopg import sql
    from ops.local.postgresql_backup import (
        AGE_HEADER, admission_receipt, body_inventory, body_path, connection_args, empty_target,
        hash_file, inventory, json_bytes, runtime_role_state, snapshot, write_file,
    )

    proof = PRIVATE / ("frozen-database-recovery" if frozen else "database-recovery-proof")
    age = PACKAGES / "usr/bin/age"
    age_keygen = PACKAGES / "usr/bin/age-keygen"
    cipher = proof / "database.dump.age"
    key = proof / "temporary-identity"
    body_root = SITE / "data/raw-bodies"
    baseline = json.loads(guarded_file(PRIVATE / "frozen-copy.json" if frozen else
                                       PROOF / "reconciliation.json", private=True).read_bytes())
    require(baseline["state"] == ("FROZEN_SQLITE_RECONCILED" if frozen else "SITE_SNAPSHOT_RECONCILED"),
            "MIGRATION_RECEIPT")
    if frozen:
        require(hash_file(SOURCE) == baseline["sqlite_sha256"], "FROZEN_SQLITE_CHANGED")
    with log.stage("restore_capacity"):
        capacity = check_capacity(252 * MIB)
        require(not proof.exists() and not proof.is_symlink(), "RECOVERY_PROOF_EXISTS")
        proof.mkdir(mode=0o700)
    credentials = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    credentials.update(PGPASSWORD=private_value("operator.private"), PGHOSTADDR="127.0.0.1",
                       PGCONNECT_TIMEOUT="5", PGSSLMODE="disable", PGGSSENCMODE="disable",
                       LD_LIBRARY_PATH=str(LIB))

    def terminate(process):
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)

    def watch(process, timeout, error_code):
        deadline = monotonic() + timeout
        try:
            while process.poll() is None:
                check_lifetime()
                require(monotonic() < deadline, "RECOVERY_COMMAND_TIMEOUT")
                # Stop this operation before encroaching on the old runtime's storage.
                check_capacity(52 * MIB)
                require(not cipher.exists() or cipher.stat().st_size < 60 * MIB, "RECOVERY_CIPHER_LIMIT")
                sleep(0.35)
            require(process.returncode == 0, error_code)
        finally:
            terminate(process)

    created = False
    recipient = json.loads(guarded_file(SITE / "config/trial-profile.json", private=True).read_bytes())["backup"]["recipient"]
    try:
        with log.stage("fence_and_fingerprint_migrated_data"), connect(DATABASE) as db, snapshot(db):
            _, can_connect = runtime_role_state(db, ROLE)
            require(not can_connect and admission_receipt(db) is None, "PREMATURE_WRITE_ADMISSION")
            with log.stage("verify_evidence_write_intents"):
                pending = db.execute("""SELECT count(*) FROM public.market_rawbodywriteintent
                    WHERE state IN ('PREPARED', 'BLOCKED_INTEGRITY')""").fetchone()[0]
                if pending:
                    write_file(proof / "blocked.json", json_bytes({
                        "state": "RECOVERY_BLOCKED", "reason": "NONTERMINAL_BODY_WRITE_INTENTS",
                        "nonterminal_intents": pending,
                    }))
                    raise ValueError("NONTERMINAL_BODY_WRITE_INTENTS")
            state = inventory(db)
            bodies = body_inventory(db)
        with log.stage("verify_local_evidence_bodies"):
            for identity, size in bodies.items():
                path = guarded_file(body_root / body_path(identity))
                require(path.stat().st_size == size and hash_file(path) == identity, "BODY_INTEGRITY")
        with log.stage("encrypt_native_database_dump"):
            subprocess.run([age_keygen, "-o", key], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=8, env=credentials)
            test_recipient = subprocess.check_output([age_keygen, "-y", key], timeout=8, env=credentials,
                                                     stderr=subprocess.DEVNULL).decode().strip()
            # pg_dump already compresses the custom archive. Stream it to age and keep no plaintext dump.
            with subprocess.Popen([BIN / "pg_dump", *connection_args(DATABASE), "--format=custom"],
                                  env=credentials, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as dump:
                try:
                    with subprocess.Popen([age, "-r", recipient, "-r", test_recipient, "-o", cipher], stdin=dump.stdout,
                                          env=credentials, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL) as encrypt:
                        dump.stdout.close()
                        watch(encrypt, 150, "RECOVERY_ENCRYPT_FAILED")
                        require(dump.wait(timeout=20) == 0, "RECOVERY_DUMP_FAILED")
                finally:
                    terminate(dump)
            with guarded_file(cipher, private=True).open("rb") as encrypted:
                require(encrypted.read(len(AGE_HEADER)) == AGE_HEADER and cipher.stat().st_size < 60 * MIB,
                        "RECOVERY_CIPHER_LIMIT")
            cipher_hash = hash_file(cipher)
        with log.stage("create_empty_recovery_database"):
            with connect() as operator:
                operator.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(RESTORE_DATABASE)))
                created = True
                operator.execute(sql.SQL("REVOKE CONNECT,TEMP ON DATABASE {} FROM PUBLIC").format(
                    sql.Identifier(RESTORE_DATABASE)))
            with connect(RESTORE_DATABASE) as target:
                empty_target(target)
        with log.stage("restore_ciphertext_to_independent_database"):
            with subprocess.Popen([age, "-d", "-i", key, cipher], env=credentials, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as decrypt:
                try:
                    # pg_restore supports a custom archive from stdin. Preserve the original catalog and ACLs.
                    command = [BIN / "pg_restore", *connection_args(RESTORE_DATABASE), "--single-transaction",
                               "--exit-on-error"]
                    with subprocess.Popen(command, env=credentials, stdin=decrypt.stdout,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as restore:
                        decrypt.stdout.close()
                        watch(restore, 210, "RECOVERY_RESTORE_FAILED")
                        require(decrypt.wait(timeout=10) == 0, "RECOVERY_DECRYPT_FAILED")
                finally:
                    terminate(decrypt)
        with log.stage("reconcile_recovered_catalog_and_rows"):
            with connect(RESTORE_DATABASE) as target, snapshot(target):
                require(inventory(target) == state and body_inventory(target) == bodies,
                        "RESTORED_DATA_OR_CATALOG_DIFFERS")
            with connect(DATABASE) as source, snapshot(source):
                require(inventory(source) == state and not runtime_role_state(source, ROLE)[1],
                        "STAGED_DATABASE_CHANGED")
            require(hash_file(cipher) == cipher_hash, "RECOVERY_CIPHER_CHANGED")
        result = {"state": "REAL_DATABASE_RECOVERY_VERIFIED", "tables": state["tables"], "rows": state["rows"],
                  "cipher_bytes": cipher.stat().st_size, "cipher_sha256": cipher_hash,
                  "local_bodies_verified": len(bodies), "remaining_budget_before_operation": PRIVATE_LIMIT - capacity["private_bytes"],
                  "daily_split_recovery": False, "live_backend": "sqlite",
                  "frozen_source_sha256": baseline.get("sqlite_sha256")}
        write_file(proof / "recovery.json", json_bytes(result))
        return result
    finally:
        if created:
            with log.stage("retire_only_isolated_recovery_database"), connect() as operator:
                operator.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(RESTORE_DATABASE)))
        if key.exists():
            guarded_file(key, private=True).unlink()


def estimate_split(log):
    """Measure the original split policy using the fenced snapshot and sealed receipt directory."""
    from types import SimpleNamespace

    with log.stage("load_staging_database_read_only"):
        os.environ.update(
            DJANGO_SETTINGS_MODULE="pam.config.postgresql_settings",
            PAM_ENVIRONMENT="test", PAM_PG_DATABASE=DATABASE, PAM_PG_USER="pam_lab",
            PAM_PG_PASSWORD=private_value("operator.private"),
            PAM_PG_CAPABILITY_KEY=private_value("capability.private"),
        )
        import django
        from django.conf import settings

        settings.DATABASES["default"]["OPTIONS"]["options"] += " -c default_transaction_read_only=on"
        django.setup()
        from django.db import connection
        from pam.backup import split_contract as personal
        from pam.backup.postgresql_split import postgresql_snapshot
        from pam.backup.split_market import _market_projection
        from ops.local.postgresql_backup import admission_receipt, runtime_role_state

    with log.stage("stage_split_input_sizes"), postgresql_snapshot(connection) as (source, cutoff):
        with connect(DATABASE) as operator:
            require(admission_receipt(operator) is None and not runtime_role_state(operator, ROLE)[1],
                    "PREMATURE_WRITE_ADMISSION")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_setting('data_directory'), current_setting('transaction_read_only')")
            require(cursor.fetchone() == (str(CLUSTER), "on"), "CLUSTER_PATH")
        account = personal.projection(source)
        contract, (market, _, _, _) = _market_projection(
            source, cutoff.isoformat(), account, SimpleNamespace(data_root=SITE / "data"),
        )
        bodies = contract.records(market, "market_rawbody")
        personal_bytes = len(personal.canonical(account))
        market_bytes = len(personal.canonical(market))
        body_bytes = sum(body["size"] for body in bodies)
        capacity = check_capacity(0)
        minimum_write_bytes = personal_bytes + market_bytes + body_bytes
        available_bytes = min(PRIVATE_LIMIT - capacity["private_bytes"], capacity["free_bytes"] - FREE_LIMIT)
        return {
            "state": "SPLIT_PROJECTION_MEASURED", "personal_json_bytes": personal_bytes,
            "market_json_bytes": market_bytes, "referenced_bodies": len(bodies),
            "referenced_body_bytes": body_bytes, "personal_format_limit_bytes": personal.personal_byte_limit("postgresql"),
            "minimum_plaintext_write_bytes": minimum_write_bytes, "available_write_bytes": available_bytes,
            "personal_format_lower_bound_exceeds_limit": personal_bytes > personal.personal_byte_limit("postgresql"),
            "plaintext_lower_bound_exceeds_capacity": minimum_write_bytes > available_bytes,
        }


def verify_daily_split(log):
    """Qualify the real split primitives on the frozen staging database only."""
    import re
    from types import SimpleNamespace

    from ops.local.postgresql_backup import admission_receipt, hash_file, json_bytes, runtime_role_state, write_file
    from pam.config.trial_resource_policy import (
        POSTGRESQL_PRIVATE_BYTES, expected_manifest, install_policy, install_postgresql_storage_policy,
    )

    proof = PRIVATE / "frozen-daily-split-r7"
    packages, restores = proof / "packages", proof / "restores"
    key = proof / "temporary-identity"
    age = PACKAGES / "usr/bin/age"
    age_keygen = PACKAGES / "usr/bin/age-keygen"
    baseline = json.loads(guarded_file(PRIVATE / "frozen-copy.json", private=True).read_bytes())
    profile_path = SITE / "config/trial-profile.json"
    profile = json.loads(guarded_file(profile_path, private=True).read_bytes())
    with log.stage("verify_frozen_daily_split_inputs"):
        require(baseline["state"] == "FROZEN_SQLITE_RECONCILED"
                and hash_file(SOURCE) == baseline["sqlite_sha256"], "FROZEN_SQLITE_CHANGED")
        require(not proof.exists() and not proof.is_symlink(), "DAILY_SPLIT_PROOF_EXISTS")
        require((SITE / "config/PG_COLLECTION_PAUSED").is_file(), "COLLECTION_PAUSE_MISSING")
        with connect(DATABASE) as operator:
            require(admission_receipt(operator) is None and not runtime_role_state(operator, ROLE)[1],
                    "PREMATURE_WRITE_ADMISSION")
        initial = check_capacity(4 * 1024**3, private_limit=POSTGRESQL_PRIVATE_BYTES)
        install_policy(expected_manifest())
        install_postgresql_storage_policy(profile_path.parent, rehearsal=True)
        os.environ.update(DJANGO_SETTINGS_MODULE="pam.config.postgresql_settings",
            PAM_ENVIRONMENT="test", PAM_PG_DATABASE=DATABASE, PAM_PG_USER="pam_lab",
            PAM_PG_PASSWORD=private_value("operator.private"),
            PAM_PG_CAPABILITY_KEY=private_value("capability.private"), PAM_DB_PATH=str(SOURCE))
        import django
        django.setup()

        from django.contrib.auth import get_user_model
        from pam.backup.retirement import publish_verified_market_current
        from pam.backup.split_encryption import encrypt_split_package
        from pam.backup.split_market import _capacity_check, create_split_backup
        from pam.market.evidence import BodyStore

        owner = get_user_model().objects.get(pk=profile["data"]["synthetic_owner_id"])
        packages.mkdir(mode=0o700, parents=True)
        restores.mkdir(mode=0o700)
    peaks = []

    def capacity(reserve):
        check_paused_for_estimate()
        current = check_capacity(reserve + 64 * MIB, private_limit=POSTGRESQL_PRIVATE_BYTES)
        peaks.append(current["private_bytes"] + current["reserved_bytes"])

    token = _capacity_check.set(capacity)
    try:
        with log.stage("create_personal_and_market_split"):
            result = create_split_backup(BodyStore(SITE / "data/raw-bodies"), packages, owner=owner,
                                         profile=SimpleNamespace(data_root=SITE / "data"))
        with log.stage("prepare_disposable_encrypted_restore_identity"):
            receipt = subprocess.run([age_keygen, "-o", key], capture_output=True, timeout=10, check=True)
            match = re.search(rb"age1[023456789acdefghjklmnpqrstuvwxyz]{58}", receipt.stderr)
            require(match is not None, "TEMPORARY_RECIPIENT_FORMAT")
            proof_recipient = match.group().decode()
        with log.stage("encrypt_personal_split"):
            personal_cipher = encrypt_split_package(result.personal_record, packages, profile["backup"]["recipient"],
                age_executable=age, proof_recipient=proof_recipient)
        with log.stage("encrypt_market_split"):
            market_cipher = encrypt_split_package(result.market_record, packages, profile["backup"]["recipient"],
                personal_record=result.personal_record, age_executable=age, proof_recipient=proof_recipient)
        with log.stage("restore_encrypted_split_to_disabled_targets"):
            current = publish_verified_market_current(result, packages, restores, "frozen-daily", owner=owner,
                                                      identity_path=key, age_executable=age)
            require(current["verification_kind"] == "ENCRYPTED_COMBINED", "ENCRYPTED_RESTORE_MISSING")
        with log.stage("verify_daily_split_isolation"):
            require(hash_file(SOURCE) == baseline["sqlite_sha256"], "FROZEN_SQLITE_CHANGED")
            with connect(DATABASE) as operator:
                require(admission_receipt(operator) is None and not runtime_role_state(operator, ROLE)[1],
                        "PREMATURE_WRITE_ADMISSION")
            key.unlink()
            report = dict(state="REAL_DAILY_SPLIT_VERIFIED", snapshot_id=result.snapshot_id,
                source_snapshot_sha256=result.source_snapshot_sha256, frozen_sqlite_sha256=baseline["sqlite_sha256"],
                personal_cipher_bytes=personal_cipher.stat().st_size, market_cipher_bytes=market_cipher.stat().st_size,
                market_body_count=len(current["bodies"]), private_initial_bytes=initial["private_bytes"],
                private_peak_reserved_bytes=max(peaks), restore_receipt_id=current["restore_receipt_id"],
                temporary_identity_removed=True, live_backend="sqlite")
            write_file(proof / "result.json", json_bytes(report))
            return report
    finally:
        _capacity_check.reset(token)
        if key.exists():
            guarded_file(key, private=True).unlink()


def snapshot_progress():
    from time import monotonic

    deadline = monotonic() + 35

    def check(status, remaining, total):
        check_lifetime()
        require(monotonic() < deadline, "SQLITE_SNAPSHOT_TIMEOUT")

    return check


def stage_progress():
    from time import monotonic

    next_check = 0

    def check():
        nonlocal next_check
        check_lifetime()
        if monotonic() >= next_check:
            check_capacity(144 * MIB)
            next_check = monotonic() + 2

    return check


def main():
    os.umask(0o077)
    sys.path[:0] = [str(RELEASE / "backend"), str(RELEASE), str(RUNTIME / "python")]
    from pam.core.postgresql_diagnostics import Diagnostic, database_sqlstate

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "import", "recovery", "estimate", "freeze-copy",
                                             "freeze-recovery", "daily-split-proof", "daily-split-capacity"))
    args = parser.parse_args()
    log = Diagnostic("site_rehearsal", "systemd")
    try:
        with log.stage("original_site_preflight"):
            require(os.getuid() == 1006, "UNEXPECTED_OPERATOR")
            if args.operation.startswith("freeze-"):
                check_frozen()
            elif args.operation in {"estimate", "daily-split-proof", "daily-split-capacity"}:
                check_paused_for_estimate()
            else:
                check_live()
        actions = {"prepare": prepare, "import": import_snapshot, "recovery": check_recovery,
                   "estimate": estimate_split, "freeze-copy": copy_frozen,
                   "freeze-recovery": lambda log: check_recovery(log, frozen=True),
                   "daily-split-proof": verify_daily_split,
                   "daily-split-capacity": lambda log: check_daily_split_capacity()}
        result = actions[args.operation](log)
    except Exception as error:
        code = str(error) if type(error) is ValueError else ""
        if not code.isascii() or not all(c.isupper() or c == "_" for c in code):
            code = ""
        known_backup_errors = {
            "PERSONAL byte bound exceeded.", "PERSONAL manifest byte bound exceeded.",
            "MARKET_LATEST manifest byte bound exceeded.", "MARKET_LATEST byte bound exceeded.",
            "MARKET_LATEST total body bound exceeded.", "Split backup source/package validation failed.",
            "MARKET_LATEST confirmed-source semantics differ.", "MARKET_LATEST validation audit differs.",
            "PERSONAL isolated restore could not verify package data.",
            "MARKET_LATEST isolated attachment failed.", "Split plaintext or encryption validation failed.",
            "Encrypted split restore validation failed.", "PERSONAL immutable artifact hash differs.",
            "MARKET_LATEST required body is missing or corrupt.", "Lifecycle record exceeds its closed byte bound.",
            "Fund return performance original differs", "Source validation audit differs",
        }
        causes = []
        cause = error
        for _ in range(5):
            if cause is None:
                break
            message = str(cause)
            causes.append({"type": type(cause).__name__, "code": message if message in known_backup_errors else None})
            cause = cause.__cause__
        print(json.dumps({"state": "FAILED", "type": type(error).__name__,
                          "sqlstate": database_sqlstate(error), "code": code or None, "causes": causes}), flush=True)
        return 1
    print(json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
