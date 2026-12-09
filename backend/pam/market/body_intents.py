"""WU012 prewrite identity, explicit recovery and shared retention coordination."""
from contextlib import contextmanager
from functools import wraps
import errno
import hashlib
import os
import re
import stat
import time
from uuid import UUID, uuid4

from django.db import connection
from pam.core.transactions import run_short_write
from .guards import _permit
from .models import (RawBodyWriteIntent, MarketSource, RawBody, RawMarketEvidence,
                     ProtectionOwner, RetentionPin, PinRelease)
from .registry import source05_raw_evidence_spec
from .retention import _pin_body

OWNER = 'SOURCE05_SOURCE_VALIDATION'
NONTERMINAL = ('PREPARED','BLOCKED_INTEGRITY')
# Path resolution/identity failures require a durable hold. Ordinary write or
# fsync errors (e.g. ENOSPC/EIO) retain PREPARED for explicit reconciliation.
IDENTITY_ERRNOS = frozenset((errno.ENOENT,errno.ENOTDIR,errno.ELOOP,errno.ESTALE,errno.EACCES,errno.EPERM))


def _durable_write(callback, *, _commit=None):
    """Qualify this connection before the existing outermost DB-only boundary.

    DELETE journal requires EXTRA to sync the journal directory after unlink.
    Reapply on every entry because reconnecting resets connection-local PRAGMAs.
    """
    if connection.in_atomic_block:
        raise ValueError('DURABLE_BODY_DB_UNPROVEN')
    if connection.vendor == 'postgresql':
        from .postgresql import validate_durable_connection
        validate_durable_connection(connection)
    else:
        name = str(connection.settings_dict['NAME'])
        if connection.vendor != 'sqlite' or name == ':memory:' or 'mode=memory' in name:
            raise ValueError('DURABLE_BODY_DB_UNPROVEN')
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA synchronous=EXTRA')
            cursor.execute('PRAGMA synchronous')
            sync = cursor.fetchone()[0]
            cursor.execute('PRAGMA journal_mode')
            journal = cursor.fetchone()[0]
            cursor.execute('PRAGMA foreign_keys')
            foreign_keys = cursor.fetchone()[0]
        if sync != 3 or journal.lower() != 'delete' or foreign_keys != 1:
            raise ValueError('DURABLE_BODY_DB_UNPROVEN')
    @wraps(callback)
    def checked():
        if not connection.in_atomic_block:
            raise ValueError('Durable publication requires the publishing transaction.')
        return callback()
    return _commit(checked) if _commit is not None else run_short_write(checked)


@contextmanager
def storage_lock():
    """No lock files/PID/TTL. Process death releases flock; durable state fences retries.

    All V19 storage and existing physical pruning share the configured SQLite
    file identity. SQLite transactions remain short and contain no filesystem writes.
    Windows development uses one durable sidecar byte lock for the same
    configured database. All callers of this primitive share the boundary.
    """
    if connection.vendor == 'postgresql':
        from .postgresql import lock_body_storage
        with lock_body_storage(connection):
            yield
        return
    name = str(connection.settings_dict['NAME'])
    if connection.in_atomic_block or name == ':memory:' or 'mode=memory' in name:
        raise ValueError('Body coordination requires configured disk SQLite outside a transaction.')
    if os.name == 'nt':
        import msvcrt
        from pathlib import Path
        database = Path(name).resolve(strict=True)
        lock_path = database.with_name(database.name + '.body.lock')
        if lock_path.is_symlink():
            raise ValueError('Body coordination lock path is unsafe.')
        descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_BINARY, 0o600)
        try:
            if os.fstat(descriptor).st_nlink != 1:
                raise ValueError('Body coordination lock identity is unsafe.')
            if os.fstat(descriptor).st_size == 0:
                os.write(descriptor, b'\0')
            deadline = time.monotonic() + 5
            while True:
                try:
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise ValueError('BODY_COORDINATION_BUSY') from None
                    time.sleep(.01)
            try:
                yield
            finally:
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(descriptor)
        return
    import fcntl
    descriptor = os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('Configured storage database identity is unsafe.')
        deadline = time.monotonic()+5
        while True:
            try:
                fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:raise ValueError('BODY_COORDINATION_BUSY')
                time.sleep(.01)
        current = os.stat(name,follow_symlinks=False)
        if (current.st_dev,current.st_ino) != (info.st_dev,info.st_ino):
            raise ValueError('Configured storage database identity changed.')
        yield
    finally:
        os.close(descriptor)


