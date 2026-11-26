"""Transfer immutable public calendar history between independent runtimes."""

from base64 import b64decode, b64encode
from datetime import date, datetime, timezone
from hashlib import sha256
import os
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, models

from pam.backup import calendar_data, split_market_contract
from pam.backup.postgresql_split import sqlite_scalar
from pam.backup.restore import RestoreInvalid
from pam.backup.split_contract import SHA256, canonical
from pam.config.trial_profile import strict_json
from pam.core.transactions import read_transaction
from pam.core.values import require_utc

from .body_intents import _durable_write, storage_lock
from .calendar_collection import ARCHIVED_NOTICE_REVIEW
from .calendar_contracts import MAX_DOCUMENT_BYTES
from .calendar_models import CalendarCheck, CalendarDocument, CalendarRevision
from .calendar_runtime import invalidate
from .calendar_store import OWNER
from .evidence import BodyStore
from .models import MarketState, PinRelease, ProtectionOwner, RawBody, RetentionPin, RetentionPolicy


FORMAT = 'pam-formal-calendar-seed-v1'
MAX_BUNDLE_BYTES = 16 * 1024 * 1024
MAX_ROWS_PER_TABLE = 4096
_MODELS = (RetentionPolicy, ProtectionOwner, RawBody, CalendarDocument, CalendarRevision, CalendarCheck, RetentionPin)
_TABLES = {model._meta.db_table: (calendar_data.TABLES.get(model._meta.db_table)
           or split_market_contract.TABLES[model._meta.db_table]) for model in _MODELS}


def _fields(model):
    return {field.column: field for field in model._meta.local_concrete_fields}


def _values(instance):
    return {field.attname: getattr(instance, field.attname) for field in instance._meta.local_concrete_fields}


def _rows(query):
    columns = _TABLES[query.model._meta.db_table]
    fields = _fields(query.model)
    rows = []
    size = 0
    for instance in query.order_by('pk')[:MAX_ROWS_PER_TABLE + 1].iterator(chunk_size=128):
        row = []
        for column in columns:
            field = fields[column]
            value = getattr(instance, field.attname)
            row.append(canonical(value).decode() if isinstance(field, models.JSONField) else sqlite_scalar(value))
        size += len(canonical(row))
        if len(rows) >= MAX_ROWS_PER_TABLE or size > MAX_BUNDLE_BYTES:
            raise RestoreInvalid('Calendar seed row or byte bound exceeded.')
        rows.append(row)
    return {'columns': list(columns), 'rows': sorted(rows, key=canonical)}


def _decode(field, value):
    if value is None:
        return None
    field = field.target_field if field.is_relation else field
    if isinstance(field, models.JSONField):
        result = strict_json(value.encode())
        if canonical(result).decode() != value:
            raise ValueError('Calendar seed JSON scalar differs.')
        return result
    if isinstance(field, models.DateTimeField):
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None or str(parsed) != value:
            raise ValueError('Calendar seed timestamp scalar differs.')
        return parsed.replace(tzinfo=timezone.utc)
    if isinstance(field, models.DateField):
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError('Calendar seed date scalar differs.')
        return parsed
    return field.to_python(value)


def _objects(tables):
    result = {model._meta.db_table: {} for model in _MODELS}
    for model in _MODELS:
        table = model._meta.db_table
        entry = tables[table]
        fields = _fields(model)
        for row in entry['rows']:
            values = {}
            for column, cell in zip(entry['columns'], row, strict=True):
                field = fields[column]
                value = _decode(field, cell)
                values[field.attname] = value
                if value is not None and field.is_relation:
                    parent = result[field.related_model._meta.db_table]
                    values[field.name] = parent[cell]
            result[table][row[0]] = model(**values)
    result['market_pinrelease'] = {}
    return result


