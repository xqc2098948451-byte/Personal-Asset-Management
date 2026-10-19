"""Source-independent, immutable accepted universe contracts and exact completeness."""
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from importlib.resources import files
import json
import re

RESOURCE_SHA256 = '2373af2918ef0c9dd2c28eba5bb3cf8350974727bd5fdfa5e949db39525b7b8f'
POLICY_ID = 'OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1'
POLICY_DATE = date(2026, 10, 19)
FIELD_GROUPS = frozenset({'LEGAL_IDENTITY', 'TARGET_INDEX', 'TARGET_ETF_RELATION', 'SHARE_CLASS',
    'CURRENCY', 'MANAGER_IDENTITY', 'DIRECT_SALES_ELIGIBILITY', 'PURCHASE_STATUS', 'PURCHASE_LIMIT'})


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True)
class UniverseField:
    group: str
    value_json: str
    provenance_json: str
    evidence_basis: str
    official_source_claim: bool
    policy_id: str | None
    policy_version: str | None
    policy_effective_date: date | None
    source_metadata_json: str

    @property
    def source_record_json(self):
        return canonical(json.loads(self.source_metadata_json) | {
            'normalized_output': self.value_json, 'provenance': self.provenance_json})

    def payload(self):
        return asdict(self) | {'policy_effective_date': self.policy_effective_date.isoformat() if self.policy_effective_date else None}


@dataclass(frozen=True)
class UniverseMember:
    share_code: str
    parent_code: str
    share_class: str
    currency: str
    target_index: str
    manager_name: str
    business_state: str
    availability_evidence_basis: str
    source_identity: str
    availability_json: str
    identity_json: str
    fields: tuple[UniverseField, ...]

    def field(self, group):
        return next(field for field in self.fields if field.group == group)

    @property
    def direct_sales_evidence_basis(self):
        return self.field('DIRECT_SALES_ELIGIBILITY').evidence_basis

    def payload(self):
        return {k: v for k, v in asdict(self).items() if k != 'fields'} | {
            'fields': [field.payload() for field in self.fields]}


@dataclass(frozen=True)
class ArtifactBinding:
    path: str
    content_hash: str
    size: int
    provenance_kind: str
    retention_date: date
    provenance_json: str

    def payload(self):
        return asdict(self) | {'retention_date': self.retention_date.isoformat()}


@dataclass(frozen=True)
class UniverseCandidate:
    snapshot_version: str
    assessment_cutoff: date
    publication_version_date: date
    publication_version_date_semantics: str
    source_version: str
    members: tuple[UniverseMember, ...]
    artifacts: tuple[ArtifactBinding, ...]
    acceptance_json: str
    coverage_json: str
    manifest_hash: str


def manifest_payload(candidate):
    return dict(schema_version=1, snapshot_version=candidate.snapshot_version, coverage_state='COMPLETE',
        assessment_cutoff=candidate.assessment_cutoff.isoformat(),
        publication_version_date=candidate.publication_version_date.isoformat(),
        publication_version_date_semantics=candidate.publication_version_date_semantics,
        source_version=candidate.source_version, acceptance=json.loads(candidate.acceptance_json),
        coverage=json.loads(candidate.coverage_json), members=[{'share_code': m.share_code,
            'payload_hash': digest(m.payload())} for m in candidate.members],
        artifacts=[a.payload() for a in candidate.artifacts])


def canonical_manifest(candidate):
    return canonical(manifest_payload(candidate))


def _member(data):
    fields = tuple(UniverseField(**(f | {'policy_effective_date': date.fromisoformat(f['policy_effective_date'])
        if f['policy_effective_date'] else None})) for f in data['fields'])
    return UniverseMember(**(data | {'fields': fields}))


# Anchor scope independently of any caller-supplied candidate or manifest hash.
_resource = json.loads(files('pam.market').joinpath('data/source02-v1.json').read_bytes())
if digest(_resource) != RESOURCE_SHA256:
    raise ValueError('Accepted SOURCE02 resource changed without a reviewed contract.')
_EXPECTED_MEMBERS = {m['share_code']: digest(m) for m in _resource['members']}
_EXPECTED_ARTIFACTS = digest(_resource['artifacts'])
_ACCEPTANCE = canonical(_resource['acceptance'])
_COVERAGE = canonical(_resource['coverage'])
_SOURCE_VERSION = _resource['source_version']
_POLICY_SCOPE = frozenset(_resource['policy_scope'])
_ACCEPTED_SCOPE = frozenset(_EXPECTED_MEMBERS)
del _resource


def candidate_from_resource(data, snapshot_version):
    if digest(data) != RESOURCE_SHA256:
        raise ValueError('Input resource is not the independently accepted scope.')
    artifacts = tuple(ArtifactBinding(**(a | {'retention_date': date.fromisoformat(a['retention_date'])})) for a in data['artifacts'])
    candidate = UniverseCandidate(snapshot_version, date.fromisoformat(data['assessment_cutoff']),
        date.fromisoformat(data['publication_version_date']), data['publication_version_date_semantics'],
        data['source_version'], tuple(_member(m) for m in data['members']),
        artifacts, canonical(data['acceptance']), canonical(data['coverage']), '')
    from dataclasses import replace
    candidate = replace(candidate, manifest_hash=sha256(canonical_manifest(candidate).encode()).hexdigest())
    return validate_candidate(candidate)


