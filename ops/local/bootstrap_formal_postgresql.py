"""Build an empty managed-account PostgreSQL database from a fresh migration seed."""

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from rehearse_postgresql import (check_sequences, configure_runtime_role, copy_model, reconcile,
                                 sqlite_inventory, transfer_migration_history)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
    import django
    from django.conf import settings

    if settings.SETTINGS_MODULE != 'pam.config.formal':
        raise ValueError('Select the dedicated formal settings before creating the schema.')
    runtime = settings.DATABASES['default']
    operator = os.environ.get('PAM_FORMAL_PG_BOOTSTRAP_USER', '')
    password = os.environ.get('PAM_FORMAL_PG_BOOTSTRAP_PASSWORD', '')
    if (operator == runtime['USER'] or not re.fullmatch(r'pam_formal_[a-z0-9_]{1,48}', operator)
            or not 16 <= len(password) <= 256 or any(c in password for c in '\x00\r\n')):
        raise ValueError('Use a separate formal database owner and runtime role.')
    if sys.argv[1:] != [runtime['NAME']]:
        raise ValueError('Supply the exact database name of the empty formal destination.')

    with TemporaryDirectory(prefix='pam-formal-empty-schema-') as scratch:
        settings.PAM_DISPLAY_SNAPSHOTS_ENABLED = False
        settings.DATABASES = {'default': {
            'ENGINE': 'django.db.backends.sqlite3', 'NAME': str(Path(scratch) / 'schema.scratch.sqlite3'),
            'OPTIONS': {'transaction_mode': 'IMMEDIATE', 'init_command': 'PRAGMA recursive_triggers=ON;'},
        }, 'rehearsal': {**deepcopy(runtime), 'USER': operator, 'PASSWORD': password}}
        django.setup()
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connections, transaction
        from django.db.migrations.loader import MigrationLoader
        from pam.core.postgresql_guards import install_postgresql_guards
        from pam.market.postgresql import install_market_capability_function
        from pam.managed_accounts.models import ManagedAccount

        source, target = connections['default'], connections['rehearsal']
        try:
            call_command('migrate', database='default', interactive=False, verbosity=0)
            if get_user_model().objects.exists() or ManagedAccount.objects.exists():
                raise ValueError('Formal schema seed unexpectedly contains identities.')
            models = sorted((m for m in MigrationLoader(source).project_state().apps.get_models(include_auto_created=True)
                             if m._meta.can_migrate(target)), key=lambda m: m._meta.db_table)
            triggers = sqlite_inventory(source, models)
            with transaction.atomic(using='rehearsal'), target.cursor() as cursor:
                cursor.execute('SELECT host(inet_server_addr()), current_database(), current_user')
                if cursor.fetchone() != ('127.0.0.1', runtime['NAME'], operator) or target.introspection.table_names():
                    raise ValueError('Formal initialization requires the exact empty database.')
                # Serializes two bootstrap invocations without changing the routine business locks.
                cursor.execute('SELECT pg_advisory_xact_lock(%s)', [734091729156225714])
                if target.introspection.table_names():
                    raise ValueError('Formal schema already initialized.')
                with target.schema_editor() as editor:
                    for model in models:
                        if not model._meta.auto_created:
                            editor.create_model(model)
                cursor.execute('SET CONSTRAINTS ALL DEFERRED')
                for model in models:
                    copy_model(model, target)
                target.check_constraints()
                counts = reconcile(models)
                check_sequences(source, target, models, False)
                transfer_migration_history(source, target, False)
                install_market_capability_function(target)
                guards = install_postgresql_guards(target)
                if guards != len(triggers):
                    raise ValueError('Formal native guards do not match the clean seed inventory.')
                configure_runtime_role(target, formal_role=runtime['USER'])
            print(json.dumps({'tables': len(counts), 'guards': guards, 'initial_users': 0}))
        finally:
            connections.close_all()


if __name__ == '__main__':
    main()
