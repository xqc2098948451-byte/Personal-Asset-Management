"""Bounded proof via the candidate's authentic loaders. No job entry is executed."""
import importlib
import importlib.util
import os
import secrets
from pathlib import Path
import sys

from inventory import CONFIG, ROOT, public_origin, require
from model import DIVIDEND_BENCHMARK_RESOURCE

BASE = ROOT / 'releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800'


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    item = importlib.util.module_from_spec(spec)
    sys.modules[name] = item
    spec.loader.exec_module(item)
    return item


def environment():
    import psycopg
    original = psycopg.connect
    def readonly_connection(*args, **kwargs):
        # The role's libpq OPTIONS takes priority over PGOPTIONS. Append to that exact connection.
        kwargs['options'] = kwargs.get('options', '') + ' -c default_transaction_read_only=on'
        db = original(*args, **kwargs)
        if db.pgconn.exec_(b'SHOW default_transaction_read_only').get_value(0, 0) != b'on':
            db.close()
            raise ValueError('PROBE_READ_ONLY_CONNECTION')
        return db
    psycopg.connect = readonly_connection
    os.chdir(BASE / 'backend')
    os.environ.update(
        DJANGO_SETTINGS_MODULE='pam.config.production', PAM_ENVIRONMENT='isolated_linux_test',
        PAM_TRANSPORT_MODE='https', PAM_RELEASE_ROOT=str(BASE), PAM_DATA_ROOT=str(ROOT / 'data'),
        PAM_CONFIG_ROOT=str(CONFIG), PAM_DB_PATH=str(ROOT / 'data/sqlite/pam-test.sqlite3'),
        PAM_TEST_ORIGIN=public_origin(),
        PAM_SECRET_KEY=secrets.token_urlsafe(48), PGOPTIONS='-c default_transaction_read_only=on',
        PAM_DATABASE_BACKEND='postgresql', PAM_PG_LOCAL_SOCKET='1',
        PAM_SNAPSHOT_RUNTIME_ENABLED='1',
    )


def origin(root, source, destination):
    if source == DIVIDEND_BENCHMARK_RESOURCE:
        require(destination == source, 'DIVIDEND_METADATA_PLACEMENT')
        from pam.market import dividend_benchmarks
        require(dividend_benchmarks.files('pam.market') == root / 'market',
                'DIVIDEND_METADATA_ORIGIN')
        dividend_benchmarks.mappings()
        return
    name = 'pam.' + source.removesuffix('.py').replace('/', '.')
    item = importlib.import_module(name)
    require(Path(item.__file__).resolve() == root / destination, f'MODULE_ORIGIN_{name}')
    return item


def schema_check():
    from django.db import connection, transaction
    from django.db.migrations.loader import MigrationLoader
    require(connection.vendor == 'postgresql', 'NATIVE_POSTGRESQL_REQUIRED')
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            cursor.execute('SHOW transaction_read_only')
            require(cursor.fetchone()[0] == 'on', 'SCHEMA_READ_ONLY')
        loader = MigrationLoader(connection)
        require(set(loader.disk_migrations) == set(loader.applied_migrations), 'PENDING_SCHEMA_CHANGE')
        return len(loader.applied_migrations)


def program(role, root, seal, changes):
    runtime = module('_candidate_runtime', root / 'runtime.py')
    manifest = runtime.install(seal)
    for item in changes:
        origin(root, item['source'], item['member'])
    if role in ('web', 'scheduler'):
        runtime.entry(role, manifest, probe=True)
    from pam.config.postgresql_preflight import verify_limited_database
    guards = verify_limited_database(component='display_snapshot' if role == 'display_snapshots' else role)
    require(type(guards) is int and guards > 0, 'POSTGRESQL_GUARD_COUNT')
    schema_count = schema_check()
    if role in ('web', 'display_snapshots'):
        from django.urls import resolve
        from pam.api.display_snapshot_registry import specs
        routes = [spec.path for spec in specs() if spec.path.startswith('/api/')]
        require(len(routes) > 0 and all(resolve(path) for path in routes), 'ROUTE_GRAPH')
        return dict(migrations=schema_count, guards=guards, routes=len(routes))
    return dict(migrations=schema_count, guards=guards)


