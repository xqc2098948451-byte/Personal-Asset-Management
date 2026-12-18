"""Operator exports for formal account control and shared market evidence."""

import io
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path

from django.apps import apps
from django.db import connection

from pam.market.body_intents import storage_lock
from pam.market.evidence import BodyStore

from . import split_all_sources_contract as market
from . import split_contract as contract
from . import split_market_contract as market_base
from .managed_private import require_managed_backup_source, write_managed_ciphertext
from .package import BackupInvalid, _safe_root
from .postgresql_split import postgresql_snapshot

MANAGED_IDENTITY = 'pam-managed-account-control-v1'
SHARED_MARKET = 'pam-managed-shared-market-v1'
_PUBLIC_FACTS = ['bodyreference', 'bondcollectionfailure', 'bondinstrumentrevision', 'bondmetricsnapshot', 'bondquotecurrent', 'bondquotepublication', 'bondquoteside', 'bondquotesnapshot', 'bondreferencesnapshot', 'bondrevisionevidence', 'bondsourceadmission', 'calendarcheck', 'calendardocument', 'calendarrevision', 'dailyreferencesnapshot', 'dividenddatarevision', 'dividendreturnobservation', 'evidenceparse', 'funddisclosure', 'fundfeesnapshot', 'fundmetadatarevision', 'fundproductsummaryattempt', 'fundproductsummaryevidence', 'fundproductsummaryresult', 'fundproductsummarysnapshot', 'fundreturnattempt', 'fundreturncomparison', 'fundreturnevidence', 'fundreturninput', 'fundreturnresult', 'funduniverseartifact', 'funduniversecurrent', 'funduniversemember', 'funduniversepublication', 'funduniversesnapshot', 'funduniversevalidationclosure', 'funduniversevalidationwindow', 'goldfunddatarevision', 'intradayreferencesnapshot', 'marketsource', 'observation', 'purchaseconstraintartifact', 'purchaseconstraintobservation', 'purchaseconstraintvalidationclosure', 'purchaseconstraintvalidationwindow', 'rawbody', 'rawmarketevidence', 'retentionpolicy', 'sourceadmission', 'sourcevalidationrecord', 'yieldbenchmarksnapshot']
_PUBLIC_FACTS.extend(table.removeprefix('market_') for table in market.PORTFOLIO_TABLES)
MARKET_TABLES = {table: market.TABLES[table] for table in (f'market_{name}' for name in _PUBLIC_FACTS)}


@dataclass(frozen=True)
class SharedBackup:
    path: Path
    ciphertext_sha256: str


def _control_payload(cutoff):
    account = apps.get_model('managed_accounts', 'ManagedAccount')
    event = apps.get_model('managed_accounts', 'ManagedAccountEvent')
    accounts = []
    for user_id, username, role, state, created, activated in account.objects.order_by('user_id').values_list(
            'user_id', 'user__username', 'role', 'state', 'created_at', 'activated_at')[:contract.MAX_TABLE_ROWS + 1]:
        accounts.append({'user_id': user_id, 'username': username, 'role': role, 'state': state,
                         'created_at': created.isoformat(), 'activated_at': activated.isoformat() if activated else None})
    events = list(event.objects.order_by('pk').values_list('id', 'account_id', 'actor_id', 'action', 'created_at')
                  [:contract.MAX_TABLE_ROWS + 1])
    if max(len(accounts), len(events)) > contract.MAX_TABLE_ROWS:
        raise BackupInvalid('Managed account-control archive row bound exceeded.')
    audit = [{'id': key, 'user_id': user_id, 'actor_id': actor_id, 'action': action, 'created_at': at.isoformat()}
             for key, user_id, actor_id, action, at in events]
    return {'format': MANAGED_IDENTITY, 'snapshot_at': cutoff.isoformat(), 'accounts': accounts, 'events': audit}


def create_identity_backup(package_root, recipient, *, age_executable='age'):
    require_managed_backup_source()
    root = _safe_root(package_root)
    with postgresql_snapshot(connection, scoped_reader=True) as (_, cutoff):
        payload = contract.canonical(_control_payload(cutoff))
    if len(payload) > contract.MAX_POSTGRESQL_PERSONAL_BYTES:
        raise BackupInvalid('Managed account-control archive byte bound exceeded.')
    return SharedBackup(*write_managed_ciphertext(root, recipient, age_executable, lambda pipe: pipe.write(payload)))


def _tar_bytes(archive, name, data):
    item = tarfile.TarInfo(name)
    item.size = len(data)
    item.mode = 0o600
    archive.addfile(item, io.BytesIO(data))


def _write_market_tar(pipe, data, bodies, store):
    with tarfile.open(fileobj=pipe, mode='w|') as archive:
        _tar_bytes(archive, 'market.json', data)
        for identity, size in bodies:
            body = store.read(identity)
            if len(body) != size:
                raise BackupInvalid('Shared market archive body differs from its snapshot.')
            _tar_bytes(archive, f'bodies/{identity[:2]}/{identity}', body)


def create_shared_market_backup(store, package_root, recipient, *, age_executable='age'):
    require_managed_backup_source()
    root = _safe_root(package_root)
    if not isinstance(store, BodyStore):
        raise BackupInvalid('A private shared-market body store is required.')
    body_root = _safe_root(store.root)
    if os.name == 'posix':
        store.require_private_root()
    if root.is_relative_to(body_root) or body_root.is_relative_to(root):
        raise BackupInvalid('Shared market backup must be separate from its source body store.')
    with storage_lock():
        with postgresql_snapshot(connection, scoped_reader=True) as (snapshot, cutoff):
            from . import fund_portfolios
            tables = market.read_tables(snapshot, MARKET_TABLES)
            present = tables.keys() & fund_portfolios.TABLES.keys()
            if present and present != fund_portfolios.TABLES.keys():
                raise BackupInvalid('Incomplete fund portfolio tables')
            market_base.validate_tables(tables, MARKET_TABLES if present else
                                        {t: v for t, v in MARKET_TABLES.items() if t not in fund_portfolios.TABLES})
            if present:
                subset = present | {'market_rawbody', 'market_marketsource', 'market_rawmarketevidence'}
                objects = market._objects(tables, subset=subset)
                fund_portfolios.validate_objects(objects, cutoff)
                fund_portfolios.validate_originals(objects, store.read)
            raw = contract.canonical({'format': SHARED_MARKET, 'snapshot_at': cutoff.isoformat(), 'tables': tables})
            bodies = [(row['content_hash'], row['size']) for row in market_base.records(tables, 'market_rawbody')
                      if row['availability'] == 'PRESENT']
            if (len(raw) > market.MAX_MARKET_BYTES or sum(size for _, size in bodies) > market.MAX_BODIES_BYTES
                    or any(not contract.SHA256.fullmatch(identity) or not 0 <= size <= market.MAX_BODY_BYTES
                           for identity, size in bodies)):
                raise BackupInvalid('Shared market archive byte or body bound exceeded.')
        return SharedBackup(*write_managed_ciphertext(root, recipient, age_executable,
            lambda pipe: _write_market_tar(pipe, raw, bodies, store)))