def _validate_closed_rows(objects, policy_version, cutoff):
    documents = objects[CalendarDocument._meta.db_table]
    revisions = objects[CalendarRevision._meta.db_table].values()
    checks = objects[CalendarCheck._meta.db_table].values()
    expected = {'CALENDAR_DOCUMENT:' + str(row.pk): row.body_id for row in documents.values()}
    pins = list(objects[RetentionPin._meta.db_table].values())
    policies = list(objects[RetentionPolicy._meta.db_table].values())
    owners = objects[ProtectionOwner._meta.db_table]
    body_ids = set(objects[RawBody._meta.db_table])
    if (not documents or not revisions
            or body_ids != set(expected.values()) or set(owners) != {OWNER}
            or owners[OWNER].version != 'owner-protocol-v1'
            or len(pins) != len(expected) or len({pin.group for pin in pins}) != len(pins)
            or {pin.reference: pin.target_identity for pin in pins} != expected
            or {policy.version for policy in policies} != {policy_version, *(pin.policy_version for pin in pins)}
            or len({policy.version for policy in policies}) != len(policies)):
        raise ValueError('Calendar seed protection closure differs.')
    for policy in policies:
        policy.clean()
        if policy.created_at > cutoff:
            raise ValueError('Calendar seed retention policy is newer than its cutoff.')
    if any(pin.owner_id != OWNER or pin.scope != {} or not pin.reason or pin.protection_version < 0
           for pin in pins):
        raise ValueError('Calendar seed protection differs.')
    for body in objects[RawBody._meta.db_table].values():
        if (not SHA256.fullmatch(body.pk) or body.availability != 'PRESENT' or not 0 < body.size <= MAX_DOCUMENT_BYTES
                or any(value is not None for key, value in _values(body).items() if key.startswith('intent_')
                       or key == 'prune_intent')):
            raise ValueError('Calendar seed body state differs.')
    check_keys = [(row.slot_at, row.source_key, row.request_url, row.request_key) for row in checks]
    identities = (
        [(row.source_key, row.request_url, row.body_id, row.metadata_hash) for row in documents.values()],
        [(row.calendar_id, row.year, row.observed_at) for row in revisions],
        [(*key, row.status) for key, row in zip(check_keys, checks, strict=True)],
        [key for key, row in zip(check_keys, checks, strict=True) if row.status != 'ATTEMPT'],
    )
    if any(len(keys) != len(set(keys)) for keys in identities):
        raise ValueError('Calendar seed immutable identities differ.')


def _load(bundle, verified_sha256, observed_at):
    if (type(bundle) is not bytes or not 0 < len(bundle) <= MAX_BUNDLE_BYTES
            or type(verified_sha256) is not str or not SHA256.fullmatch(verified_sha256)
            or sha256(bundle).hexdigest() != verified_sha256):
        raise RestoreInvalid('Calendar seed size or SHA-256 differs.')
    try:
        payload = strict_json(bundle)
        if (type(payload) is not dict or set(payload) != {'format', 'snapshot_at', 'policy_version', 'tables', 'bodies'}
                or payload['format'] != FORMAT or canonical(payload) != bundle):
            raise ValueError('Calendar seed manifest differs.')
        cutoff = require_utc(datetime.fromisoformat(payload['snapshot_at']))
        if cutoff > observed_at or cutoff.isoformat() != payload['snapshot_at']:
            raise ValueError('Calendar seed cutoff differs.')
        tables = payload['tables']
        split_market_contract.validate_tables(tables, _TABLES)
        if any(len(entry['rows']) > MAX_ROWS_PER_TABLE for entry in tables.values()):
            raise ValueError('Calendar seed row bound exceeded.')
        objects = _objects(tables)
        _validate_closed_rows(objects, payload['policy_version'], cutoff)
        bodies = payload['bodies']
        if type(bodies) is not dict or bodies.keys() != objects[RawBody._meta.db_table].keys():
            raise ValueError('Calendar seed body inventory differs.')
        body_bytes = {}
        for identity, encoded in bodies.items():
            body = b64decode(encoded, validate=True)
            if b64encode(body).decode('ascii') != encoded:
                raise ValueError('Calendar seed body encoding differs.')
            body_bytes[identity] = body
        calendar_data.validate_objects(objects, cutoff)
        calendar_data.validate_originals(objects, body_bytes.__getitem__)
    except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError, ValidationError) as exc:
        raise RestoreInvalid('Calendar seed manifest or archived evidence is invalid.') from exc
    return objects, body_bytes, payload['policy_version'], cutoff


