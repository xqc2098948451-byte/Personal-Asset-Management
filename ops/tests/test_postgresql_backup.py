from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
import subprocess
import tempfile
import unittest
from uuid import uuid4

from ops.local import postgresql_backup as backup


class LocalBackupTest(unittest.TestCase):
    def test_sqlite_point_survives_source_changes(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source = root / "source.scratch.sqlite3"
            point = root / "point.scratch.sqlite3"
            with closing(sqlite3.connect(source)) as connection, connection:
                connection.execute("CREATE TABLE holding (units INTEGER)")
                connection.execute("INSERT INTO holding VALUES (42)")
            digest = backup.sqlite_copy(source, point)
            with closing(sqlite3.connect(source)) as connection, connection:
                connection.execute("UPDATE holding SET units = 43")
            self.assertEqual(sha256(point.read_bytes()).hexdigest(), digest)
            with closing(sqlite3.connect(point)) as connection:
                self.assertEqual(connection.execute("SELECT units FROM holding").fetchall(), [(42,)])
            with self.assertRaises(backup.BackupError):
                backup.sqlite_copy(source, point)

    def test_postgresql_varchar_array_cast_round_trip_preserves_literals(self):
        source = "CHECK (((state)::text = ANY ((ARRAY['one'::character varying, 'it''s two'::character varying])::text[])))"
        restored = "CHECK (((state)::text = ANY (ARRAY[('one'::character varying)::text, ('it''s two'::character varying)::text])))"
        self.assertEqual(backup.canonical_check(source), restored)
        self.assertNotEqual(backup.canonical_check(source.replace("'one'", "'zero'")), restored)


@unittest.skipUnless(os.environ.get("PAM_PG_BACKUP_TEST_ROOT"), "requires the local PostgreSQL and age lab")
class PostgreSQLBackupTest(unittest.TestCase):
    def test_runtime_login_opens_only_with_durable_admission(self):
        import psycopg
        from psycopg import sql

        lab = Path(os.environ["PAM_PG_BACKUP_TEST_ROOT"])
        suffix = uuid4().hex[:8]
        name = f"pam_rehearsal_backup_{suffix}"
        role = f"pam_rehearsal_app_{suffix}"
        password = token_urlsafe(32)
        with backup.connect("postgres", autocommit=True) as admin, tempfile.TemporaryDirectory(dir=lab) as work:
            database_identifier, role_identifier = sql.Identifier(name), sql.Identifier(role)
            admin.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role_identifier, sql.Literal(password)))
            self.addCleanup(admin.execute, sql.SQL("DROP ROLE {}").format(role_identifier))
            try:
                admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(database_identifier))
                self.addCleanup(admin.execute, sql.SQL("DROP DATABASE {}").format(database_identifier))
                self.check_runtime_admission(admin, psycopg, Path(work), name, role, password)
            finally:
                self.doCleanups()

    def check_runtime_admission(self, admin, psycopg, work, name, role, password):
        from psycopg import sql

        sqlite = work / "freeze.scratch.sqlite3"
        with closing(sqlite3.connect(sqlite)) as db, db:
            db.execute("CREATE TABLE holding (units INTEGER)")
        point = work / "point"
        with self.assertRaises(backup.BackupError):
            backup.create_rollback_point(name, sqlite, point, runtime_role=role)
        admin.execute(sql.SQL("REVOKE CONNECT,TEMP ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
        with self.assertRaises(backup.BackupError):
            backup.create_rollback_point(name, sqlite, point, runtime_role="pam_lab")
        backup.create_rollback_point(name, sqlite, point, runtime_role=role)
        self.assertEqual(backup.check_rollback(name, point, runtime_role=role)["state"], "SQLITE_ROLLBACK_ELIGIBLE")
        login = dict(host="127.0.0.1", port=55432, user=role, dbname=name, password=password)
        with self.assertRaises(psycopg.OperationalError):
            psycopg.connect(**login)
        with self.assertRaises(backup.BackupError):
            backup.admit_postgresql_writes(name, point, runtime_role="pam_rehearsal_unknown")
        admin.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(name), sql.Identifier(role)))
        self.assertEqual(backup.check_rollback(name, point)["state"], "POSTGRESQL_RECONCILIATION_REQUIRED")
        with self.assertRaises(backup.BackupError):
            backup.admit_postgresql_writes(name, point, runtime_role=role)
        admin.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM {}").format(sql.Identifier(name), sql.Identifier(role)))
        backup.admit_postgresql_writes(name, point, runtime_role=role)
        backup.admit_postgresql_writes(name, point, runtime_role=role)
        with psycopg.connect(**login) as runtime:
            self.assertEqual(runtime.execute("""SELECT current_setting('pam.cutover_writes_admitted'),
                has_database_privilege(current_database(), 'TEMP')""").fetchone(),
                ((point / "postgresql-writes-admitted").read_text(), False))
        (point / "postgresql-writes-admitted").unlink()
        self.assertEqual(backup.check_rollback(name, point, runtime_role=role)["state"],
                         "POSTGRESQL_RECONCILIATION_REQUIRED")

    def test_encrypted_restore_and_rollback_retain_new_writes(self):
        from psycopg import sql

        lab = Path(os.environ["PAM_PG_BACKUP_TEST_ROOT"])
        age_bin = Path(os.environ["PAM_PG_BACKUP_TEST_AGE_BIN"])
        pg_bin = Path(os.environ["PAM_PG_BACKUP_TEST_PG_BIN"])
        tools = backup.BackupTools(age=age_bin / "age.exe", pg_dump=pg_bin / "pg_dump.exe",
                                   pg_restore=pg_bin / "pg_restore.exe")
        suffix = uuid4().hex[:8]
        source_name = f"pam_rehearsal_backup_{suffix}_s"
        target_name = f"pam_rehearsal_backup_{suffix}_r"
        with backup.connect("postgres", autocommit=True) as maintenance:
            for database in (source_name, target_name):
                maintenance.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(database)))
                self.addCleanup(maintenance.execute, sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            try:
                with tempfile.TemporaryDirectory(dir=lab) as work:
                    self.exercise(Path(work), age_bin, tools, source_name, target_name)
            finally:
                self.doCleanups()

    def exercise(self, work, age_bin, tools, source_name, target_name):
        identity = work / "identity.txt"
        subprocess.run([age_bin / "age-keygen.exe", "-o", identity], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        recipient = subprocess.check_output([age_bin / "age-keygen.exe", "-y", identity], text=True).strip()
        packages = work / "packages"
        packages.mkdir(mode=0o700)
        bodies = work / "live-bodies"
        bodies.mkdir(mode=0o700)
        raw = b"synthetic backup evidence"
        body_id = sha256(raw).hexdigest()
        (bodies / body_id[:2]).mkdir(mode=0o700)
        (bodies / body_id[:2] / body_id).write_bytes(raw)
        with backup.connect(source_name) as source:
            source.execute("CREATE TABLE holding (id int GENERATED ALWAYS AS IDENTITY, units int CHECK (units > 0))")
            source.execute("INSERT INTO holding (units) VALUES (42)")
            source.execute("CREATE SCHEMA pam_private")
            source.execute("CREATE TABLE pam_private.material (value text)")
            source.execute("INSERT INTO pam_private.material VALUES ('synthetic')")
            source.execute("CREATE TABLE market_rawbody (content_hash text PRIMARY KEY, size int, availability text)")
            source.execute("CREATE TABLE market_bodyreference (body_id text REFERENCES market_rawbody)")
            source.execute('CREATE TABLE market_retentionpin (target_kind text, target_identity text, "group" text)')
            source.execute('CREATE TABLE market_pinrelease ("group" text)')
            source.execute("CREATE TABLE market_rawbodywriteintent (state text)")
            source.execute("INSERT INTO market_rawbody VALUES (%s, %s, 'PRESENT')", (body_id, len(raw)))
            source.execute("INSERT INTO market_bodyreference VALUES (%s)", (body_id,))

        sqlite = work / "freeze.scratch.sqlite3"
        with closing(sqlite3.connect(sqlite)) as db, db:
            db.execute("CREATE TABLE holding (units INTEGER)")
            db.execute("INSERT INTO holding VALUES (42)")
        point = packages / "cutover"
        backup.create_rollback_point(source_name, sqlite, point)
        self.assertEqual(backup.check_rollback(source_name, point)["state"], "SQLITE_ROLLBACK_ELIGIBLE")
        with backup.connect(source_name) as source:
            source.execute("GRANT USAGE ON SCHEMA pam_private TO PUBLIC")
        self.assertEqual(backup.check_rollback(source_name, point)["state"], "POSTGRESQL_RECONCILIATION_REQUIRED")
        with backup.connect(source_name) as source:
            source.execute("REVOKE USAGE ON SCHEMA pam_private FROM PUBLIC")
        backup.admit_postgresql_writes(source_name, point)
        self.assertEqual(backup.check_rollback(source_name, point)["state"], "POSTGRESQL_RECONCILIATION_REQUIRED")
        (point / "postgresql-writes-admitted").unlink()
        self.assertEqual(backup.check_rollback(source_name, point)["state"], "POSTGRESQL_RECONCILIATION_REQUIRED")
        with self.assertRaises(backup.BackupError):
            backup.create_rollback_point(source_name, sqlite, packages / "later")
        with backup.connect(source_name) as source:
            source.execute("INSERT INTO holding (units) VALUES (43)")

        cipher = packages / "cutover.age"
        with backup.connect(source_name) as source:
            source.execute("INSERT INTO market_rawbodywriteintent VALUES ('PREPARED')")
        with self.assertRaises(backup.BackupError):
            backup.create_backup(source_name, bodies, cipher, recipient, tools=tools)
        self.assertFalse(cipher.exists())
        with backup.connect(source_name) as source:
            source.execute("UPDATE market_rawbodywriteintent SET state='CLOSED_NO_BODY'")
        receipt = backup.create_backup(source_name, bodies, cipher, recipient, tools=tools)
        target_bodies = work / "restored-bodies"
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(target_name, cipher, "0" * 64, identity, target_bodies, tools=tools)
        self.assertFalse(target_bodies.exists())
        backup.restore_backup(target_name, cipher, receipt["cipher_sha256"], identity, target_bodies, tools=tools)
        self.assertEqual((target_bodies / body_id[:2] / body_id).read_bytes(), raw)
        with backup.connect(target_name) as target:
            self.assertEqual(target.execute("SELECT id, units FROM holding ORDER BY id").fetchall(), [(1, 42), (2, 43)])
            self.assertEqual(target.execute("INSERT INTO holding (units) VALUES (44) RETURNING id").fetchone(), (3,))
            self.assertEqual(target.execute("SELECT value FROM pam_private.material").fetchone(), ("synthetic",))
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(target_name, cipher, receipt["cipher_sha256"], identity, work / "retry", tools=tools)
        self.assertEqual(set(packages.iterdir()), {point, cipher})


if __name__ == "__main__":
    unittest.main()
