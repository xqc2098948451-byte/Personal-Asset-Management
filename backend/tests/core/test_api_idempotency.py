"""Durable successful receipt contract on isolated migrated disk SQLite."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.db.models.deletion import ProtectedError

from tests.history.helpers import env, market_template, history_env


def receipt_model():
    from pam.core import models
    assert hasattr(models, 'ApiMutationReceipt'), 'Shared durable receipt is not implemented'
    return models.ApiMutationReceipt


def values(e, **changes):
    return dict(owner=e['owner'], mutation_kind='HISTORY_SNAPSHOT_AMENDMENT', idempotency_key='Opaque:Key-1',
        request_hash='a'*64, result_kind='SNAPSHOT_AMENDMENT', result_id=uuid4(), result_hash='b'*64) | changes


def test_receipt_valid_insert_is_immutable_and_protects_owner(history_env):
    from pam.core.errors import ImmutableRecord
    model = receipt_model()
    row = model.objects.create(**values(history_env))
    row.refresh_from_db()
    assert row.created_at.utcoffset() == timedelta(0)
    with pytest.raises(ImmutableRecord):
        row.save()
    with pytest.raises(ImmutableRecord):
        row.delete()
    with pytest.raises(ProtectedError):
        history_env['owner'].delete()
    assert {f.name for f in model._meta.fields} == {'id', 'owner', 'mutation_kind', 'idempotency_key',
        'request_hash', 'result_kind', 'result_id', 'result_hash', 'created_at', 'schema_version'}


@pytest.mark.parametrize('changes', [dict(idempotency_key=''), dict(idempotency_key='x'*129),
    dict(idempotency_key='a b'), dict(idempotency_key='é'), dict(idempotency_key='a\n'),
    dict(request_hash='A'*64), dict(result_hash='a'*63), dict(mutation_kind='OTHER'),
    dict(result_kind='OTHER'), dict(result_kind='REPORT_AMENDMENT'), dict(schema_version=2),
    dict(result_id=UUID(int=0)), dict(created_at=datetime(2026, 10, 25)),
    dict(created_at=datetime(2026, 10, 25, tzinfo=timezone(timedelta(hours=8))))])
def test_receipt_orm_rejects_invalid_contract(history_env, changes):
    with pytest.raises((ValidationError, ValueError)):
        receipt_model().objects.create(**values(history_env, **changes))


def raw_values(e):
    return dict(id=uuid4().hex, owner_id=e['owner'].pk, mutation_kind='HISTORY_SNAPSHOT_AMENDMENT',
        idempotency_key='Key', request_hash='a'*64, result_kind='SNAPSHOT_AMENDMENT', result_id=uuid4().hex,
        result_hash='b'*64, created_at='2026-10-25 00:00:00.123456', schema_version=1)


def raw_insert(data, prefix='INSERT'):
    with connection.cursor() as cursor:
        cursor.execute(f"{prefix} INTO core_apimutationreceipt ({','.join(data)}) VALUES ({','.join(['%s']*len(data))})",
            list(data.values()))


@pytest.mark.parametrize('changes', [dict(idempotency_key=''), dict(idempotency_key='x'*129),
    dict(idempotency_key='é'), dict(idempotency_key='x y'), dict(idempotency_key='x\x00y'),
    dict(request_hash='A'*64), dict(request_hash='x'*64), dict(result_hash='a'*65),
    dict(result_hash='a'*63), dict(mutation_kind='UNKNOWN'), dict(result_kind='UNKNOWN'),
    dict(result_kind='REPORT_AMENDMENT'), dict(schema_version=2), dict(schema_version=1.5),
    dict(result_id='0'*32), dict(result_id='g'*32), dict(result_id='x'), dict(id='0'*32),
    dict(created_at='bad'), dict(created_at='2026-10-25 00:00:00+08:00'),
    dict(created_at='2026-02-30 00:00:00'), dict(created_at='2026-10-25 25:00:00')])
def test_raw_sql_guards_reject_invalid_insert(history_env, changes):
    receipt_model()
    with pytest.raises(IntegrityError):
        raw_insert(raw_values(history_env) | changes)


@pytest.mark.parametrize('key', ['a', 'x'*128, 'Aa._:-09'])
def test_exact_key_bounds_and_db_immutability(history_env, key):
    model = receipt_model()
    row = model.objects.create(**values(history_env, idempotency_key=key))
    for sql in ['UPDATE core_apimutationreceipt SET result_hash=%s WHERE id=%s',
                'DELETE FROM core_apimutationreceipt WHERE result_hash=%s AND id=%s']:
        with pytest.raises(IntegrityError), connection.cursor() as cursor:
            cursor.execute(sql, ['b'*64, row.pk.hex])
    existing = raw_values(history_env) | dict(id=row.pk.hex, idempotency_key=key)
    with pytest.raises(IntegrityError):
        raw_insert(existing, 'INSERT OR REPLACE')
    with pytest.raises(IntegrityError):
        raw_insert(existing | dict(id=uuid4().hex), 'INSERT OR REPLACE')
    with pytest.raises(IntegrityError):
        raw_insert(existing | dict(id=uuid4().hex))
    row.refresh_from_db()
    assert row.result_hash == 'b'*64


def test_canonical_request_hash_is_order_independent_ascii_and_explicit_null():
    from hashlib import sha256
    from pam.core.idempotency import canonical_request_hash
    expected = b'{"artifact_id":null,"mutation_kind":"HISTORY_REPORT_AMENDMENT","owner_id":1,"reason":"\\u4fee\\u6b63","schema":"api-mutation-request-v1"}'
    binding = dict(schema='api-mutation-request-v1', owner_id=1, mutation_kind='HISTORY_REPORT_AMENDMENT',
        reason='修正', artifact_id=None)
    assert canonical_request_hash(binding) == sha256(expected).hexdigest()
    assert canonical_request_hash(dict(reversed(list(binding.items())))) == sha256(expected).hexdigest()
    assert canonical_request_hash({k: v for k, v in binding.items() if k != 'artifact_id'}) != sha256(expected).hexdigest()
    for invalid in (float('nan'), float('inf')):
        with pytest.raises(ValueError):
            canonical_request_hash(binding | dict(reason=invalid))


@pytest.mark.parametrize('value', [1.5, -0.0, {'nested': [1.5]}, [1, {'value': 2.0}], {1.5: 'value'}],
    ids=['finite', 'negative-zero', 'nested-list', 'nested-dict', 'float-key'])
def test_canonical_request_rejects_all_floating_point_semantics(value):
    from pam.core.idempotency import canonical_request_hash
    binding = dict(schema='api-mutation-request-v1', owner_id=1, mutation_kind='HISTORY_REPORT_AMENDMENT',
        semantic=value)
    with pytest.raises(ValueError):
        canonical_request_hash(binding)