def _matches_preparation(intent,values):
    return all(getattr(intent,key) == value for key,value in values.items())


def _prepare_verified(values, *, intent_id=None):
    """Private DB-only endpoint; the source facade has already validated exact bytes."""
    identity = UUID(str(intent_id)) if intent_id is not None else uuid4()
    expected = dict(values)
    spec = (source05_raw_evidence_spec() if expected['profile_id'] == 'CHINABOND_ABC_0002'
            else source05_raw_evidence_spec(profile_id=expected['profile_id']))
    def _save_prepared():
        source = MarketSource.objects.filter(identifier=spec['identifier'],version=spec['version']).first()
        if source is None:
            source = MarketSource.objects.create(identifier=spec['identifier'],version=spec['version'],spec=spec)
        source.clean()
        if source.spec != spec or source.validation_status != 'NOT_VALIDATED':
            raise ValueError('Existing source provenance cannot be reinterpreted.')
        expected['source_id'] = source.pk
        old = RawBodyWriteIntent.objects.filter(pk=identity).first()
        if old:
            if not _matches_preparation(old,expected) or old.state not in ('PREPARED','PUBLISHED'):
                raise ValueError('Write-intent identity/provenance conflict.')
            old.clean()
            return old
        if RawBody.objects.filter(pk=values['response_sha256'],availability='PRUNING').exists():
            raise ValueError('Concurrent pruning blocks preparation.')
        with _permit(('write_intent',identity.hex)):
            return RawBodyWriteIntent.objects.create(id=identity,**expected)
    with storage_lock():
        try:
            return _durable_write(_save_prepared)
        except Exception:
            # A lost acknowledgement must be resolved from a fresh connection.
            # No filesystem authority is returned without matching durable reality.
            connection.close()
            old = RawBodyWriteIntent.objects.filter(pk=identity).first()
            if old is None or 'source_id' not in expected or not _matches_preparation(old,expected):
                raise
            old.clean()
            if old.state not in ('PREPARED','PUBLISHED'):raise
            return old


def _transition(intent,state,reason):
    def save():
        with _permit(('write_intent',intent.pk.hex)),connection.cursor() as cursor:
            identity = intent.pk if connection.vendor == 'postgresql' else intent.pk.hex
            cursor.execute('UPDATE market_rawbodywriteintent SET state=%s,reconciliation_reason=%s '
                           'WHERE id=%s AND state=%s',[state,reason,identity,'PREPARED'])
            if cursor.rowcount != 1:raise ValueError('Write-intent transition conflict.')
    _durable_write(save)
    intent.refresh_from_db()
    return intent


def _scope(intent,evidence):
    return dict(source='SOURCE05',profile=intent.profile_id,profile_version=intent.profile_version,
                validator=intent.validator_binding,intent=str(intent.pk),evidence=str(evidence.pk))


def _published(intent,store):
    evidence = intent.published_evidence
    if (evidence is None or evidence.source_id != intent.source_id or evidence.body_id != intent.response_sha256
            or evidence.size != intent.expected_size or evidence.fetched_at != intent.captured_at
            or evidence.mime_type != intent.mime_type or evidence.parser_version != intent.validator_binding
            or evidence.request_path != intent.path or evidence.as_of_date is not None):
        raise ValueError('Published evidence linkage integrity failure.')
    evidence.clean()
    pins = list(RetentionPin.objects.filter(group=intent.pk))
    if len(pins) != 1 or (pins[0].owner_id,pins[0].pin_class,pins[0].target_kind,pins[0].target_identity,
            pins[0].durable,pins[0].expires_at,pins[0].scope) != (
            OWNER,'SOURCE_VALIDATION','body',intent.response_sha256,True,None,_scope(intent,evidence)):
        raise ValueError('Published validation protection integrity failure.')
    released = PinRelease.objects.filter(pk=intent.pk,owner_id=OWNER).exclude(reason='').exists()
    if evidence.body.availability == 'PRESENT':
        if store.inspect(intent.response_sha256,expected_size=intent.expected_size) is None:
            raise ValueError('PRESENT body is unexpectedly missing.')
    elif not released:
        raise ValueError('Required published body is unavailable.')
    return evidence


def _mark_published(intent,evidence,reason):
    with _permit(('write_intent',intent.pk.hex)),connection.cursor() as cursor:
        # Linkage and state are a single SQL statement, with no crash gap between.
        identities = (evidence.pk, intent.pk) if connection.vendor == 'postgresql' else (evidence.pk.hex, intent.pk.hex)
        cursor.execute('UPDATE market_rawbodywriteintent SET published_evidence_id=%s,state=%s,reconciliation_reason=%s '
                       'WHERE id=%s AND state=%s',[identities[0],'PUBLISHED',reason,identities[1],'PREPARED'])
        if cursor.rowcount != 1:raise ValueError('Write-intent publication conflict.')


