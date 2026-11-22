"""Allow a bounded correction of a future-dated predecessor, preserving its original row."""
from importlib import import_module

from django.db import migrations


TABLE = "accounts_financialstaterevision"
NAME = "accounts_financial_state_chain"
OLD_SQL = import_module("pam.accounts.migrations.0017_financial_state").Migration.operations[-1].sql
NEW_SQL = OLD_SQL.replace("p.as_of_date<=NEW.as_of_date", """(
              p.as_of_date<=NEW.as_of_date OR (
                p.as_of_date>date(NEW.created_at,'+8 hours')
                AND NEW.as_of_date<=date(NEW.created_at,'+8 hours')
                AND NEW.as_of_date>=COALESCE((
                  SELECT q.as_of_date FROM accounts_financialstaterevision q
                  WHERE q.owner_id=NEW.owner_id AND q.published_generation<NEW.published_generation
                  AND q.as_of_date<=date(NEW.created_at,'+8 hours')
                  ORDER BY q.published_generation DESC LIMIT 1
                ),NEW.as_of_date)
              )
            )""")


def change_guard(schema_editor, *, forward):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        if connection.vendor == "postgresql":
            cursor.execute("LOCK TABLE public.accounts_financialstaterevision IN ACCESS EXCLUSIVE MODE")
        if not forward:
            cursor.execute("""SELECT 1 FROM accounts_financialstaterevision n
                JOIN accounts_financialstaterevision p ON p.id=n.previous_revision_id
                WHERE p.as_of_date>n.as_of_date LIMIT 1""")
            if cursor.fetchone():
                raise ValueError("Cannot restore the prior financial guard after a correction has been recorded")
        if connection.vendor == "postgresql":
            from pam.core.postgresql_guards import switch_financial_date_guard
            switch_financial_date_guard(connection, forward=forward)
        elif connection.vendor == "sqlite":
            from pam.core.postgresql_guards import _normal_source
            cursor.execute("""SELECT name,sql FROM sqlite_master
                WHERE type='trigger' AND tbl_name=%s ORDER BY rowid""", [TABLE])
            peers = cursor.fetchall()
            expected, target = (OLD_SQL, NEW_SQL) if forward else (NEW_SQL, OLD_SQL)
            original = next((sql for name, sql in peers if name == NAME), "")
            if _normal_source(original) != _normal_source(expected):
                raise ValueError("Unexpected financial chain guard before migration")
            # Preserve SQLite's peer order on both upgrades and fresh bootstraps.
            for name, _ in peers:
                cursor.execute("DROP TRIGGER " + connection.ops.quote_name(name))
            for name, sql in peers:
                cursor.execute(target if name == NAME else sql)
        else:
            raise ValueError("Unsupported financial fact storage backend")


def forwards(apps, schema_editor):
    change_guard(schema_editor, forward=True)


def backwards(apps, schema_editor):
    change_guard(schema_editor, forward=False)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0019_dated_fund_checks")]
    operations = [migrations.RunPython(forwards, backwards)]
