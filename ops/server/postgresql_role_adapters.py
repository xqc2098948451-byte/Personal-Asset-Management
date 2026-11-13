"""Prepare PostgreSQL forward entries from the verified native trial sources."""

import re


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError('PostgreSQL native launcher anchor differs.')
    return source.replace(before, after, 1)


def runtime_source(source: bytes, *, role: str, added_paths: set[str]) -> bytes:
    """Retain the native entry graph and substitute its read-only scope database."""
    if role not in {'web', 'scheduler', 'intraday', 'observer', 'snapshot', 'backup'}:
        raise ValueError('Unknown PostgreSQL native role.')
    code = source.decode('utf-8')
    code = replace_once(code, "('asset-workspace-'+m['source_commit'])", f"('postgresql-{role}-'+m['source_commit'])")
    code = replace_once(code, '\n\ndef verify(expected):',
                        f'\n\nFILES = FILES | frozenset({tuple(sorted(added_paths))!r})\n\ndef verify(expected):')
    code = replace_once(code, '    sys.path.insert(0,str(BASE/\'backend\'))\n',
                        "    if not graph_only and os.environ.get('PAM_DATABASE_BACKEND') != 'postgresql':\n"
                        "        raise ValueError('POSTGRESQL_NATIVE_SELECTOR')\n"
                        "    sys.path.insert(0,str(BASE/'backend'))\n")

    # Production settings must resolve from the extension before any graph import
    # can initialize Django. Other sealed base modules retain their current order.
    code = replace_once(code, "    validate_code_seal(BASE,checked(BASE/'rc-manifest.json'),version=2)\n",
                        "    validate_code_seal(BASE,checked(BASE/'rc-manifest.json'),version=2)\n"
                        "    for name in ('config', 'core', 'jobs', 'authentication'):\n"
                        "        package = importlib.import_module('pam.' + name)\n"
                        '        if str(here/name) not in package.__path__:\n'
                        '            package.__path__.insert(0,str(here/name))\n')
    code = replace_once(code, "('pam.accounts','accounts'),('pam.history','history'),('pam.strategy','strategy'),('pam.core','core')",
                        "('pam.accounts','accounts'),('pam.history','history'),('pam.strategy','strategy'),"
                        "('pam.core','core'),('pam.authentication','authentication')")
    sqlite_scope_open = "with closing(sqlite3.connect('file:'+str(ROOT/'data/sqlite/pam-test.sqlite3')+'?mode=ro',uri=True,timeout=2))as db:"
    if code.count(sqlite_scope_open) != 2 or code.count('        import sqlite3\n        from contextlib import closing\n') != 2:
        raise ValueError('PostgreSQL native scope reader anchors differ.')
    code = code.replace('        import sqlite3\n        from contextlib import closing\n',
                        '        from pam.config.postgresql_production import read_production_scope_settings\n')
    code = code.replace(sqlite_scope_open, "with read_production_scope_settings(ROOT/'config') as db:")
    code = code.replace("db.execute('PRAGMA query_only=ON')", '')
    if role == 'web':
        # Waitress delegates to a custom WSGI factory in a separately sealed
        # prior extension. Check the completed graph before that factory runs.
        code = replace_once(code, "    if mode not in ('web','scheduler'):raise ValueError('REFERENCE_EXTENSION_MODE')\n",
                            "    if mode not in ('web','scheduler'):raise ValueError('REFERENCE_EXTENSION_MODE')\n"
                            "    if mode == 'web' and not probe:\n"
                            '        from pam.config.postgresql_preflight import verify_limited_database\n'
                            "        verify_limited_database(component='web')\n")
        code = replace_once(code, "    sys.argv=[str(root/prior['entry']),prior['manifest_sha256']]\n",
                            "    if mode == 'web':\n"
                            "        sys.modules['bond_market'] = importlib.import_module('pam.api.bond_market')\n"
                            "    sys.argv=[str(root/prior['entry']),prior['manifest_sha256']]\n")
    return checked_python(code, 'runtime.py')


def intraday_source(source: bytes) -> bytes:
    code = source.decode('utf-8')
    # The existing timer has no EnvironmentFile. Set the explicit selector only
    # after validating the manifest and byte-exact systemd service/timer bodies.
    code = replace_once(code, '    verify()\n    for line in',
                        "    verify()\n    os.environ['PAM_DATABASE_BACKEND'] = 'postgresql'\n    for line in")
    code = replace_once(code, '    runtime.install(manifest)\n',
                        '    runtime.install(manifest)\n'
                        '    from pam.jobs.scheduler import verify_scheduler_database\n'
                        "    verify_scheduler_database(component='intraday_reference')\n")
    return checked_python(code, 'intraday_runtime.py')


def checked_python(source, filename):
    source = re.sub(r'^ +$', '', source, flags=re.MULTILINE)
    compile(source, filename, 'exec')
    return source.encode('utf-8')