def _store_boundary(store):
    if type(store) is not BodyStore or connection.vendor not in {'postgresql', 'sqlite'}:
        raise ValueError('A configured calendar body store and database are required.')
    if os.name == 'posix':
        store.require_private_root()


def _heads(query, partition, ordering, columns):
    ranked = query.annotate(seed_rank=models.Window(models.functions.RowNumber(), partition_by=partition,
        order_by=[models.F(field).desc() for field in ordering])).filter(seed_rank=1)
    rows = list(ranked.values_list(*columns)[:MAX_ROWS_PER_TABLE + 1])
    if len(rows) > MAX_ROWS_PER_TABLE:
        raise RestoreInvalid('Calendar seed baseline row bound exceeded.')
    return rows


def _baseline(cutoff):
    visible_checks = CalendarCheck.objects.filter(checked_at__lte=cutoff)
    terminal = visible_checks.exclude(status='ATTEMPT')
    request = ('source_key', 'request_url', 'request_key')
    check_columns = ('pk', 'document_id', 'revision_id')
    latest_checks = set(_heads(terminal, request, ('checked_at', 'pk'), check_columns))
    # An archive review can resolve uncertainty without being a wire check.
    latest_checks.update(_heads(terminal.exclude(reason=ARCHIVED_NOTICE_REVIEW), request,
                                ('slot_at', 'checked_at', 'pk'), check_columns))
    terminal_ids = {pk for pk, _, _ in latest_checks}
    same_slot = terminal.filter(pk__in=terminal_ids, **{field: models.OuterRef(field)
        for field in ('slot_at', *request)})
    checks = visible_checks.filter(models.Q(pk__in=terminal_ids) |
        models.Q(status='ATTEMPT') & models.Exists(same_slot))

    visible_revisions = CalendarRevision.objects.filter(observed_at__lte=cutoff)
    revision_ids = {pk for (pk,) in _heads(visible_revisions, ('calendar_id', 'year'), ('observed_at', 'pk'), ('pk',))}
    revision_ids.update(revision_id for _, _, revision_id in latest_checks if revision_id is not None)
    revisions = visible_revisions.filter(pk__in=revision_ids)
    document_ids = {document_id for _, document_id, _ in latest_checks if document_id is not None}
    for payload in revisions.values_list('payload', flat=True).iterator(chunk_size=128):
        document_ids.update(UUID(identity) for identity in payload['document_ids'])
        if len(document_ids) > MAX_ROWS_PER_TABLE:
            raise RestoreInvalid('Calendar seed original closure exceeds its row bound.')
    docs = CalendarDocument.objects.filter(captured_at__lte=cutoff, pk__in=document_ids)
    return docs, revisions, checks, document_ids


def export_calendar_seed(store, *, observed_at):
    """Export a bounded forward calendar baseline and its exact protected originals."""
    cutoff = require_utc(observed_at)
    _store_boundary(store)
    with storage_lock():
        with read_transaction():
            state = MarketState.objects.select_related('policy').get(pk=1)
            if not state.integrity_ok or not state.migration_complete or state.policy is None:
                raise RestoreInvalid('Calendar seed source state is unavailable.')
            docs, revisions, checks, document_ids = _baseline(cutoff)
            released = PinRelease.objects.filter(owner_id=OWNER, released_at__lte=cutoff).values('group')
            pins = RetentionPin.objects.filter(owner_id=OWNER, created_at__lte=cutoff,
                reference__in=['CALENDAR_DOCUMENT:' + str(pk) for pk in document_ids]).exclude(group__in=released)
            policies = RetentionPolicy.objects.filter(models.Q(pk=state.policy_id) |
                models.Q(version__in=pins.values('policy_version')))
            bodies = RawBody.objects.filter(pk__in=docs.values('body_id'))
            owner = ProtectionOwner.objects.filter(pk=OWNER)
            tables = {query.model._meta.db_table: _rows(query)
                      for query in (policies, owner, bodies, docs, revisions, checks, pins)}
            raw_body_rows = tables[RawBody._meta.db_table]['rows']
        if sum(row[1] for row in raw_body_rows) > MAX_BUNDLE_BYTES * 3 // 4:
            raise RestoreInvalid('Calendar seed body byte bound exceeded.')
        originals = {row[0]: b64encode(store._read_bytes(row[0])).decode('ascii') for row in raw_body_rows}
        raw = canonical(dict(format=FORMAT, snapshot_at=cutoff.isoformat(), policy_version=state.policy.version,
                             tables=tables, bodies=originals))
        _load(raw, sha256(raw).hexdigest(), cutoff)
        return raw


