"""Typed identities, not generic foreign keys. Concrete schemas must add real PROTECT FKs."""

from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

from .values import INT64_MAX, require_identifier


def require_uuid(value):
    if not isinstance(value, UUID) or value.int == 0:
        raise ValueError("A nonzero typed UUID is required.")
    return value


@dataclass(frozen=True)
class EntityRef:
    entity_type: str
    id: UUID
    version: int | None = None

    def __post_init__(self):
        require_identifier(self.entity_type)
        if any(word in self.entity_type.split("_") for word in ("secret", "password", "session", "token", "credential")):
            raise ValueError("Credential references are prohibited.")
        require_uuid(self.id)
        if self.version is not None and (type(self.version) is not int or not 1 <= self.version <= INT64_MAX):
            raise ValueError("Invalid reference version.")

    def to_dict(self):
        return {"entity_type": self.entity_type, "id": str(self.id), "version": self.version}

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or set(value) != {"entity_type", "id", "version"}:
            raise ValueError("Invalid reference schema.")
        identity = value["id"]
        if not isinstance(identity, str):
            raise ValueError("Invalid UUID serialization.")
        parsed = UUID(identity)
        if str(parsed) != identity:
            raise ValueError("UUID serialization must be canonical.")
        return cls(value["entity_type"], parsed, value["version"])


@dataclass(frozen=True)
class RevisionRef(EntityRef):
    def __post_init__(self):
        super().__post_init__()
        if not self.entity_type.endswith("_revision"):
            raise ValueError("Revision type must end in _revision.")


@dataclass(frozen=True)
class SourceRef(EntityRef):
    def __post_init__(self):
        super().__post_init__()
        if self.entity_type not in {"market_source", "manual_source", "calculation_source"}:
            raise ValueError("Invalid source kind.")


@dataclass(frozen=True)
class EvidenceRef(EntityRef):
    def __post_init__(self):
        super().__post_init__()
        if self.entity_type not in {"raw_market_evidence", "manual_evidence", "calculation_evidence"}:
            raise ValueError("Invalid evidence kind.")


@dataclass(frozen=True)
class AuthUserRef:
    """Typed bridge to Django's existing integer PK; not a new domain identity or owner table."""

    id: int
    version: int | None = None
    entity_type: ClassVar[str] = "auth_user"

    def __post_init__(self):
        if type(self.id) is not int or not 1 <= self.id <= INT64_MAX:
            raise ValueError("Invalid Django auth user identity.")
        if self.version is not None and (type(self.version) is not int or not 1 <= self.version <= INT64_MAX):
            raise ValueError("Invalid auth reference version.")

    def to_dict(self):
        return {"entity_type": self.entity_type, "id": self.id, "version": self.version}
