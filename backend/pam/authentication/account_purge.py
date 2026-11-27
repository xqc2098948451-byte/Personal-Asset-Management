"""Transactional cleanup for a disabled investor."""

from importlib import import_module

from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.db import connection, transaction
from django.utils.crypto import salted_hmac

from pam.core.transactions import require_short_write_transaction

from .models import LoginAttempt


_PLAN = import_module('pam.managed_accounts.migrations.0002_account_admin_enhancements').PURGE_PLAN


def revoke_account_sessions(owner_id):
    identity = str(owner_id)
    keys = [session.session_key for session in Session.objects.only('session_key', 'session_data').iterator()
            if session.get_decoded().get(SESSION_KEY) == identity]
    for start in range(0, len(keys), 500):
        Session.objects.filter(session_key__in=keys[start:start + 500]).delete()


def _purge_sqlite(cursor, owner_id):
    for table, predicate in _PLAN:
        params = [owner_id] * predicate.count('@owner@')
        predicate = predicate.replace('@owner@', '%s')
        cursor.execute(f'SELECT 1 FROM {table} WHERE {predicate} LIMIT 1', params)
        if cursor.fetchone() is None:
            continue
        cursor.execute(
            "SELECT name, sql FROM main.sqlite_master WHERE type = 'trigger' AND tbl_name = %s ORDER BY rowid",
            [table],
        )
        triggers = cursor.fetchall()
        for name, _ in triggers:
            quoted_name = '"' + name.replace('"', '""') + '"'
            cursor.execute(f'DROP TRIGGER main.{quoted_name}')
        cursor.execute(f'DELETE FROM {table} WHERE {predicate}', params)
        for _, sql in triggers:
            cursor.execute(sql)


def purge_account_data(owner_id: int):
    from pam.managed_accounts.models import ManagedAccount

    from .managed_accounts import AccountRejected

    # Authorization and exact username confirmation are checked by delete_account
    # in the same serialized write as the purge.
    require_short_write_transaction()
    with transaction.atomic(), connection.cursor() as cursor:
        if not ManagedAccount.objects.filter(pk=owner_id, role=ManagedAccount.INVESTOR,
                                             state=ManagedAccount.DISABLED).exists():
            raise AccountRejected('ACCOUNT_NOT_DISABLED', 409)
        if connection.vendor == 'postgresql':
            cursor.execute("SELECT pg_catalog.has_schema_privilege('pam_private', 'USAGE')")
            if cursor.fetchone()[0]:
                cursor.execute('SELECT pam_private.purge_managed_account(%s)', [owner_id])
            else:
                cursor.execute('SELECT public.pam_purge_managed_account(%s)', [owner_id])
        else:
            _purge_sqlite(cursor, owner_id)
        revoke_account_sessions(owner_id)
        identifier = salted_hmac('pam.authentication.account', str(owner_id), algorithm='sha256').hexdigest()
        LoginAttempt.objects.filter(dimension='account', identifier=identifier).delete()