def _append(objects, policy_version, *, insert):
    state = MarketState.objects.select_related('policy').get(pk=1)
    if not state.integrity_ok or not state.migration_complete:
        raise RestoreInvalid('Calendar seed target state is unavailable.')
    policies = {}
    inserted = 0
    pin_groups = [item.group for item in objects[RetentionPin._meta.db_table].values()]
    if PinRelease.objects.filter(group__in=pin_groups).exists():
        raise RestoreInvalid('Calendar seed target already released protection.')
    for model in _MODELS:
        rows = objects[model._meta.db_table].values()
        existing = model.objects.in_bulk([row.pk for row in rows])
        for row in rows:
            previous = existing.get(row.pk)
            if model is RetentionPolicy:
                policy = previous or RetentionPolicy.objects.filter(version=row.version).first()
                if policy is not None and (policy.version, policy.payload) != (row.version, row.payload):
                    raise RestoreInvalid('Calendar seed target retention policy differs.')
                policies[row.version] = policy or row
                previous = policy
            elif previous is not None and _values(previous) != _values(row):
                raise RestoreInvalid('Calendar seed target immutable row differs.')
            if previous is not None:
                continue
            if insert:
                row.save(force_insert=True)
                inserted += 1
            else:
                try:
                    row.validate_constraints()
                except ValidationError as exc:
                    raise RestoreInvalid('Calendar seed target immutable identity conflicts.') from exc
    if insert:
        # Imported pins retain their original versions. Keep the formal counter
        # above those versions without copying any source runtime state.
        floor = max(item.protection_version for item in objects[RetentionPin._meta.db_table].values())
        changes = {}
        if state.policy_id is None:
            changes['policy'] = policies[policy_version]
        if state.protection_generation < floor:
            changes['protection_generation'] = models.functions.Greatest(models.F('protection_generation'), floor)
        if changes:
            MarketState.objects.filter(pk=1).update(**changes)
    return inserted


def import_calendar_seed(bundle, store, *, verified_sha256, write_guard, observed_at):
    """Verify, stage and append the public archive under the target database guard."""
    _store_boundary(store)
    if (not callable(write_guard) or connection.vendor == 'postgresql'
            and not getattr(settings, 'PAM_MANAGED_ACCOUNTS', False)):
        raise ValueError('Calendar seed publication requires a formal guard.')
    objects, bodies, policy, cutoff = _load(bundle, verified_sha256, require_utc(observed_at))

    def publish(*, insert):
        write_guard()
        return _append(objects, policy, insert=insert)

    with storage_lock():
        _durable_write(lambda: publish(insert=False))
        for identity, body in bodies.items():
            if store.write(body) != identity or store._read_bytes(identity) != body:
                raise RestoreInvalid('Calendar seed target body readback differs.')
        inserted = _durable_write(lambda: publish(insert=True))
    invalidate()
    return dict(snapshot_at=cutoff.isoformat(), sha256=verified_sha256, inserted=inserted,
                documents=len(objects[CalendarDocument._meta.db_table]),
                revisions=len(objects[CalendarRevision._meta.db_table]), bodies=len(bodies))
