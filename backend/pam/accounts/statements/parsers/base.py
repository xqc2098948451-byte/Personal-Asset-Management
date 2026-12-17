"""An in-memory boundary. Raw content must never enter a draft or diagnostics."""
from dataclasses import dataclass, field
from hashlib import sha256
from math import isfinite
import re
from typing import Protocol

from ..contracts import StatementDraft, validate_source


@dataclass(frozen=True, slots=True, kw_only=True)
class RawStatementDocument:
    channel: str
    source_digest: str
    source_bytes: bytes | None = field(default=None, repr=False)
    text_pages: tuple[str, ...] = field(default=(), repr=False)
    positioned_pages: tuple[tuple[tuple[float, float, str], ...], ...] = field(default=(), repr=False)

    def __post_init__(self):
        validate_source(self.channel, self.source_digest)
        if self.source_bytes is not None:
            if type(self.source_bytes) is not bytes or not self.source_bytes:
                raise ValueError('INVALID_BYTES')
            if sha256(self.source_bytes).hexdigest() != self.source_digest.lower():
                raise ValueError('DIGEST_MISMATCH')
        if type(self.text_pages) not in (tuple, list) or any(type(p) is not str for p in self.text_pages):
            raise ValueError('INVALID_PAGES')
        object.__setattr__(self, 'text_pages', tuple(self.text_pages))
        pages = []
        for page in self.positioned_pages:
            spans = []
            for y, x, text in page:
                if (type(text) is not str or not text.strip()
                        or not all(type(n) in (int, float) and isfinite(n) for n in (x, y))):
                    raise ValueError('INVALID_SPAN')
                spans.append((y, x, text))
            pages.append(tuple(spans))
        object.__setattr__(self, 'positioned_pages', tuple(pages))
        if not self.source_bytes and not any(p.strip() for p in self.text_pages) and not any(pages):
            raise ValueError('EMPTY_DOCUMENT')


@dataclass(frozen=True, slots=True)
class ParsedStatement:
    draft: StatementDraft
    fund_names: dict[str, str] = field(repr=False)
    agency_labels: dict[str, str] = field(repr=False)


@dataclass(frozen=True, slots=True)
class DetectionResult:
    matched: bool
    score: int
    reason_code: str

    def __post_init__(self):
        if type(self.matched) is not bool or type(self.score) is not int:
            raise ValueError('INVALID_DETECTION')
        if type(self.reason_code) is not str or not re.fullmatch('[A-Z][A-Z0-9_]{0,47}', self.reason_code):
            raise ValueError('INVALID_REASON_CODE')


class BaseStatementParser(Protocol):
    """Implement with stateless, trusted code and no I/O."""
    company_id: str
    parser_id: str
    parser_version: str

    def detect(self, document: RawStatementDocument) -> DetectionResult: ...

    def parse(self, document: RawStatementDocument) -> StatementDraft | ParsedStatement: ...
