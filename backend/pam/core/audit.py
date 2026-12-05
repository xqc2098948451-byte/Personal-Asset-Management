"""Fixed reference-only audit schema: no arbitrary payload, account values, or credentials."""

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from functools import partial

from .references import EntityRef, RevisionRef
from .values import require_utc, utc_text

MAX_AUDIT_BYTES = 4096
OPERATIONS = {"CREATE", "REVISE", "ARCHIVE", "AMEND"}


def unique_object(pairs, *, duplicate='Duplicate audit key.'):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(duplicate) if duplicate else ValueError()
        result[key] = value
    return result


def strict_json(raw, *, duplicate=None, nonfinite=None, forbid_floats=False):
    def reject(_):
        raise ValueError(nonfinite) if nonfinite else ValueError()

    return json.loads(raw, object_pairs_hook=partial(unique_object, duplicate=duplicate),
                      parse_constant=reject, parse_float=reject if forbid_floats else float)


@dataclass(frozen=True)
class AuditChange:
    entity: EntityRef
    old_revision: RevisionRef | None
    new_revision: RevisionRef | None
    timestamp: datetime
    operation: str
    confirmation: EntityRef | None = None
    challenge: EntityRef | None = None
    schema_version: int = 1

    def __post_init__(self):
        require_utc(self.timestamp)
        if not isinstance(self.entity, EntityRef) or self.operation not in OPERATIONS:
            raise ValueError("Invalid audit entity or operation.")
        for ref in (self.old_revision, self.new_revision):
            if ref is not None and not isinstance(ref, RevisionRef):
                raise ValueError("Typed revision reference is required.")
        if self.old_revision is None and self.new_revision is None:
            raise ValueError("Audit requires a revision reference.")
        if self.operation == "CREATE" and (self.old_revision is not None or self.new_revision is None):
            raise ValueError("Invalid create references.")
        if self.operation == "REVISE" and (self.old_revision is None or self.new_revision is None):
            raise ValueError("Invalid revise references.")
        for ref, kind in ((self.confirmation, "account_confirmation"), (self.challenge, "confirmation_challenge")):
            if ref is not None and (not isinstance(ref, EntityRef) or ref.entity_type != kind):
                raise ValueError("Invalid confirmation/challenge reference.")
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("Unsupported audit schema.")

    def canonical_json(self):
        def reference(ref):
            return ref.to_dict() if ref else None
        payload = {"entity": reference(self.entity), "old_revision": reference(self.old_revision),
                   "new_revision": reference(self.new_revision), "timestamp": utc_text(self.timestamp),
                   "operation": self.operation, "confirmation": reference(self.confirmation),
                   "challenge": reference(self.challenge), "schema_version": self.schema_version}
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        if len(text.encode("utf-8")) > MAX_AUDIT_BYTES:
            raise ValueError("Audit size limit exceeded.")
        return text

    @property
    def content_hash(self):
        return sha256(self.canonical_json().encode("utf-8")).hexdigest()

    @classmethod
    def from_json(cls, text):
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_AUDIT_BYTES:
            raise ValueError("Invalid audit size.")
        try:
            value = json.loads(text, object_pairs_hook=unique_object)
            if not isinstance(value, dict) or set(value) != {
                "entity", "old_revision", "new_revision", "timestamp", "operation",
                "confirmation", "challenge", "schema_version",
            }:
                raise ValueError("Invalid audit schema.")
            def reference(key, ref_class=EntityRef):
                return ref_class.from_dict(value[key]) if value[key] is not None else None
            result = cls(reference("entity"), reference("old_revision", RevisionRef),
                         reference("new_revision", RevisionRef), datetime.fromisoformat(value["timestamp"]),
                         value["operation"], reference("confirmation"), reference("challenge"), value["schema_version"])
            if result.canonical_json() != text:
                raise ValueError("Audit serialization must be canonical.")
            return result
        except (TypeError, KeyError, OverflowError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid audit schema.") from exc


def record_audit(entity, actor, old_revision, new_revision, operation, *, confirmation=None, challenge=None,
                 timestamp=None):
    """Derive references from persisted immutable revisions in the caller's short transaction.

    Source/evidence and confirmation/challenge identity objects are FK-ready protocols,
    not existence checks; their future owning schemas must implement concrete FKs.
    No caller-supplied old/new value blob is accepted.
    """
    from django.db import connection
    from .errors import InvalidReference
    from .models import AcceptedRevision
    from .values import utc_now

    if not connection.in_atomic_block:
        raise ValueError("Audit must be appended in the mutation transaction.")
    if not isinstance(entity, EntityRef):
        raise InvalidReference()

    def persisted_revision(revision):
        if revision is None:
            return None
        if not isinstance(revision, AcceptedRevision) or revision._state.adding or revision._state.db != "default":
            raise InvalidReference()
        try:
            stored = type(revision).objects.get(pk=revision.pk)
        except type(revision).DoesNotExist:
            raise InvalidReference() from None
        if (stored.logical_entity_type, stored.logical_entity_id) != (entity.entity_type, entity.id):
            raise InvalidReference()
        return stored

    old_record, new_record = persisted_revision(old_revision), persisted_revision(new_revision)
    if old_record is not None and new_record is not None:
        if type(old_record) is not type(new_record) or new_record.previous_revision_id != old_record.pk:
            raise InvalidReference()
    created_at = timestamp if timestamp is not None else utc_now()
    change = AuditChange(entity, old_record.reference if old_record else None,
                         new_record.reference if new_record else None, created_at, operation, confirmation, challenge)
    return append_audit(actor, change)


def append_audit(actor, change):
    from .models import CoreAudit

    return CoreAudit.objects.create(actor=actor, created_at=change.timestamp, schema_version=1,
                                    payload=change.canonical_json(), content_hash=change.content_hash)
