"""Create and verify full cutover recovery points in the loopback PostgreSQL lab."""

import argparse
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
from contextvars import ContextVar


ROOT = Path(__file__).resolve().parents[2]
DATABASE = re.compile(r"pam_rehearsal_[a-z0-9_]{1,32}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
RECIPIENT = re.compile(r"age1[023456789acdefghjklmnpqrstuvwxyz]{58}\Z")
BODY_LIMIT = 16 * 1024 * 1024
AGE_HEADER = b"age-encryption.org/v1\n"
PG_CONFIG = {"host": "127.0.0.1", "hostaddr": "127.0.0.1", "port": 55432, "user": "pam_lab"}
PG_OPTIONS = "-c search_path=public -c timezone=UTC -c statement_timeout=120000 -c lock_timeout=5000"
BACKUP_FORMAT = "pam-postgresql-cutover-v1"
ROLLBACK_FORMAT = "pam-sqlite-rollback-v1"
ADMISSION_SETTING = "pam.cutover_writes_admitted"
_diagnostic = ContextVar("postgresql_backup_diagnostic", default=None)
# Same database-local key used by pam.market.postgresql.lock_body_storage.
BODY_STORAGE_LOCK = 734091729156225715
VARCHAR_LITERAL = r"'(?:[^']|'')*'::character varying"
VARCHAR_ARRAY_CAST = re.compile(r"\(\((ARRAY\[" + VARCHAR_LITERAL + r"(?:, " + VARCHAR_LITERAL + r")*\])\)::text\[\]")


class BackupError(RuntimeError):
    pass


@dataclass(frozen=True)
class BackupTools:
    age: str | Path = "age"
    pg_dump: str | Path = "pg_dump"
    pg_restore: str | Path = "pg_restore"


def need(condition, message):
    if not condition:
        raise BackupError(message)


@contextmanager
def diagnostic_stage(phase):
    log = _diagnostic.get()
    if log is None:
        yield
    else:
        with log.stage(phase):
            yield


def check_path(path):
    path = Path(path).absolute()
    need(".." not in path.parts and not path.is_relative_to(ROOT), "Use paths outside the repository.")
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        need(not stat.S_ISLNK(info.st_mode) and not (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ), "Linked paths are refused.")
    return path


def private_root(path):
    path = check_path(path)
    need(path.is_dir(), "A pre-provisioned private directory is required.")
    if os.name == "posix":
        info = path.stat()
        need(info.st_uid == os.geteuid() and not info.st_mode & 0o077, "Directory permissions are too broad.")
    return path


def regular(path):
    path = check_path(path)
    info = path.stat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "A regular, unshared file is required.")
    return path


def new_path(path):
    path = check_path(path)
    private_root(path.parent)
    need(not path.exists(), "The target already exists.")
    return path


def disjoint(first, second):
    need(not first.is_relative_to(second) and not second.is_relative_to(first), "Use disjoint directories.")