def _finalize_locked(intent,store,reason='ACCEPTED_EXACT_BYTES'):
    report = _audit_locked(store)
    # A global audit permits PREPARED intents with no file. Publication cannot:
    # recheck this required target after the audit, outside the DB transaction.
    # This gate is shared by normal publication and valid-file reconciliation.
    try:
        store.require_private_root()
        if store.inspect(intent.response_sha256,expected_size=intent.expected_size,durable=True) is None:
            raise ValueError('Required publication target is missing.')
    except (ValueError,OSError) as exc:
        if isinstance(exc,OSError) and exc.errno not in IDENTITY_ERRNOS:raise
        _transition(intent,'BLOCKED_INTEGRITY','PUBLICATION_TARGET_INTEGRITY_UNKNOWN')
        raise
    if not report['ok']:
        raise ValueError('BODY_ROOT_INTEGRITY_STOP')
    def _save_publication():
        fresh = RawBodyWriteIntent.objects.get(pk=intent.pk)
        if fresh.state != 'PREPARED':raise ValueError('Write authority is no longer PREPARED.')
        fresh.clean()
        body = RawBody.objects.filter(pk=fresh.response_sha256).first()
        if body and (body.size != fresh.expected_size or body.availability == 'PRUNING'):
            raise ValueError('Shared body metadata/availability conflict.')
        if body is None:
            body = RawBody.objects.create(content_hash=fresh.response_sha256,size=fresh.expected_size)
        elif body.availability == 'PRUNED':
            with _permit(('body',body.pk)):
                RawBody.objects.filter(pk=body.pk).update(availability='PRESENT',prune_intent=None,
                    intent_policy=None,intent_data_generation=None,intent_protection_generation=None,
                    intent_core_generation=None,intent_started_at=None)
        evidence = RawMarketEvidence.objects.create(source=fresh.source,body_id=fresh.response_sha256,
            content_hash=fresh.response_sha256,size=fresh.expected_size,fetched_at=fresh.captured_at,
            mime_type=fresh.mime_type,request_path=fresh.path,parser_version=fresh.validator_binding,as_of_date=None)
        if not ProtectionOwner.objects.filter(pk=OWNER).exists():
            ProtectionOwner.objects.create(name=OWNER,version='owner-protocol-v1')
        reference = ':'.join(('SOURCE05',fresh.profile_id,fresh.profile_version,fresh.validator_binding,fresh.pk.hex,evidence.pk.hex))
        _pin_body(OWNER,reference,fresh.response_sha256,pin_class='SOURCE_VALIDATION',
            reason='Explicit source validation evidence',durable=True,group=fresh.pk,scope=_scope(fresh,evidence))
        _mark_published(fresh,evidence,reason)
        return evidence
    return _durable_write(_save_publication)


def publish_intent(intent_id,store,body):
    if os.name != 'posix':raise ValueError('V19 physical storage qualification requires Linux.')
    with storage_lock():
        intent = RawBodyWriteIntent.objects.get(pk=intent_id)
        intent.clean()
        if type(body) is not bytes or len(body) != intent.expected_size or hashlib.sha256(body).hexdigest() != intent.response_sha256:
            raise ValueError('Exact prepared bytes are required.')
        if intent.state == 'PUBLISHED':return _published(intent,store)
        if intent.state != 'PREPARED':raise ValueError('Write authority is not PREPARED.')
        current = RawBody.objects.filter(pk=intent.response_sha256).first()
        if current and current.availability == 'PRUNING':raise ValueError('Pruning blocks publication.')
        try:
            store.require_private_root()
            existing = store.inspect(intent.response_sha256,expected_size=intent.expected_size)
            if current and (current.size != intent.expected_size or (current.availability == 'PRESENT' and existing is None)):
                raise ValueError('Shared body integrity conflict.')
            store.write(body)
            if store.inspect(intent.response_sha256,expected_size=intent.expected_size,durable=True) != body:
                raise ValueError('Exact durable readback failed.')
        except (ValueError,OSError) as exc:
            if isinstance(exc,OSError) and exc.errno not in IDENTITY_ERRNOS:raise
            _transition(intent,'BLOCKED_INTEGRITY','BODY_INTEGRITY_UNKNOWN')
            raise
        return _finalize_locked(intent,store)


