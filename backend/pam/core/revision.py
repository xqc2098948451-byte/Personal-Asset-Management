"""Confirmation/amendment reference contracts only; no business confirmation or history tables."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID
import re

from .references import AuthUserRef, EntityRef, require_uuid
from .values import BusinessDate, require_identifier, require_utc, utc_text


@dataclass(frozen=True)
class ConfirmationReference:
    confirmation_id: UUID
    module: str
    scope: str
    as_of: BusinessDate
    confirmed_at: datetime
    source_kind: str
    content_hash: str
    actor: EntityRef | AuthUserRef
    carry_from: EntityRef | None = None
    schema_version: int = 1

    def __post_init__(self):
        require_uuid(self.confirmation_id)
        require_identifier(self.module)
        require_identifier(self.scope)
        require_utc(self.confirmed_at)
        if not isinstance(self.as_of, BusinessDate) or not isinstance(self.actor, (EntityRef, AuthUserRef)):
            raise ValueError("Typed business date and actor reference are required.")
        if self.source_kind not in {"USER_MANUAL", "USER_CARRY_FORWARD_CONFIRMATION"}:
            raise ValueError("Invalid confirmation source kind.")
        if not isinstance(self.content_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", self.content_hash):
            raise ValueError("SHA-256 content hash is required.")
        if self.carry_from is not None and (not isinstance(self.carry_from, EntityRef)
                                            or self.carry_from.entity_type != "account_confirmation"):
            raise ValueError("Invalid carry reference.")
        if (self.source_kind == "USER_CARRY_FORWARD_CONFIRMATION") != (self.carry_from is not None):
            raise ValueError("Carry source and reference must agree.")
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("Unsupported confirmation schema.")

    def to_dict(self):
        return {"confirmation_id": str(self.confirmation_id), "module": self.module, "scope": self.scope,
                "as_of": self.as_of.to_dict(), "confirmed_at": utc_text(self.confirmed_at),
                "source_kind": self.source_kind, "content_hash": self.content_hash, "actor": self.actor.to_dict(),
                "carry_from": self.carry_from.to_dict() if self.carry_from else None, "schema_version": self.schema_version}


@dataclass(frozen=True)
class AmendmentReference:
    amendment_id: UUID
    original: EntityRef
    corrected_at: datetime
    correction_run: EntityRef
    previous_amendment: EntityRef | None = None
    reason: str | None = None
    schema_version: int = 1

    def __post_init__(self):
        require_uuid(self.amendment_id)
        require_utc(self.corrected_at)
        if not isinstance(self.original, EntityRef) or not isinstance(self.correction_run, EntityRef):
            raise ValueError("Typed original and correction run are required.")
        if self.previous_amendment is not None and (not isinstance(self.previous_amendment, EntityRef)
                                                    or not self.previous_amendment.entity_type.endswith("_amendment")):
            raise ValueError("Invalid amendment reference.")
        if self.reason is not None and (not isinstance(self.reason, str) or not 1 <= len(self.reason) <= 256):
            raise ValueError("Invalid amendment reason.")
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("Unsupported amendment schema.")

    def to_dict(self):
        return {"amendment_id": str(self.amendment_id), "original": self.original.to_dict(),
                "corrected_at": utc_text(self.corrected_at), "correction_run": self.correction_run.to_dict(),
                "previous_amendment": self.previous_amendment.to_dict() if self.previous_amendment else None,
                "reason": self.reason, "schema_version": self.schema_version}
