"""Hash-bound offline SOURCE04 artifacts. No HTTP, cookies or source admission."""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from functools import lru_cache
from importlib.resources import files
import json
import re

from pam.market.contracts import canonical
from pam.market.purchase_constraints import PurchaseConstraintFact, ADAPTER_VERSION
from pam.market.universe import ArtifactBinding, RESOURCE_SHA256 as UPSTREAM_RESOURCE_SHA256

RESOURCE_SHA256 = 'c7aed18e638d3a4dbbb4e9da4f7cda3e5c9a814a7041242f42e216ace71f119c'
_data = json.loads(files('pam.market').joinpath('data/source04-v1.json').read_bytes())
if sha256(canonical(_data).encode()).hexdigest() != RESOURCE_SHA256:
    raise ValueError('SOURCE04 resource changed without a reviewed checkpoint.')
if (_data['upstream_resource_sha256'] != UPSTREAM_RESOURCE_SHA256
        or _data['source04_validation'] != 'PASS_FOR_WU016_V1_SCOPE'
        or _data['adapter_version'] != ADAPTER_VERSION or _data['new_transport_required'] is not False):
    raise ValueError('Unaccepted SOURCE04/upstream/admission boundary.')
DEFAULT_VERSION = _data['default_snapshot_version']
_EXPECTED_FACTS = {f['share_code']: sha256(canonical(f).encode()).hexdigest() for f in _data['facts']}
_ARTIFACT_HASH = sha256(canonical(_data['artifacts']).encode()).hexdigest()


@dataclass(frozen=True)
class PurchaseConstraintCandidate:
    snapshot_version: str
    upstream_snapshot_version: str
    upstream_manifest_hash: str
    facts: tuple[PurchaseConstraintFact, ...]
    artifacts: tuple[ArtifactBinding, ...]
    manifest_hash: str
    new_transport_required: bool = False


def manifest(candidate):
    return dict(schema_version=1, snapshot_version=candidate.snapshot_version,
        upstream_snapshot_version=candidate.upstream_snapshot_version,
        upstream_manifest_hash=candidate.upstream_manifest_hash, adapter_version=ADAPTER_VERSION,
        facts=[dict(share_code=f.share_code, payload_hash=sha256(canonical(f.payload()).encode()).hexdigest())
               for f in candidate.facts], artifacts=[a.payload() for a in candidate.artifacts],
        new_transport_required=False)


def validate_fact_payload(payload):
    if (not isinstance(payload, dict) or sha256(canonical(payload).encode()).hexdigest()
            != _EXPECTED_FACTS.get(payload.get('share_code'))):
        raise ValueError('Unaccepted SOURCE04 exact fact/provenance.')
    return PurchaseConstraintFact.from_payload(payload)


def validate_candidate(candidate):
    if not isinstance(candidate, PurchaseConstraintCandidate):
        raise ValueError('Typed SOURCE04 candidate required.')
    if (not isinstance(candidate.snapshot_version, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', candidate.snapshot_version)
            or candidate.upstream_snapshot_version != _data['upstream_snapshot_version']
            or candidate.upstream_manifest_hash != _data['upstream_manifest_hash']
            or candidate.new_transport_required is not False or type(candidate.facts) is not tuple
            or tuple(f.share_code for f in candidate.facts) != tuple(sorted(_EXPECTED_FACTS))
            or len(candidate.facts) != 79):
        raise ValueError('Incomplete/unaccepted SOURCE04 or immutable upstream scope.')
    for fact in candidate.facts:
        if not isinstance(fact, PurchaseConstraintFact):
            raise ValueError('Typed exact fact required.')
        validate_fact_payload(fact.payload())
    if (type(candidate.artifacts) is not tuple or any(type(a) is not ArtifactBinding for a in candidate.artifacts)
            or sha256(canonical([a.payload() for a in candidate.artifacts]).encode()).hexdigest() != _ARTIFACT_HASH
            or sha256(canonical(manifest(candidate)).encode()).hexdigest() != candidate.manifest_hash):
        raise ValueError('Unaccepted SOURCE04 artifact/manifest binding.')
    for a in candidate.artifacts:
        if (not a.path.startswith('docs/work-units/') or '..' in a.path or '\\' in a.path
                or not re.fullmatch(r'[a-f0-9]{64}', a.content_hash) or not 0 < a.size <= 16*1024*1024):
            raise ValueError('Only bounded hash-bound accepted local artifacts may be read.')
    return candidate


@lru_cache(maxsize=32)
def load_packaged(*, snapshot_version=DEFAULT_VERSION):
    facts = tuple(PurchaseConstraintFact.from_payload(f) for f in _data['facts'])
    artifacts = tuple(ArtifactBinding(**(a | {'retention_date': date.fromisoformat(a['retention_date'])}))
                      for a in _data['artifacts'])
    candidate = PurchaseConstraintCandidate(snapshot_version, _data['upstream_snapshot_version'],
        _data['upstream_manifest_hash'], facts, artifacts, '')
    from dataclasses import replace
    return validate_candidate(replace(candidate, manifest_hash=sha256(canonical(manifest(candidate)).encode()).hexdigest()))