def backup(root, seal, own, dependency, inherited):
    wrapper = module('_candidate_wrapper', root / 'backup_runtime.py')
    dependency_root = Path(dependency['root'])
    members = {item['source']: item['member'] for item in inherited}
    result = {}

    def inspect(prior, args, remaining):
        prior.install_proof()
        for item in own:
            origin(root, item['source'], item['member'])
        for source, member in members.items():
            origin(dependency_root, source, member)
        # The original wrapper injects the capacity guard into trial_v2.
        from pam.backup import trial_v2, retirement, split_market, split_restore
        require(Path(trial_v2.__file__).parent == root, 'BACKUP_WRAPPER_ORIGIN')
        require(all(Path(item.__file__).parent == dependency_root / 'backup'
                    for item in (retirement, split_market, split_restore)), 'BACKUP_DEPENDENCY_ORIGIN')
        status = origin(dependency_root, 'config/trial_backup_status.py', 'config/trial_backup_status.py')
        daily_completion = getattr(status, 'daily_receipt_completion', None)
        require(callable(daily_completion)
                and daily_completion({'status': 'BACKUP_ENCRYPTED_LOCAL_ONLY', 'completed_at': 'daily'}) == 'daily'
                and daily_completion({'status': 'EXISTING_PAIR_CHECK_ONLY', 'daily_completed_at': 'daily'}) == 'daily',
                'BACKUP_DAILY_RECEIPT_CONTRACT')
        from django.db import connection, transaction
        from pam.backup.product_summaries import validate_originals
        from pam.market.evidence import BodyStore
        from pam.market.fund_product_summary_models import (
            FundProductSummaryEvidence, FundProductSummaryResult, FundProductSummarySnapshot,
        )
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                cursor.execute('SHOW transaction_read_only')
                require(cursor.fetchone()[0] == 'on', 'ARCHIVE_REPLAY_READ_ONLY')
            evidence = {item.pk: item for item in FundProductSummaryEvidence.objects.select_related('body', 'attempt')}
            snapshots = {item.pk: item for item in FundProductSummarySnapshot.objects.select_related('document__body')}
            results = {item.pk: item for item in FundProductSummaryResult.objects.select_related('attempt')}
            validate_originals(dict(market_fundproductsummaryevidence=evidence,
                                    market_fundproductsummarysnapshot=snapshots,
                                    market_fundproductsummaryresult=results),
                               BodyStore(ROOT / 'data/raw-bodies').read)
        result.update(evidence=len(evidence), snapshots=len(snapshots), results=len(results))

    sys.argv = [str(root / 'backup_runtime.py'), '--manifest-sha', seal, 'manage']
    wrapper.main(probe=inspect)
    require(bool(result), 'BACKUP_PROBE_NOT_CALLED')
    return result


def observer(role, root, seal, changes, drained):
    loader = module('_candidate_observer', root / 'observer_runtime.py')
    sys.argv = [str(root / 'observer_runtime.py'), '--manifest-sha', seal, 'probe']
    require(loader.main() == 0, 'OBSERVER_PROBE')
    for item in changes:
        origin(root, item['source'], item['member'])
    if role == 'backup_finish':
        # Both functions are loaded via the existing observer search path.
        finish = origin(root, 'config/trial_backup_finish.py', 'config/trial_backup_finish.py')
        outcome = origin(root, 'config/trial_backup_outcome.py', 'config/trial_backup_outcome.py')
        if drained:
            outcome.assert_resume_safe(finish._profile())
    return dict(backup_probe=True, drained_proof=drained)