def hash_file(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def write_file(path, content):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def publish_file(source, target):
    with source.open("rb+") as stream:
        os.fsync(stream.fileno())
    try:
        os.link(source, target)
    except FileExistsError as exc:
        raise BackupError("The target already exists.") from exc
    source.unlink()


def database_name(name):
    need(DATABASE.fullmatch(name) is not None, "Use a pam_rehearsal_ database name.")
    return name


def connect(name, *, autocommit=False):
    import psycopg

    connection = psycopg.connect(dbname=name, **PG_CONFIG, password=os.environ["PGPASSWORD"],
                                 options=PG_OPTIONS, sslmode="disable", gssencmode="disable",
                                 connect_timeout=5, autocommit=autocommit)
    try:
        actual = connection.execute("SELECT host(inet_server_addr()), inet_server_port(), current_database(), current_user")
        need(actual.fetchone() == ("127.0.0.1", 55432, name, "pam_lab"), "Unexpected PostgreSQL instance.")
        if not autocommit:
            connection.rollback()
    except BaseException:
        connection.close()
        raise
    return connection


def run_tool(executable, arguments, *, label, postgres=False):
    # Select the database/transport in code and suppress client output that could contain row data.
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PG")}
    if postgres:
        env.update(PGPASSWORD=os.environ["PGPASSWORD"], PGHOSTADDR="127.0.0.1", PGSSLMODE="disable",
                   PGGSSENCMODE="disable", PGOPTIONS=PG_OPTIONS, PGCONNECT_TIMEOUT="5")
    try:
        subprocess.run([str(executable), *map(str, arguments)], env=env, timeout=300, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BackupError(f"{label} failed.") from exc


def connection_args(name):
    return ["--host=127.0.0.1", "--port=55432", "--username=pam_lab", "--no-password", f"--dbname={name}"]


@contextmanager
def snapshot(connection):
    with connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield


CATALOG = {
    "object_permissions": """WITH objects AS (
        SELECT 'schema' AS kind, nspname AS schema, '' AS name, nspowner AS owner, nspacl AS acl, 'n' AS acl_type
        FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
        UNION ALL
        SELECT 'relation', n.nspname, c.relname, c.relowner, c.relacl, CASE WHEN c.relkind='S' THEN 's' ELSE 'r' END
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema' AND c.relkind IN ('r','p','v','m','f','S')
        UNION ALL
        SELECT 'routine', n.nspname, p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')',
               p.proowner, p.proacl, 'f'
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
    ) SELECT kind, schema, name, pg_get_userbyid(owner), pg_get_userbyid(grantor),
             CASE WHEN grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee) END, privilege_type, is_grantable
      FROM objects LEFT JOIN LATERAL aclexplode(COALESCE(acl, acldefault(acl_type::"char", owner))) ON true
      ORDER BY 1,2,3,4,5,6,7,8""",
    "columns": """SELECT table_schema, table_name, ordinal_position, column_name, udt_schema, udt_name,
        character_maximum_length, numeric_precision, numeric_scale, datetime_precision,
        is_nullable, column_default, identity_generation, generation_expression, collation_name
        FROM information_schema.columns WHERE table_schema NOT IN ('pg_catalog','information_schema')
        ORDER BY table_schema, table_name, ordinal_position""",
    "constraints": """SELECT n.nspname, c.relname, k.conname, k.contype, k.convalidated, k.condeferrable, k.condeferred,
        pg_get_constraintdef(k.oid) FROM pg_constraint k
        JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname NOT IN ('pg_catalog','information_schema') ORDER BY 1,2,3""",
    "indexes": """SELECT schemaname, tablename, indexname, indexdef FROM pg_indexes
        WHERE schemaname NOT IN ('pg_catalog','information_schema') ORDER BY 1,2,3""",
    "triggers": """SELECT n.nspname, c.relname, t.tgname, t.tgenabled, pg_get_triggerdef(t.oid)
        FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE NOT t.tgisinternal AND n.nspname NOT IN ('pg_catalog','information_schema') ORDER BY 1,2,3""",
    "functions": """SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), pg_get_functiondef(p.oid)
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.prokind IN ('f','p','w')
        AND n.nspname NOT IN ('pg_catalog','information_schema') ORDER BY 1,2,3""",
    "sequences": """SELECT schemaname, sequencename, data_type, start_value, min_value, max_value,
        increment_by, cycle, cache_size FROM pg_sequences ORDER BY 1,2""",
}


def canonical_check(expression):
    # PostgreSQL's dump/parse round trip moves an unbounded varchar array cast onto its elements.
    def cast_elements(match):
        return "(" + re.sub(VARCHAR_LITERAL, lambda literal: f"({literal[0]})::text", match[1])

    return VARCHAR_ARRAY_CAST.sub(cast_elements, expression)


def inventory(connection):
    from psycopg import sql

    catalog = {key: connection.execute(query).fetchall() for key, query in CATALOG.items()}
    catalog["constraints"] = [(*columns, canonical_check(definition) if columns[3] == "c" else definition)
                              for *columns, definition in catalog["constraints"]]
    tables = connection.execute("""SELECT n.nspname, c.relname FROM pg_class c
        JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind IN ('r','m')
        AND n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%'
        ORDER BY 1,2""").fetchall()
    total = 0
    table_checks = []
    for schema, table in tables:
        query = sql.SQL('COPY (SELECT row_to_json(data)::text FROM ONLY {} AS data ORDER BY row_to_json(data)::text COLLATE "C") TO STDOUT').format(
            sql.Identifier(schema, table))
        digest = sha256()
        count = 0
        with connection.cursor().copy(query) as records:
            for record in records:
                digest.update(record)
                count += 1
        total += count
        table_checks.append((schema, table, count, digest.hexdigest()))
    sequence_values = [connection.execute(sql.SQL("SELECT last_value, is_called FROM {}").format(
        sql.Identifier(schema, sequence))).fetchone() for schema, sequence, *_ in catalog["sequences"]]
    value = {"catalog": catalog, "tables": table_checks, "sequence_values": sequence_values}
    return {"tables": len(tables), "rows": total, "catalog": {key: len(items) for key, items in catalog.items()},
            "digest": sha256(json_bytes(value)).hexdigest()}


def body_inventory(connection):
    pending = connection.execute("""SELECT EXISTS (SELECT 1 FROM public.market_rawbodywriteintent
        WHERE state IN ('PREPARED', 'BLOCKED_INTEGRITY'))""").fetchone()[0]
    need(not pending, "Reconcile pending evidence writes before backup or restore.")
    protected = {item for (item,) in connection.execute("""SELECT body_id FROM public.market_bodyreference
        UNION SELECT target_identity FROM public.market_retentionpin pin WHERE target_kind='body'
        AND NOT EXISTS (SELECT 1 FROM public.market_pinrelease r WHERE r."group"=pin."group")""")}
    present = {}
    for identity, size, state in connection.execute("SELECT content_hash,size,availability FROM public.market_rawbody"):
        need(DIGEST.fullmatch(identity) and 0 <= size <= BODY_LIMIT, "Invalid evidence metadata.")
        need(state in {"PRESENT", "PRUNED"} and (state == "PRESENT" or identity not in protected),
             "Unreconciled pruning or unavailable protected evidence.")
        if state == "PRESENT":
            present[identity] = size
    need(protected <= present.keys(), "Protected evidence metadata is missing.")
    return present


def body_path(identity):
    return Path(identity[:2]) / identity


def tar_entry(archive, name, size, source):
    entry = tarfile.TarInfo(name)
    entry.mode = 0o600
    entry.size = size
    archive.addfile(entry, source)


@contextmanager
def backup_snapshot(name):
    with connect(name, autocommit=True) as connection:
        with diagnostic_stage("body_storage_lock"):
            locked = connection.execute("SELECT pg_try_advisory_lock(%s)", (BODY_STORAGE_LOCK,)).fetchone()[0]
            need(locked, "Evidence storage coordination is busy.")
        with snapshot(connection):
            yield connection


def create_backup(name, body_root, ciphertext, recipient, *, tools=BackupTools()):
    name = database_name(name)
    ciphertext = new_path(ciphertext)
    need(ciphertext.suffix == ".age" and RECIPIENT.fullmatch(recipient), "Use an age file and X25519 recipient.")
    body_root = private_root(body_root)
    disjoint(body_root, ciphertext.parent)
    with tempfile.TemporaryDirectory(prefix=".pg-backup-", dir=ciphertext.parent) as scratch:
        work = Path(scratch)
        dump = work / "database.dump"
        archive_path = work / "package.tar"
        cipher = work / "package.age"
        with backup_snapshot(name) as connection:
            with diagnostic_stage("export_snapshot"):
                token = connection.execute("SELECT pg_export_snapshot()").fetchone()[0]
                state = inventory(connection)
                bodies = body_inventory(connection)
            with diagnostic_stage("database_dump"):
                run_tool(tools.pg_dump, [*connection_args(name), "--format=custom", f"--snapshot={token}",
                         f"--file={dump}"], label="PostgreSQL dump", postgres=True)
            # Sequence values are outside MVCC. Reject a concurrent sequence advance before sealing the package.
            need(inventory(connection) == state, "PostgreSQL changed during the backup.")
            manifest = json_bytes({"format": BACKUP_FORMAT, "source": name, "database": state,
                                   "dump_sha256": hash_file(dump), "bodies": bodies})
            with diagnostic_stage("package_evidence"), tarfile.open(archive_path, "w") as archive, dump.open("rb") as stream:
                tar_entry(archive, "manifest.json", len(manifest), BytesIO(manifest))
                tar_entry(archive, "database.dump", dump.stat().st_size, stream)
                for identity, size in sorted(bodies.items()):
                    source = regular(body_root / body_path(identity))
                    need(source.stat().st_size == size, "Evidence body size differs.")
                    with source.open("rb") as body:
                        data = body.read(size + 1)
                    need(len(data) == size and sha256(data).hexdigest() == identity, "Evidence body digest differs.")
                    tar_entry(archive, f"bodies/{body_path(identity).as_posix()}", size, BytesIO(data))
        with diagnostic_stage("encrypt_package"):
            run_tool(tools.age, ["-r", recipient, "-o", cipher, archive_path], label="age encryption")
        with cipher.open("rb") as stream:
            need(stream.read(len(AGE_HEADER)) == AGE_HEADER, "Invalid age ciphertext header.")
        receipt = {"format": BACKUP_FORMAT, "cipher_sha256": hash_file(cipher), "database": state,
                   "evidence_bodies": len(bodies), "recipient_fingerprint": sha256(recipient.encode()).hexdigest()}
        with diagnostic_stage("publish_ciphertext"):
            publish_file(cipher, ciphertext)
        return receipt


def read_package(archive_path, work):
    with tarfile.open(archive_path, "r:") as archive:
        member = archive.next()
        need(member is not None and member.name == "manifest.json" and member.isfile()
             and member.size <= 16 * 1024 * 1024, "Invalid recovery manifest entry.")
        with archive.extractfile(member) as stream:
            manifest = json.load(stream)
        need(type(manifest) is dict and set(manifest) == {"format", "source", "database", "dump_sha256", "bodies"}
             and manifest["format"] == BACKUP_FORMAT and type(manifest["bodies"]) is dict,
             "Invalid recovery manifest.")
        bodies = manifest["bodies"]
        need(all(DIGEST.fullmatch(identity) and type(size) is int and 0 <= size <= BODY_LIMIT
                 for identity, size in bodies.items()), "Invalid evidence inventory.")
        expected = {"database.dump": (work / "database.dump", manifest["dump_sha256"], None)}
        for identity, size in bodies.items():
            relative = body_path(identity)
            expected[f"bodies/{relative.as_posix()}"] = (work / "bodies" / relative, identity, size)
        (work / "bodies").mkdir(mode=0o700)
        while member := archive.next():
            need(member.isfile() and member.name in expected, "Unexpected recovery package entry.")
            target, digest, size = expected.pop(member.name)
            need(size is None or member.size == size, "Invalid evidence entry size.")
            target.parent.mkdir(mode=0o700, exist_ok=True)
            with archive.extractfile(member) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
                output.flush()
                os.fsync(output.fileno())
            need(hash_file(target) == digest, "Recovery entry digest differs.")
        need(not expected, "Recovery package entries are missing.")
    return manifest


def empty_target(connection):
    # pg_depend covers dumpable standalone objects that have no relation entry, including types.
    nonempty = connection.execute("""SELECT EXISTS (
        SELECT 1 FROM pg_namespace WHERE nspname <> 'public' AND nspname <> 'information_schema'
            AND nspname NOT LIKE 'pg_%'
        UNION ALL SELECT 1 FROM pg_depend WHERE refclassid='pg_namespace'::regclass
            AND refobjid='public'::regnamespace
        UNION ALL SELECT 1 FROM pg_extension WHERE extname <> 'plpgsql'
        UNION ALL SELECT 1 FROM pg_largeobject_metadata
        UNION ALL SELECT 1 FROM pg_event_trigger
        UNION ALL SELECT 1 FROM pg_foreign_server
        UNION ALL SELECT 1 FROM pg_publication
        UNION ALL SELECT 1 FROM pg_subscription WHERE subdbid=(SELECT oid FROM pg_database WHERE datname=current_database())
    )""").fetchone()[0]
    need(not nonempty, "Restore requires an empty PostgreSQL database.")


def no_other_connections(connection):
    active = connection.execute("""SELECT EXISTS (SELECT 1 FROM pg_stat_activity
        WHERE datname=current_database() AND pid<>pg_backend_pid())""").fetchone()[0]
    need(not active, "Quiesce the PostgreSQL database before recovery or rollback checks.")


@contextmanager
def operation(name):
    with connect(database_name(name), autocommit=True) as connection:
        locked = connection.execute("SELECT pg_try_advisory_lock(17421, 131107)").fetchone()[0]
        need(locked, "A cutover operation is already in progress.")
        no_other_connections(connection)
        yield connection


def restore_backup(name, ciphertext, expected_digest, identity, target_bodies, *, tools=BackupTools()):
    name = database_name(name)
    ciphertext = regular(ciphertext)
    identity = regular(identity)
    private_root(ciphertext.parent)
    private_root(identity.parent)
    if os.name == "posix":
        need(not identity.stat().st_mode & 0o077, "Restore identity permissions are too broad.")
    need(not identity.is_relative_to(ciphertext.parent), "Keep the restore identity separate from the package.")
    target_bodies = new_path(target_bodies)
    disjoint(ciphertext.parent, target_bodies)
    need(DIGEST.fullmatch(expected_digest) and hash_file(ciphertext) == expected_digest, "Ciphertext digest differs.")
    with tempfile.TemporaryDirectory(prefix=".pg-restore-", dir=target_bodies.parent) as scratch:
        work = Path(scratch)
        archive = work / "package.tar"
        with diagnostic_stage("decrypt_package"):
            run_tool(tools.age, ["-d", "-i", identity, "-o", archive, ciphertext], label="age decryption")
        with diagnostic_stage("verify_package"):
            manifest = read_package(archive, work)
        need(database_name(manifest["source"]) != name, "Restore requires an independent database.")
        with operation(name) as connection:
            with diagnostic_stage("verify_empty_target"):
                empty_target(connection)
            with diagnostic_stage("restore_database"):
                run_tool(tools.pg_restore, [*connection_args(name), "--single-transaction", "--exit-on-error",
                         work / "database.dump"], label="PostgreSQL restore", postgres=True)
            no_other_connections(connection)
            with diagnostic_stage("verify_restored_inventory"), snapshot(connection):
                need(inventory(connection) == manifest["database"], "Restored PostgreSQL inventory differs.")
                need(body_inventory(connection) == manifest["bodies"], "Restored PostgreSQL evidence inventory differs.")
            new_path(target_bodies)
            with diagnostic_stage("publish_restored_evidence"):
                (work / "bodies").rename(target_bodies)
    return {"format": BACKUP_FORMAT, "database": manifest["database"], "cipher_sha256": expected_digest,
            "evidence_bodies": len(manifest["bodies"]), "status": "VERIFIED"}


def sqlite_check(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        need(connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "SQLite integrity check failed.")
        need(connection.execute("PRAGMA foreign_key_check").fetchone() is None, "SQLite foreign key check failed.")


def sqlite_copy(source, target):
    source, target = regular(source), new_path(target)
    need(source.name.endswith(".scratch.sqlite3"), "Use a synthetic SQLite fixture.")
    with tempfile.TemporaryDirectory(prefix=".sqlite-freeze-", dir=target.parent) as scratch:
        copy = Path(scratch) / "point.sqlite3"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(copy)) as staging:
                original.backup(staging)
        os.chmod(copy, 0o600)
        sqlite_check(copy)
        digest = hash_file(copy)
        publish_file(copy, target)
    return digest


def pg_identity(connection):
    return list(connection.execute("""SELECT system_identifier::text, oid::text, datname FROM pg_control_system(),
        pg_database WHERE datname=current_database()""").fetchone())


def runtime_role_state(connection, role):
    need(isinstance(role, str) and DATABASE.fullmatch(role), "Use a pam_rehearsal_ runtime role.")
    row = connection.execute("""SELECT r.oid::text,
            r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
                AND NOT pg_has_role(r.oid, d.datdba, 'MEMBER'),
            has_database_privilege(r.oid, d.oid, 'CONNECT'),
            has_database_privilege(r.oid, d.oid, 'CREATE,TEMP')
        FROM pg_roles r CROSS JOIN pg_database d WHERE r.rolname=%s AND d.datname=current_database()""",
        (role,)).fetchone()
    need(row is not None and row[1] and not row[3], "The runtime role exceeds its database privileges.")
    return {"name": role, "oid": row[0]}, row[2]


def bound_runtime_connect(connection, manifest):
    binding = manifest.get("runtime_role")
    if binding is None:
        return False
    actual, can_connect = runtime_role_state(connection, binding["name"])
    need(actual == binding, "The runtime role identity differs from the rollback point.")
    return can_connect


def create_rollback_point(name, sqlite_source, point, *, runtime_role=None):
    point = new_path(point)
    with operation(name) as connection, snapshot(connection):
        need(not admission_receipt(connection), "PostgreSQL writes were already admitted.")
        if runtime_role is not None:
            binding, can_connect = runtime_role_state(connection, runtime_role)
            need(not can_connect, "Revoke effective runtime CONNECT before creating the rollback point.")
        with tempfile.TemporaryDirectory(prefix=".rollback-", dir=point.parent) as scratch:
            staging = Path(scratch) / "point"
            staging.mkdir(mode=0o700)
            with diagnostic_stage("freeze_sqlite"):
                digest = sqlite_copy(sqlite_source, staging / "point.scratch.sqlite3")
            manifest = {"format": ROLLBACK_FORMAT, "sqlite_sha256": digest,
                        "postgresql_identity": pg_identity(connection), "database": inventory(connection)}
            if runtime_role is not None:
                manifest["runtime_role"] = binding
            write_file(staging / "manifest.json", json_bytes(manifest))
            new_path(point)
            staging.rename(point)
    return manifest


def checked_point(connection, point):
    point = private_root(point)
    manifest = json.loads(regular(point / "manifest.json").read_bytes())
    need(manifest["format"] == ROLLBACK_FORMAT and manifest["postgresql_identity"] == pg_identity(connection),
         "Rollback point belongs to a different PostgreSQL database.")
    copy = regular(point / "point.scratch.sqlite3")
    need(hash_file(copy) == manifest["sqlite_sha256"], "Frozen SQLite snapshot digest differs.")
    sqlite_check(copy)
    return point, manifest


def admission_receipt(connection):
    row = connection.execute("""SELECT substr(item, length(%s) + 2)
        FROM pg_db_role_setting config
        JOIN pg_database database ON database.oid=config.setdatabase
        CROSS JOIN LATERAL unnest(config.setconfig) item
        WHERE database.datname=current_database() AND config.setrole=0 AND starts_with(item,%s || '=')""",
        (ADMISSION_SETTING, ADMISSION_SETTING)).fetchone()
    return row[0] if row else None


def admit_postgresql_writes(name, point, *, runtime_role=None):
    from psycopg import sql

    with operation(name) as connection:
        with snapshot(connection):
            point, manifest = checked_point(connection, point)
            need(manifest.get("runtime_role", {}).get("name") == runtime_role,
                 "Use the same runtime role as the rollback point.")
            receipt = sha256(json_bytes(manifest)).hexdigest()
            existing = admission_receipt(connection)
            need(existing is None or existing == receipt, "PostgreSQL write admission belongs to a different point.")
            can_connect = bound_runtime_connect(connection, manifest)
            if existing is None:
                need(not can_connect, "The runtime role gained CONNECT before write admission.")
                need(inventory(connection) == manifest["database"], "PostgreSQL changed before write admission.")
            elif runtime_role is not None:
                need(can_connect, "The admitted runtime CONNECT privilege was revoked.")
        marker = check_path(point / "postgresql-writes-admitted")
        if not marker.exists():
            write_file(marker, receipt.encode())
        need(regular(marker).read_bytes() == receipt.encode(), "PostgreSQL write admission receipt is invalid.")
        if existing is None:
            with diagnostic_stage("commit_write_admission"), connection.transaction():
                need(admission_receipt(connection) is None and not bound_runtime_connect(connection, manifest),
                     "The PostgreSQL write admission boundary changed.")
                database = sql.Identifier(name)
                connection.execute(sql.SQL("ALTER DATABASE {} SET pam.cutover_writes_admitted = {}").format(
                    database, sql.Literal(receipt)))
                if runtime_role is not None:
                    connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        database, sql.Identifier(runtime_role)))
                need(admission_receipt(connection) == receipt, "Could not verify PostgreSQL write admission.")
                if runtime_role is not None:
                    need(bound_runtime_connect(connection, manifest), "Could not verify runtime CONNECT admission.")


