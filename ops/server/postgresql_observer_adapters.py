"""Adapt the manifest-verified original observer and display entry points."""


def _replace(source, original, replacement):
    if source.count(original) != 1:
        raise ValueError('Original observer or display launcher differs.')
    return source.replace(original, replacement, 1)


def observer_source(source: bytes) -> bytes:
    """Keep all native scope validators and bind both of their reads to PostgreSQL."""
    source = _replace(source,
        b"(('pam.config','config'),('pam.market','market'),('pam.jobs','jobs')):",
        b"(('pam.config','config'),('pam.market','market'),('pam.jobs','jobs'),('pam.core','core')):")
    source = _replace(source,
        b"    validate_code_seal(runtime.BASE,runtime.checked(runtime.BASE/'rc-manifest.json'),version=2)\n", b"")
    source = _replace(source, b'    from pam.market import gold_runtime, gold_scope\n',
        b"    validate_code_seal(runtime.BASE,runtime.checked(runtime.BASE/'rc-manifest.json'),version=2)\n"
        b'    from pam.config.postgresql_production import read_production_scope_settings\n'
        b'    from pam.market import gold_runtime, gold_scope\n')
    for alias in (b'gold_db', b'db'):
        old = (b"with closing(sqlite3.connect('file:'+str(runtime.ROOT/'data/sqlite/pam-test.sqlite3')"
               b"+'?mode=ro',uri=True,timeout=2))" + (b' as ' if alias == b'gold_db' else b'as ') + alias + b':')
        new = b"with read_production_scope_settings(runtime.ROOT/'config') as " + alias + b':'
        source = _replace(source, old, new)
    if b'sqlite3.connect(' in source:
        raise ValueError('Unrecognized SQLite read in the original observer launcher.')
    source = _replace(source, b'    validate_source_database(profile)\n',
        b'    validate_source_database(profile)\n'
        b'    from pam.config.trial_monitor import collect_trial_status\n'
        b'    sample = collect_trial_status(profile)\n'
        b"    if (sample.get('database_backend') != 'postgresql' or sample.get('database') != 'OK'\n"
        b"        or sample.get('database_integrity') != 'PASSED' or 'backup_details' not in sample\n"
        b"        or sample.get('status') == 'STOP_REQUIRED'):\n"
        b"        raise ValueError('POSTGRESQL_MONITOR_SAMPLE_PREFLIGHT_FAILED')\n")
    source = _replace(source,
        b"    assert fund_live_scope.enabled(profile)and 'django'not in sys.modules\n"
        b"    print(json.dumps(dict(status='PASS',stdlib_only=True,fund_targets=58,profile_binding_preserved=True)))\n",
        b"    from django.apps import apps\n"
        b"    if not fund_live_scope.enabled(profile) or apps.ready:\n"
        b"        raise ValueError('POSTGRESQL_OBSERVER_SCOPE_OR_ORM_STATE')\n"
        b"    print(json.dumps(dict(status='PASS',orm_initialized=False,fund_targets=58,\n"
        b"        profile_binding_preserved=True,database=sample['database'],\n"
        b"        database_integrity=sample['database_integrity'],backup_status=sample['backup_details']['daily_status'])))\n")
    return source


def snapshot_write_guard_source(source: bytes) -> bytes:
    """Keep the guard inside the transaction while forwarding write options."""
    source = _replace(source,
        b"    def guarded_write(operation):\n",
        b"    def guarded_write(mutation, **options):\n")
    source = _replace(source,
        b"            return operation()\n        return write(checked_operation)\n",
        b"            return mutation()\n        return write(checked_operation, **options)\n")
    return source


def snapshot_source(source: bytes) -> bytes:
    """Reuse the sealed runtime, worker guards and cadence with the native backend."""
    source = _replace(source,
        b"    if mode not in ('loop','probe','migrate','rollback') or (mode=='loop') != bool(args):\n",
        b"    if mode not in ('loop','probe') or (mode=='loop') != bool(args):\n")
    source = _replace(source, b'    from django.db import connection\n',
        b'    from django.db import connection\n'
        b"    if connection.vendor != 'postgresql':\n"
        b"        raise ValueError('DISPLAY_POSTGRESQL_REQUIRED')\n"
        b'    from pam.config.postgresql_preflight import verify_limited_database\n'
        b"    verify_limited_database(component='display_snapshot')\n")
    source = _replace(source,
        b"        with connection.cursor() as cursor:\n            cursor.execute('PRAGMA query_only=ON')\n", b'')
    source = _replace(source, b"        assert disk-live in (set(), {target}) and not live-disk\n",
        b"        if disk != live or target not in live:\n"
        b"            raise ValueError('DISPLAY_POSTGRESQL_SCHEMA')\n")
    start = b"    if mode in ('migrate','rollback'):\n"
    end = b'    from pam.api import display_snapshot_worker, display_snapshots\n'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError('Original display migration path differs.')
    before, after = source.split(start)
    migration, worker = after.split(end)
    if not migration or b'executor.migrate' not in migration:
        raise ValueError('Original display migration body differs.')
    return snapshot_write_guard_source(before + end + worker)