def reconcile_intent(intent_id,store):
    if os.name != 'posix':raise ValueError('V19 storage reconciliation requires Linux.')
    with storage_lock():
        intent = RawBodyWriteIntent.objects.get(pk=intent_id)
        intent.clean()
        if intent.state == 'PUBLISHED':
            _published(intent,store)
            return intent
        if intent.state == 'BLOCKED_INTEGRITY':return intent
        if intent.state == 'CLOSED_NO_BODY':
            if store.inspect(intent.response_sha256) is not None:raise ValueError('Closed intent has an unexpected body.')
            return intent
        try:
            store.require_private_root()
            body = store.inspect(intent.response_sha256,expected_size=intent.expected_size,durable=True)
            current = RawBody.objects.filter(pk=intent.response_sha256).first()
            if current and (current.size != intent.expected_size or current.availability == 'PRUNING'
                            or (body is None and current.availability == 'PRESENT')):
                raise ValueError('Shared metadata/filesystem contradiction.')
            if body is None and (current or RawMarketEvidence.objects.filter(body_id=intent.response_sha256).exists()):
                raise ValueError('Missing body with a database identity.')
        except (ValueError,OSError) as exc:
            if isinstance(exc,OSError) and exc.errno not in IDENTITY_ERRNOS:raise
            return _transition(intent,'BLOCKED_INTEGRITY','BODY_INTEGRITY_UNKNOWN')
        if body is None:
            report = _audit_locked(store)
            if any(issue['code'] != 'TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION' for issue in report['issues']):
                raise ValueError('BODY_ROOT_INTEGRITY_STOP')
            return _transition(intent,'CLOSED_NO_BODY','COORDINATED_NO_BODY_NO_PUBLICATION')
        _finalize_locked(intent,store,'RECOVERED_EXACT_BYTES')
        intent.refresh_from_db()
        return intent


def _audit_locked(store):
    """Enumerate without following links, mutating files or importing unknown bytes."""
    issues = []
    def issue(code,identity=None):issues.append(dict(code=code,identity=identity))
    try:
        store.require_private_root()
        with store._root_descriptor() as root:
            for shard in os.listdir(root):
                info = os.stat(shard,dir_fd=root,follow_symlinks=False)
                if re.fullmatch('[0-9a-f]{2}',shard) is None or not stat.S_ISDIR(info.st_mode):
                    issue('UNEXPECTED_BODY_PATH');continue
                directory = os.open(shard,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=root)
                try:
                    store._directory_identity(root,directory,shard)
                    for name in os.listdir(directory):
                        if re.fullmatch('[0-9a-f]{64}\\.[0-9a-f]{32}\\.tmp',name):
                            issue('TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION',name[:64]);continue
                        if re.fullmatch('[0-9a-f]{64}',name) is None or name[:2] != shard:
                            issue('UNEXPECTED_BODY_PATH');continue
                        try:
                            body = store.inspect(name)
                            if body is None:raise ValueError('Body disappeared during audit.')
                            tracked = RawBody.objects.filter(pk=name,availability='PRESENT',size=len(body)).exists()
                            pending = RawBodyWriteIntent.objects.filter(response_sha256=name,state__in=NONTERMINAL,
                                                                       expected_size=len(body)).exists()
                            if not tracked and not pending:issue('UNTRACKED_BODY_INTEGRITY_FAILURE',name)
                        except (ValueError,OSError):issue('BODY_PATH_HASH_INTEGRITY_FAILURE',name)
                    store._directory_identity(root,directory,shard)
                finally:os.close(directory)
        for body in RawBody.objects.filter(availability='PRESENT'):
            if store.inspect(body.pk,expected_size=body.size) is None:issue('PRESENT_BODY_MISSING',body.pk)
    except (ValueError,OSError):issue('BODY_ROOT_INTEGRITY_UNKNOWN')
    return dict(ok=not issues,issues=issues)


def audit_store(store):
    with storage_lock():return _audit_locked(store)


def register_source05_validation_owner(owners):
    def resolve(reference):
        # Existing retention asks this before resolving individual references.
        # Known protocol coverage grants neither retirement nor pin release.
        if reference == '__protection_scope__':return True
        pin = RetentionPin.objects.filter(owner_id=OWNER,reference=reference).first()
        if pin is None:return None
        intent = RawBodyWriteIntent.objects.filter(pk=pin.group,state='PUBLISHED').first()
        return True if intent and pin.scope == _scope(intent,intent.published_evidence) else None
    owners.register(OWNER,resolve)
