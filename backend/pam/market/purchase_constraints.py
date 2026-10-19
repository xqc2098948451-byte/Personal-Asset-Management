"""Exact dated purchase facts. Public constraints carry no trading capability."""
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
import json
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from .contracts import SemanticKey, canonical, decimal_text

ADAPTER_VERSION = 'SOURCE04-ACCEPTED-ARTIFACT-v1'
STATUSES = frozenset({'OPEN', 'LIMITED', 'SUSPENDED', 'UNKNOWN'})


@dataclass(frozen=True)
class PurchaseConstraintFact:
    share_code: str
    share_class: str
    currency: str
    channel: str
    scope: str
    status: str
    limit: Decimal | None
    limit_unit: str | None
    effective_date: date | None
    source_date: date | None
    checked_at: datetime
    fetched_at: datetime
    source_id: str
    source_url: str
    document_locator: str
    evidence_hash: str
    parser_version: str
    revision: str
    supersedes: tuple[str, ...]
    event_kind: str
    aggregation_codes: tuple[str, ...]
    threshold_inclusive: bool | None
    provenance_json: str

    def validate(self):
        if (not re.fullmatch(r'\d{6}', self.share_code) or not re.fullmatch(r'[A-Z]{3}', self.currency)
                or self.status not in STATUSES or self.event_kind not in {'RESTRICTION','RESUMPTION','CORRECTION'}
                or self.source_id != 'CSRC_EID' or self.limit_unit not in {None, 'CURRENCY_AMOUNT'}
                or self.threshold_inclusive is not None and type(self.threshold_inclusive) is not bool):
            raise ValueError('Invalid exact purchase constraint identity/status/unit.')
        self.semantic_key()
        for value in (self.checked_at, self.fetched_at):
            require_utc(value)
        for value in (self.source_date, self.effective_date):
            if value is not None and type(value) is not date:
                raise ValueError('Explicit source/effective date required when known.')
        if self.source_date and self.source_date > self.checked_at.astimezone(ZoneInfo('Asia/Shanghai')).date():
            raise ValueError('A future publication cannot establish a current fact.')
        if self.fetched_at > self.checked_at:
            raise ValueError('Current check cannot predate the retained source fetch.')
        for value in (self.evidence_hash, self.revision, *self.supersedes):
            if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{64}', value):
                raise ValueError('Exact hash/revision identity required.')
        if (type(self.supersedes) is not tuple or len(set(self.supersedes)) != len(self.supersedes)
                or self.revision in self.supersedes or len(self.supersedes) > 64
                or type(self.aggregation_codes) is not tuple or not self.aggregation_codes
                or self.share_code not in self.aggregation_codes or len(self.aggregation_codes) > 79
                or any(not re.fullmatch(r'\d{6}', c) for c in self.aggregation_codes)):
            raise ValueError('Explicit bounded lineage/aggregation scope required.')
        if self.limit is not None:
            if not isinstance(self.limit, Decimal) or not self.limit.is_finite() or self.limit <= 0:
                raise ValueError('Only positive finite purchase caps are valid.')
            decimal_text(self.limit)
        if self.status == 'LIMITED' and self.limit is None:
            raise ValueError('Limited purchase requires its positive cap.')
        if self.status in {'OPEN','SUSPENDED','UNKNOWN'} and self.limit is not None:
            raise ValueError('An inactive/unknown cap must not imply a numeric permission.')
        parsed = urlsplit(self.source_url)
        if (parsed.scheme not in {'http','https'} or parsed.netloc != 'eid.csrc.gov.cn'
                or parsed.path != '/fund/disclose/instance_show_pdf_id.do'
                or not re.fullmatch(r'instanceid=[1-9]\d*', parsed.query) or parsed.fragment):
            raise ValueError('Only exact public formal EID document locators are accepted.')
        if (not self.document_locator or len(self.document_locator) > 2048
                or not self.parser_version or len(self.parser_version) > 64
                or not isinstance(self.provenance_json, str) or len(self.provenance_json) > 524288
                or not isinstance(json.loads(self.provenance_json), dict)):
            raise ValueError('Bounded source locator/parser/provenance required.')
        return self

    def semantic_key(self):
        return SemanticKey('constraint', (self.share_code, self.share_class, self.channel, self.scope, self.currency))

    def payload(self):
        data = asdict(self)
        for name in ('effective_date','source_date','checked_at','fetched_at'):
            data[name] = getattr(self, name).isoformat() if getattr(self, name) is not None else None
        data['limit'] = decimal_text(self.limit) if self.limit is not None else None
        data['supersedes'], data['aggregation_codes'] = list(self.supersedes), list(self.aggregation_codes)
        return data

    @classmethod
    def from_payload(cls, payload):
        values = dict(payload)
        for name in ('effective_date', 'source_date'):
            values[name] = date.fromisoformat(values[name]) if values[name] is not None else None
        for name in ('checked_at','fetched_at'):
            values[name] = datetime.fromisoformat(values[name])
        values['limit'] = Decimal(values['limit']) if values['limit'] is not None else None
        values['supersedes'], values['aggregation_codes'] = tuple(values['supersedes']), tuple(values['aggregation_codes'])
        return cls(**values).validate()


def constraint_row_eligible(policy, now, *, source_date, current, fallback, conflict, lineage, validation, known):
    """Qualification only. This WU adds no row deletion capability or cleanup job."""
    policy.validate()
    require_utc(now)
    flags = (current, fallback, conflict, lineage, validation, known)
    return (all(type(flag) is bool for flag in flags) and known and not any(flags[:-1])
            and type(source_date) is date and source_date < policy.cutoff(now, 'observation', 'constraint'))
