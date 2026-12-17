"""Build and verify a credential-scrubbed native PostgreSQL archive."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from ops.server import formal_native_backup as policy


RUNTIME = Path('/home/pamtest/pam-formal-runtime')
BIN = RUNTIME / 'postgresql/bin'
CONFIG = policy.FORMAL_ROOT / 'config'
BACKUPS = policy.FORMAL_ROOT / 'backups'
SCRATCH = policy.FORMAL_ROOT / 'backup-scratch'
SOURCE_SECRET = CONFIG / 'native-backup.password'
SCHEMA = CONFIG / 'native-backup.schema'
IDENTITY = CONFIG / 'native-release-recovery.key'
BOOTSTRAP = 'pam_formal_bootstrap'
SNAPSHOT = 'pam_formal_restore_backup'
VERIFY = 'pam_formal_restore_verify'
CATALOG = """SELECT c.relname, c.relkind, a.attname, a.atttypid::regtype::text,
                   a.atttypmod, a.attnotnull, a.attidentity, a.attgenerated,
                   pg_get_expr(ad.adbin, ad.adrelid)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
            LEFT JOIN pg_attrdef ad ON ad.adrelid=c.oid AND ad.adnum=a.attnum
            WHERE n.nspname='public' AND c.relkind IN ('r','p','S','v','m','f')
            ORDER BY c.relname, a.attnum"""


def native_env():
    options = {key: value for key, value in os.environ.items() if not key.startswith('PG')}
    options['LD_LIBRARY_PATH'] = str(RUNTIME / 'postgresql/lib/x86_64-linux-gnu')
    return options


def command(tool, *arguments, env=None, stdout=subprocess.DEVNULL, stdin=None):
    return subprocess.run([str(BIN / tool), *map(str, arguments)], env=env or native_env(),
                          stdin=stdin, stdout=stdout, stderr=subprocess.DEVNULL, check=True, timeout=900).stdout


def primary(user, password, *, autocommit=False):
    import psycopg

    return psycopg.connect(host=policy.HOST, hostaddr=policy.HOST, port=policy.PORT, dbname=policy.DATABASE,
                           user=user, password=password, connect_timeout=5, sslmode='disable', gssencmode='disable',
                           options='-c lock_timeout=5000 -c statement_timeout=600000 -c search_path=pg_catalog',
                           autocommit=autocommit)


def inventory(conn):
    columns = {}
    sequences = set()
    if conn.execute("""SELECT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                                      WHERE n.nspname='public' AND c.relrowsecurity)""").fetchone()[0]:
        raise ValueError('FORMAL_BACKUP_ROW_SECURITY_UNSUPPORTED')
    rows = conn.execute(CATALOG).fetchall()
    for name, kind, column, *_ in rows:
        if kind == 'S':
            sequences.add(name)
        elif kind == 'r':
            columns.setdefault(name, []).append(column)
        else:
            raise ValueError('FORMAL_BACKUP_UNSUPPORTED_RELATION_KIND')
    return columns, sorted(sequences)


def schema_digest(conn):
    queries = [
        CATALOG,
        """SELECT c.relname, k.conname, pg_get_constraintdef(k.oid), k.convalidated
           FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
           JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname='public' ORDER BY 1,2""",
        """SELECT tablename, indexname, indexdef
           FROM pg_indexes WHERE schemaname='public' ORDER BY 1,2""",
        """SELECT c.relname,t.tgname,t.tgenabled,pg_get_triggerdef(t.oid)
           FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
           JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY 1,2""",
        """SELECT p.proname,pg_get_function_identity_arguments(p.oid),pg_get_functiondef(p.oid)
           FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
           WHERE n.nspname='public' AND p.prokind IN ('f','p') ORDER BY 1,2""",
        """SELECT sequencename,data_type,start_value,min_value,max_value,increment_by,cycle,cache_size
           FROM pg_sequences WHERE schemaname='public' ORDER BY 1""",
    ]
    return hashlib.sha256(repr([conn.execute(query).fetchall() for query in queries]).encode()).hexdigest()


def bootstrap_password():
    raw = policy._read_private(CONFIG / 'bootstrap.private', 4096)
    if '\n' in raw or re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', raw):
        values = [line.split('=', 1)[1].strip().strip('"\'') for line in raw.splitlines()
                  if '=' in line and 'PASS' in line.split('=', 1)[0]]
        if len(values) != 1:
            raise ValueError('FORMAL_BOOTSTRAP_CONFIGURATION_INVALID')
        return values[0]
    return raw.strip()


def provision(*, refresh=False):
    """Authorize the schema and column grants. Daily operation needs only the backup role."""
    from psycopg import sql

    policy.validate_environment(os.environ, policy.FORMAL_ROOT)
    for directory in (policy.FORMAL_ROOT, CONFIG):
        policy._private_directory(directory)
    for directory in (BACKUPS, SCRATCH):
        directory.mkdir(mode=0o700, exist_ok=True)
        policy._private_directory(directory)
    if refresh and not (SOURCE_SECRET.is_file() and SCHEMA.is_file()):
        raise ValueError('FORMAL_BACKUP_PROVISION_REQUIRED')
    if not refresh and (SOURCE_SECRET.exists() or SCHEMA.exists()):
        raise ValueError('FORMAL_BACKUP_PROVISION_ALREADY_EXISTS')
    isolated_key()
    admin_password = bootstrap_password()
    password = policy.read_backup_password(SOURCE_SECRET) if refresh else secrets.token_urlsafe(40)
    with TemporaryDirectory(prefix='.provision-', dir=CONFIG) as path:
        staged = Path(path)
        with primary(BOOTSTRAP, admin_password) as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            ident = conn.execute(policy._SOURCE_IDENTITY).fetchone()
            if ident != (policy.HOST, policy.PORT, policy.DATABASE, BOOTSTRAP, BOOTSTRAP, False):
                raise ValueError('FORMAL_BACKUP_BOOTSTRAP_IDENTITY')
            tables, sequences = inventory(conn)
            fingerprint = schema_digest(conn)
            system_id, = conn.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()
            snapshot, = conn.execute('SELECT pg_export_snapshot()').fetchone()
            command('pg_dump', '-h', policy.HOST, '-p', policy.PORT, '-U', BOOTSTRAP, '-d', policy.DATABASE,
                    '--schema=public', '--schema-only', '--no-owner', '--no-privileges', '--format=custom',
                    '--snapshot=' + snapshot, '--file=' + str(staged / 'schema'),
                    env={**native_env(), 'PGPASSWORD': admin_password})
            role = sql.Identifier(policy.BACKUP_ROLE)
            if not refresh:
                conn.execute(sql.SQL('CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE '
                                     'NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 2 PASSWORD {}')
                             .format(role, sql.Literal(password)))
            conn.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(sql.Identifier(policy.DATABASE), role))
            conn.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(role))
            conn.execute(sql.SQL('GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {}').format(role))
            for table, cols in tables.items():
                if refresh:
                    conn.execute(sql.SQL('REVOKE SELECT ON TABLE {} FROM {}').format(relation(table), role))
                    conn.execute(sql.SQL('REVOKE SELECT ({}) ON TABLE {} FROM {}')
                                 .format(sql.SQL(', ').join(map(sql.Identifier, cols)), relation(table), role))
                if ('public', table) in policy._NO_SOURCE_ROWS:
                    continue
                approved = [sql.Identifier(col) for col in cols if ('public', table, col) not in policy._SENSITIVE_COLUMNS]
                selection = (sql.SQL('') if len(approved) == len(cols)
                             else sql.SQL(' ({})').format(sql.SQL(', ').join(approved)))
                conn.execute(sql.SQL('GRANT SELECT{} ON TABLE {} TO {}').format(selection, relation(table), role))
            for sequence in sequences:
                conn.execute(sql.SQL('GRANT SELECT ON SEQUENCE {} TO {}').format(relation(sequence), role))
        for name, content in (('password', password), ('system-id', system_id), ('schema.sha256', fingerprint)):
            (staged / name).write_text(content + '\n', encoding='ascii')
        for item in staged.iterdir():
            item.chmod(0o600)
            os.replace(item, CONFIG / ('native-backup.' + item.name))
    policy.preflight()
    print('Formal backup credential and schema preflight passed.')


def relation(table):
    from psycopg import sql

    return sql.Identifier('public', table)


def isolated_key():
    policy._read_private(IDENTITY, 4096)
    return command('age-keygen', '-y', IDENTITY, stdout=subprocess.PIPE).decode('ascii').strip()


@contextmanager
def isolated_cluster(root):
    # Bind loopback only with a random per-run SCRAM secret. The private socket is used for the owner.
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    if port == policy.PORT:
        raise ValueError('FORMAL_BACKUP_TARGET_PORT_COLLISION')
    data = root / 'pg'
    command('initdb', '-D', data, '-U', 'pam_backup_scratch', '-E', 'UTF8', '--no-locale',
            '--auth-local=trust', '--auth-host=scram-sha-256')
    # A short private socket path avoids PostgreSQL's Unix socket length limit.
    with TemporaryDirectory(prefix='pam-bk-sock-', dir='/tmp') as socket_root:
        command('pg_ctl', '-D', data, '-l', root / 'postgres.log', '-o',
                f'-c listen_addresses=127.0.0.1 -p {port} -k {socket_root} -c unix_socket_permissions=0700',
                '-w', 'start')
        try:
            yield socket_root, port
        finally:
            command('pg_ctl', '-D', data, '-m', 'fast', '-w', 'stop')


def target(socket_root, port, database):
    import psycopg

    if database not in ('postgres', SNAPSHOT, VERIFY) or port == policy.PORT:
        raise ValueError('FORMAL_BACKUP_TARGET_BINDING')
    return psycopg.connect(host=socket_root, port=port, dbname=database, user='pam_backup_scratch',
                           autocommit=True, connect_timeout=5)


def target_cli(socket_root, port, database):
    return ('-h', socket_root, '-p', port, '-U', 'pam_backup_scratch', '-d', database)


def restore(socket_root, port, database, archive, *options):
    command('pg_restore', *target_cli(socket_root, port, database), '--no-owner', '--no-privileges',
            '--exit-on-error', '--single-transaction', *options, archive)


def projection(table, columns):
    from psycopg import sql

    fields = []
    for column in columns:
        value = sql.Identifier(column)
        if ('public', table, column) in policy._SENSITIVE_COLUMNS:
            value = sql.SQL("'!'::varchar") if table == 'auth_user' else sql.SQL(
                'NULL::timestamptz' if column.endswith('_at') else 'NULL::varchar')
        elif table == 'managed_accounts_managedaccount' and column == 'state':
            value = sql.SQL("CASE WHEN state = 'PENDING' THEN 'DISABLED' ELSE state END")
        fields.append(sql.SQL('{} AS {}').format(value, sql.Identifier(column)))
    return sql.SQL(', ').join(fields)


def ordered_copy(table, fields):
    from psycopg import sql

    return sql.SQL('COPY (SELECT r.* FROM (SELECT {} FROM {}) r ORDER BY r::text COLLATE "C") TO STDOUT'
                   ).format(fields, relation(table))


def digest_copy(conn, query, destination=None):
    digest = hashlib.sha256()
    with conn.cursor().copy(query) as rows:
        for chunk in rows:
            digest.update(chunk)
            if destination is not None:
                destination.write(chunk)
    return digest.hexdigest()


def check_disk():
    if min(shutil.disk_usage(root).free for root in (BACKUPS, SCRATCH)) < policy.MINIMUM_FREE_BYTES:
        raise ValueError('FORMAL_BACKUP_DISK_HEADROOM_INSUFFICIENT')


def clone_rows(source, scratch, tables, sequences):
    from psycopg import sql

    digests = {}
    for table, columns in tables.items():
        check_disk()
        if ('public', table) in policy._NO_SOURCE_ROWS:
            digests[table] = hashlib.sha256().hexdigest()
            continue
        into = sql.SQL('COPY {} ({}) FROM STDIN').format(relation(table), sql.SQL(', ').join(map(sql.Identifier, columns)))
        with scratch.cursor().copy(into) as rows:
            digests[table] = digest_copy(source, ordered_copy(table, projection(table, columns)), rows)
    for sequence in sequences:
        value, called = source.execute(sql.SQL('SELECT last_value,is_called FROM {}').format(relation(sequence))).fetchone()
        scratch.execute('SELECT setval(%s::regclass,%s,%s)', (relation(sequence).as_string(), value, called))
    return digests


def assert_restored_rows(conn, digests):
    from psycopg import sql

    tables, _ = inventory(conn)
    if tables.keys() != digests.keys():
        raise ValueError('FORMAL_BACKUP_RESTORE_INVENTORY_DIFFERS')
    for table, expected in digests.items():
        check_disk()
        if digest_copy(conn, ordered_copy(table, sql.SQL('*'))) != expected:
            raise ValueError('FORMAL_BACKUP_RESTORE_TABLES_DIFFER')


def restricted_preflight(conn, port, release):
    from psycopg import sql

    app = sql.Identifier(policy.APPLICATION_ROLE)
    password = secrets.token_urlsafe(32)
    key = secrets.token_hex(32)
    conn.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(app, sql.Literal(password)))
    conn.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(sql.Identifier(VERIFY)))
    conn.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(sql.Identifier(VERIFY), app))
    conn.execute(sql.SQL('REVOKE CREATE ON SCHEMA public FROM PUBLIC'))
    conn.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(app))
    conn.execute(sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}').format(app))
    conn.execute(sql.SQL('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}').format(app))
    conn.execute('CREATE SCHEMA pam_private; REVOKE ALL ON SCHEMA pam_private FROM PUBLIC')
    conn.execute('CREATE TABLE pam_private.market_capability_key (singleton boolean PRIMARY KEY CHECK (singleton), '
                 'key bytea NOT NULL CHECK (octet_length(key) = 32))')
    conn.execute('INSERT INTO pam_private.market_capability_key VALUES (true, %s)', (bytes.fromhex(key),))
    environment = {
        **native_env(), 'PAM_FORMAL_PG_DATABASE': VERIFY, 'PAM_MANAGED_RESTORE_DATABASE': VERIFY,
        'PAM_FORMAL_PG_USER': policy.APPLICATION_ROLE, 'PAM_FORMAL_PG_PORT': str(port),
        'PAM_FORMAL_PG_PASSWORD': password, 'PAM_PG_CAPABILITY_KEY': key, 'PAM_FORMAL_SCHEDULER_ENABLED': '0',
    }
    code = ('import django; django.setup(); '
            'from pam.config.postgresql_preflight import verify_local_database; '
            'print(verify_local_database(component="web"))')
    check = subprocess.run([sys.executable, '-B', '-c', code], cwd=release / 'backend', env=environment,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=90)
    if check.returncode:
        # Only fixed diagnostic stage labels are safe to carry to the service log.
        raise ValueError('FORMAL_BACKUP_RESTRICTED_PREFLIGHT_FAILED')
    guards = int(check.stdout.strip())
    if guards < 1:
        raise ValueError('FORMAL_BACKUP_GUARDS_UNVERIFIED')
    return guards


def backup_and_restore(release, on_sealed, *, on_stage=lambda stage: None):
    on_stage('export')
    policy.preflight()
    recipient = isolated_key()
    schema_expected = policy._read_private(CONFIG / 'native-backup.schema.sha256', 65)
    schema_info = SCHEMA.lstat()
    if (not re.fullmatch('[0-9a-f]{64}', schema_expected) or SCHEMA.is_symlink() or not SCHEMA.is_file()
            or schema_info.st_uid != os.geteuid() or schema_info.st_mode & 0o077):
        raise ValueError('FORMAL_BACKUP_SCHEMA_UNVERIFIED')
    with TemporaryDirectory(prefix='.native-round-', dir=SCRATCH) as path:
        root = Path(path)
        with isolated_cluster(root) as (socket_root, port):
            with target(socket_root, port, 'postgres') as conn:
                conn.execute('CREATE DATABASE ' + SNAPSHOT)
                conn.execute('CREATE DATABASE ' + VERIFY)
            for database in (SNAPSHOT, VERIFY):
                with target(socket_root, port, database) as conn:
                    conn.execute('DROP SCHEMA public')
            restore(socket_root, port, SNAPSHOT, SCHEMA, '--section=pre-data')
            with target(socket_root, port, SNAPSHOT) as scratch:
                scratch.execute('CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public')
                with primary(policy.BACKUP_ROLE, policy.read_backup_password(SOURCE_SECRET)) as source:
                    source.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    policy.verify_source_identity(source.execute(policy._SOURCE_IDENTITY).fetchone())
                    if schema_digest(source) != schema_expected:
                        raise ValueError('FORMAL_BACKUP_SOURCE_SCHEMA_CHANGED')
                    tables, sequences = inventory(source)
                    digests = clone_rows(source, scratch, tables, sequences)
            restore(socket_root, port, SNAPSHOT, SCHEMA, '--section=post-data')
            check_disk()
            archive = root / 'native.dump'
            command('pg_dump', *target_cli(socket_root, port, SNAPSHOT), '--schema=public', '--format=custom',
                    '--no-owner', '--no-privileges', '--file=' + str(archive))
            on_stage('encrypt')
            ciphertext = root / 'native.dump.age'
            command('age', '-r', recipient, '-o', ciphertext, archive)
            ciphertext.chmod(0o600)
            with ciphertext.open('rb') as fd:
                digest = hashlib.file_digest(fd, 'sha256').hexdigest()
                os.fsync(fd.fileno())
            on_stage('publish')
            final = BACKUPS / (digest + '.age')
            os.link(ciphertext, final)
            on_sealed(digest, final.stat().st_size)
            on_stage('restore')
            # Verify the encrypted archive selected for transfer, not the first plaintext build.
            check_disk()
            restored = root / 'verified.dump'
            command('age', '-d', '-i', IDENTITY, '-o', restored, final)
            restore(socket_root, port, VERIFY, restored)
            on_stage('verify')
            with target(socket_root, port, VERIFY) as conn:
                conn.execute('CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public')
                assert_restored_rows(conn, digests)
                guards = restricted_preflight(conn, port, release)
    return len(digests), guards
