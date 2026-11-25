"""Read PostgreSQL split inputs under one read-only snapshot and body lease."""
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timezone
from hashlib import sha256
from uuid import UUID

from django.apps import apps
from django.db import transaction
from django.db.migrations.loader import MigrationLoader
from django.db.models import JSONField

from . import split_contract as personal
from .package import BackupInvalid
from .split_restore import _bootstrap, bounded_restore_databases


SCHEMA_SCRATCH_BYTES = 32 * 1024 * 1024


def sqlite_scalar(value):
    """Encode native values in the scalar representation of split backup v2."""
    if type(value) is bool:
        return int(value)
    if isinstance(value, UUID):
        return value.hex
    if isinstance(value, datetime):
        return str(value.astimezone(timezone.utc).replace(tzinfo=None))
    if isinstance(value, date):
        return value.isoformat()
    if value is None or type(value) in (int, str):
        return value
    raise BackupInvalid('Unsupported PostgreSQL split scalar.')


class PostgreSQLSnapshot:
    def __init__(self, database, columns, migration_rows):
        self.database = database
        self.columns = columns
        self.migrations = migration_rows
        self.table_hashes = {}
        self.json_columns = {(model._meta.db_table, field.column)
            for model in apps.get_models(include_auto_created=True) for field in model._meta.local_fields
            if isinstance(field, JSONField)}

    def table_columns(self, table):
        return self.columns.get(table, set())

    def table_rows(self, table, columns, limit):
        if not set(columns) <= self.table_columns(table):
            raise BackupInvalid('PostgreSQL split column inventory differs.')
        quote = self.database.ops.quote_name
        selected = ','.join(quote(column) + ('::text' if (table, column) in self.json_columns else '')
                           for column in columns)
        query = f'SELECT {selected} FROM public.{quote(table)} LIMIT %s'
        # A named cursor prevents the driver from buffering a complete source
        # table before the split contracts can enforce their row/byte bounds.
        with self.database.chunked_cursor() as cursor:
            cursor.execute(query, (limit,))
            digest = sha256()
            row_digests = []
            while batch := cursor.fetchmany(128):
                for row in batch:
                    values = tuple(sqlite_scalar(value) for value in row)
                    row_digests.append(sha256(personal.canonical(values)).digest())
                    yield values
            for row_digest in sorted(row_digests):
                digest.update(row_digest)
            self.table_hashes[table, columns] = (len(row_digests), digest.hexdigest())

    def table_has_rows(self, table):
        if table not in self.columns:
            raise BackupInvalid('PostgreSQL split table is missing.')
        with self.database.cursor() as cursor:
            cursor.execute(f'SELECT 1 FROM public.{self.database.ops.quote_name(table)} LIMIT 1')
            return cursor.fetchone() is not None

    def has_new_nav_source(self):
        with self.database.cursor() as cursor:
            cursor.execute('SELECT 1 FROM public.market_marketsource WHERE identifier LIKE ANY(%s) LIMIT 1',
                (['eid-nav-%', 'official-live-nav-%', 'official-dividend-nav-%', 'official-gold-nav-%'],))
            return cursor.fetchone() is not None

    def digest(self, schema_hash):
        return personal.digest(dict(format='pam-postgresql-split-input-v1', schema_hash=schema_hash,
            migrations=self.migrations, inputs=[(table, columns, *summary)
                for (table, columns), summary in sorted(self.table_hashes.items())]))


@contextmanager
def postgresql_snapshot(database, *, scoped_reader=False):
    if database.vendor != 'postgresql' or database.in_atomic_block or not database.get_autocommit():
        raise BackupInvalid('PostgreSQL split backup requires an idle PostgreSQL connection.')
    with transaction.atomic(using=database.alias, durable=True), database.cursor() as cursor:
        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        cursor.execute('SELECT transaction_timestamp(), pg_current_snapshot()')
        cutoff, _ = cursor.fetchone()
        cursor.execute('SELECT app,name FROM public.django_migrations ORDER BY app,name')
        migrations = [list(row) for row in cursor.fetchall()]
        loader = MigrationLoader(None)
        if migrations != sorted([list(key) for key in loader.disk_migrations]):
            raise BackupInvalid('PostgreSQL split source migrations are incompatible.')
        expected = {model._meta.db_table: {field.column for field in model._meta.local_concrete_fields}
            for model in loader.project_state().apps.get_models(include_auto_created=True)
            if model._meta.can_migrate(database)}
        expected['django_migrations'] = {'id', 'app', 'name', 'applied'}
        if scoped_reader:
            # Column-level SELECT grants must not require access to unrelated
            # application data just to verify the installed schema inventory.
            cursor.execute("""SELECT c.relname, a.attname FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
                WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
                  AND a.attnum > 0 AND NOT a.attisdropped""")
        else:
            cursor.execute("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema='public'")
        columns = defaultdict(set)
        for table, column in cursor.fetchall():
            columns[table].add(column)
        if columns != expected:
            raise BackupInvalid('PostgreSQL split source schema is incompatible.')
        yield PostgreSQLSnapshot(database, columns, migrations), cutoff


def create_restore_schema(path, tables, migrations):
    """Produce the canonical guarded SQLite schema using trusted migrations."""
    with bounded_restore_databases(SCHEMA_SCRATCH_BYTES):
        return _bootstrap(path, tables, {'migrations': migrations}, derive_schema_hash=True)