def check_rollback(name, point, *, runtime_role=None):
    with diagnostic_stage("compare_rollback_point"), operation(name) as connection, snapshot(connection):
        point, manifest = checked_point(connection, point)
        if runtime_role is not None:
            need(manifest.get("runtime_role", {}).get("name") == runtime_role,
                 "Use the same runtime role as the rollback point.")
        can_connect = bound_runtime_connect(connection, manifest)
        receipt = sha256(json_bytes(manifest)).hexdigest()
        admitted = admission_receipt(connection)
        need(admitted is None or admitted == receipt, "PostgreSQL write admission belongs to a different point.")
        marker = check_path(point / "postgresql-writes-admitted")
        if marker.exists():
            need(regular(marker).read_bytes() == receipt.encode(),
                 "PostgreSQL write admission receipt is invalid.")
        changed = inventory(connection) != manifest["database"]
        if admitted is not None or marker.exists() or changed or can_connect:
            return {"state": "POSTGRESQL_RECONCILIATION_REQUIRED", "database_changed": changed}
        return {"state": "SQLITE_ROLLBACK_ELIGIBLE", "sqlite_sha256": manifest["sqlite_sha256"]}


def main():
    sys.path.insert(0, str(ROOT / "backend"))
    from pam.core.postgresql_diagnostics import Diagnostic

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--age", default="age")
    parser.add_argument("--pg-dump", default="pg_dump")
    parser.add_argument("--pg-restore", default="pg_restore")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, parameters in {
        "backup": ("database", "body_root", "ciphertext", "recipient"),
        "restore": ("database", "ciphertext", "expected_digest", "identity", "target_bodies"),
        "rollback-point": ("database", "sqlite_source", "point"),
        "admit-writes": ("database", "point"),
        "rollback-check": ("database", "point"),
    }.items():
        command = commands.add_parser(name)
        for parameter in parameters:
            command.add_argument(parameter)
        if name in {"rollback-point", "admit-writes", "rollback-check"}:
            command.add_argument("--runtime-role", help="Bind the restricted runtime login to write admission.")
    args = vars(parser.parse_args())
    command = args.pop("command")
    tools = BackupTools(args.pop("age"), args.pop("pg_dump"), args.pop("pg_restore"))
    database = args.pop("database")
    action = {"backup": create_backup, "restore": restore_backup, "rollback-point": create_rollback_point,
              "admit-writes": admit_postgresql_writes, "rollback-check": check_rollback}[command]
    if command in {"backup", "restore"}:
        args["tools"] = tools
    token = _diagnostic.set(Diagnostic(command, "backup"))
    try:
        with diagnostic_stage("command"):
            result = action(database, **args)
    except Exception as error:
        detail = str(error) if isinstance(error, BackupError) else getattr(error, "sqlstate", None)
        print(f"{command} failed: {detail or type(error).__name__}", file=sys.stderr)
        return 1
    finally:
        _diagnostic.reset(token)
    print(json.dumps(result if result is not None else {"state": "POSTGRESQL_WRITES_ADMITTED"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
