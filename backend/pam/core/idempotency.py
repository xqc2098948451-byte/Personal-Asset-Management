"""Receipt-first DB-only mutation command. The callback never owns a transaction."""
from dataclasses import dataclass
from hashlib import sha256
import json
from uuid import UUID

from django.core.exceptions import PermissionDenied

from .models import API_IDEMPOTENCY_KEY, API_MUTATION_RESULT_KINDS, API_SHA256, ApiMutationReceipt
from .references import require_uuid
from .transactions import run_short_write

REQUEST_SCHEMA = 'api-mutation-request-v1'


class IdempotencyConflict(Exception):
    code = 'IDEMPOTENCY_CONFLICT'


class IntegrityFailure(Exception):
    code = 'INTEGRITY_FAILURE'


def validate_idempotency_key(value):
    if not isinstance(value, str) or not API_IDEMPOTENCY_KEY.fullmatch(value):
        raise ValueError('INVALID_IDEMPOTENCY_KEY')
    return value


def _reject_floating_point(value):
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, float):
            raise ValueError('Floating point semantic values are prohibited.')
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, (list, tuple)):
            pending.extend(item)


def canonical_request_hash(binding):
    """Callers supply the complete typed semantic envelope, including explicit nulls."""
    if (type(binding) is not dict or binding.get('schema') != REQUEST_SCHEMA or
            binding.get('mutation_kind') not in API_MUTATION_RESULT_KINDS or
            type(binding.get('owner_id')) is not int or binding['owner_id'] < 1):
        raise ValueError('INVALID_MUTATION_BINDING')
    encoded = json.dumps(binding, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)
    # Serialize first so unsupported/cyclic structures fail before traversal.
    _reject_floating_point(binding)
    return sha256(encoded.encode('ascii')).hexdigest()


@dataclass(frozen=True)
class MutationResult:
    result_kind: str
    result_id: UUID
    result_hash: str


def execute_idempotent_mutation(*, owner, mutation_kind, idempotency_key, request_hash,
        first_execution_callback, typed_result_resolver):
    validate_idempotency_key(idempotency_key)
    if (mutation_kind not in API_MUTATION_RESULT_KINDS or
            not isinstance(request_hash, str) or not API_SHA256.fullmatch(request_hash) or
            owner.pk is None):
        raise ValueError('INVALID_MUTATION_BINDING')
    expected_result_kind = API_MUTATION_RESULT_KINDS[mutation_kind]

    def resolve(binding):
        try:
            if binding.result_kind != expected_result_kind:
                raise ValueError('Invalid result kind.')
            require_uuid(binding.result_id)
            if not isinstance(binding.result_hash, str) or not API_SHA256.fullmatch(binding.result_hash):
                raise ValueError('Invalid result hash.')
            return typed_result_resolver(binding.result_kind, binding.result_id, binding.result_hash)
        except IntegrityFailure:
            raise
        except (ValueError, TypeError) as exc:
            raise IntegrityFailure() from exc

    def write():
        from pam.authentication import managed_accounts
        if managed_accounts.enabled() and not managed_accounts.active_investor(owner.pk):
            raise PermissionDenied()
        receipt = ApiMutationReceipt.objects.filter(owner_id=owner.pk, mutation_kind=mutation_kind,
            idempotency_key=idempotency_key).first()
        if receipt is not None:
            if receipt.request_hash != request_hash:
                raise IdempotencyConflict()
            return resolve(receipt), True
        binding = first_execution_callback()
        if type(binding) is not MutationResult:
            raise IntegrityFailure()
        result = resolve(binding)
        ApiMutationReceipt.objects.create(owner_id=owner.pk, mutation_kind=mutation_kind,
            idempotency_key=idempotency_key, request_hash=request_hash, result_kind=binding.result_kind,
            result_id=binding.result_id, result_hash=binding.result_hash)
        return result, False

    return run_short_write(write, idempotent=True, max_attempts=3)