def validate_candidate(candidate):
    """Recheck trusted exact values/provenance, never merely submitted count/digest."""
    if not isinstance(candidate, UniverseCandidate):
        raise ValueError('Typed normalized universe candidate required.')
    try:
        if (not isinstance(candidate.snapshot_version, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', candidate.snapshot_version)
                or type(candidate.assessment_cutoff) is not date or candidate.assessment_cutoff != date(2026, 10, 18)
                or type(candidate.publication_version_date) is not date or candidate.publication_version_date != date(2026, 10, 18)
                or candidate.publication_version_date_semantics != 'ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE'
                or candidate.source_version != _SOURCE_VERSION or candidate.acceptance_json != _ACCEPTANCE
                or candidate.coverage_json != _COVERAGE or type(candidate.members) is not tuple or len(candidate.members) != 79
                or {m.share_code for m in candidate.members} != _ACCEPTED_SCOPE
                or len({m.parent_code for m in candidate.members}) != 23
                or tuple(m.share_code for m in candidate.members) != tuple(sorted(_ACCEPTED_SCOPE))):
            raise ValueError('Incomplete or unaccepted universe scope/date/provenance.')
        for member in candidate.members:
            if (type(member) is not UniverseMember or type(member.fields) is not tuple or len(member.fields) != 9
                    or {f.group for f in member.fields} != FIELD_GROUPS
                    or any(type(f) is not UniverseField for f in member.fields)
                    or digest(member.payload()) != _EXPECTED_MEMBERS[member.share_code]):
                raise ValueError('Unaccepted member identity, field, business state or evidence.')
        if (type(candidate.artifacts) is not tuple or any(type(a) is not ArtifactBinding for a in candidate.artifacts)
                or digest([a.payload() for a in candidate.artifacts]) != _EXPECTED_ARTIFACTS
                or sha256(canonical_manifest(candidate).encode()).hexdigest() != candidate.manifest_hash):
            raise ValueError('Invalid accepted artifacts or manifest hash.')
    except (KeyError, TypeError, AttributeError, StopIteration) as exc:
        raise ValueError('Malformed normalized universe candidate.') from exc
    return candidate


def validate_member_payload(payload):
    try:
        if digest(payload) != _EXPECTED_MEMBERS.get(payload['share_code']):
            raise ValueError('Unaccepted exact member payload.')
        return _member(payload)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Malformed exact member payload.') from exc


def validate_manifest(manifest):
    """Compact history commits to all original fields without duplicating members."""
    if (set(manifest) != {'schema_version', 'snapshot_version', 'coverage_state', 'assessment_cutoff', 'publication_version_date', 'publication_version_date_semantics',
            'source_version', 'acceptance', 'coverage', 'members', 'artifacts'}
            or manifest['schema_version'] != 1
            or manifest['coverage_state'] != 'COMPLETE'
            or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', manifest['snapshot_version'])
            or manifest['assessment_cutoff'] != '2026-10-18' or manifest['publication_version_date'] != '2026-10-18'
            or manifest['publication_version_date_semantics'] != 'ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE'
            or manifest['source_version'] != _SOURCE_VERSION or canonical(manifest['acceptance']) != _ACCEPTANCE
            or canonical(manifest['coverage']) != _COVERAGE
            or manifest['members'] != [{'share_code': code, 'payload_hash': _EXPECTED_MEMBERS[code]} for code in sorted(_ACCEPTED_SCOPE)]
            or digest(manifest['artifacts']) != _EXPECTED_ARTIFACTS):
        raise ValueError('Unaccepted complete manifest.')
    return manifest


@dataclass(frozen=True)
class DirectSalesSignal:
    share_code: str
    value: str
    observed_on: date
    channel_scope: str
    current: bool
    official_provenance: str


@dataclass(frozen=True)
class DirectSalesDecision:
    value: str
    status: str
    evidence_basis: str
    official_source_claim: bool
    policy_id: str | None = None
    policy_version: str | None = None
    policy_effective_date: date | None = None
    source_url: str | None = None
    document_locator: str | None = None
    official_provenance: tuple[str, ...] = ()


def decide_direct_sales(share_code, *, assessment_date, official, semantic_field_missing, source_check_succeeded):
    """Future decision vocabulary; publication remains bound to accepted V1 inputs."""
    if (share_code not in _ACCEPTED_SCOPE or type(assessment_date) is not date
            or type(semantic_field_missing) is not bool or type(source_check_succeeded) is not bool):
        raise ValueError('Unknown exact scope or decision context.')
    signals = []
    for signal in official:
        if (not isinstance(signal, DirectSalesSignal) or signal.value not in {'YES', 'NO'}
                or type(signal.observed_on) is not date or type(signal.current) is not bool
                or not isinstance(signal.official_provenance, str) or not signal.official_provenance.strip()):
            raise ValueError('Explicit typed official signal required.')
        if (signal.share_code == share_code and signal.current and signal.observed_on <= assessment_date
                and signal.channel_scope == 'ALL_MANAGER_OWN_DIRECT'):
            signals.append(signal)
    for value, status in [('NO', 'OFFICIAL_NEGATIVE'), ('YES', 'OFFICIAL_POSITIVE')]:
        matches = tuple(s.official_provenance for s in signals if s.value == value)
        if matches:
            return DirectSalesDecision(value, status, 'OFFICIAL_CURRENT_EXPLICIT', True, official_provenance=matches)
    if semantic_field_missing and source_check_succeeded and assessment_date >= POLICY_DATE:
        if share_code not in _POLICY_SCOPE:
            raise ValueError('Owner policy is not authorized for this exact share.')
        return DirectSalesDecision('YES', 'OWNER_POLICY_DEFAULT_POSITIVE', 'OWNER_POLICY_DEFAULT', False,
            POLICY_ID, 'V1', POLICY_DATE)
    return DirectSalesDecision('UNKNOWN', 'UNKNOWN', 'NO_ACCEPTED_CURRENT_EVIDENCE', False)
