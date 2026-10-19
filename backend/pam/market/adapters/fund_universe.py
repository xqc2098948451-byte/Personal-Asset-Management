"""Offline, hash-bound SOURCE02 artifacts. This adapter grants no HTTP capability."""
import csv
from hashlib import sha256
from importlib.resources import files
import io
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

PREFIX = 'docs/work-units/'
MATRIX = 'SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv'
POLICY = 'SOURCE02-FINAL-SOURCE-POLICY-COVERAGE-20261019.json'
IDENTITY = 'SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018-identity-map.csv'
FREEZE = 'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
OWNER = 'SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-owner-instruction.txt'
REVIEW = 'SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-independent-review.json'
SEAL = 'SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-review-inputs.json'
INPUTS = 'SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-source-inputs.json'
INPUT_HASHES = {
    MATRIX: '057f5f206dcfdeec9759c0329043771a0c926474d8024e3a2ed04cdaa3391a3c',
    POLICY: '1c14fc9fe2da8903f3b48c15e6a0fffdda0aa4a9ed74359b7a589c4f4c26ab71',
    IDENTITY: '9df370b8ea490a8c38036a985e3afab17625edc698c7ffe3b59ef0647866c3bb',
    FREEZE: 'aae3b4499eb0a8974e01d6fcb004211e41400b50e44fcaaa5f3a02f0599e63b6',
    OWNER: '4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22',
    REVIEW: '1cfae663956b206d8df405f206c29b7b6beda8f9e00e85c804de15a6a7182c76',
    SEAL: '0925091c97021b3b0e759e5850856c6915cce7314a294090957e72e70c10b685',
    INPUTS: '8c7ec37d2fa7c8aa7380ca02362ca6f266db6d0436f31fe2df78832660180172',
}
DEFAULT_VERSION = 'WU014-SOURCE02-20261018-OWNER-POLICY-20261019-V1'


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def canonical_eid_identity(url, share_code):
    """A detail URL is an adapter input, never an access authorization."""
    if not isinstance(share_code, str) or re.fullmatch(r'\d{6}', share_code) is None:
        raise ValueError('Exact share code required.')
    parsed = urlsplit(url)
    if (parsed.scheme != 'http' or parsed.netloc != 'eid.csrc.gov.cn'
            or parsed.path != '/fund/disclose/fund_detail.do' or parsed.fragment):
        raise ValueError('Not an accepted EID detail identity.')
    query = parse_qs(parsed.query, keep_blank_values=True)
    fund_id = query.get('fundId', [])
    if set(query) - {'fundId', 'rnd'} or len(fund_id) != 1 or re.fullmatch(r'[1-9]\d*', fund_id[0]) is None:
        raise ValueError('Ambiguous/missing EID fundId.')
    return f'CSRC_EID:fund:{fund_id[0]}:share:{share_code}'


def _build_accepted(root, reader=None):
    """Shared reproducible recipe, using only independently accepted input bytes."""
    root = Path(root)
    read = reader or (lambda path: (root/path).read_bytes())
    bodies = {}
    for name, digest in INPUT_HASHES.items():
        body = read(PREFIX+name)
        if not isinstance(body, bytes) or sha256(body).hexdigest() != digest:
            raise ValueError(f'Accepted input hash mismatch: {name}')
        bodies[name] = body
    table = lambda name: list(csv.DictReader(io.StringIO(bodies[name].decode('utf-8-sig'), newline='')))
    matrix, identities, frozen = table(MATRIX), table(IDENTITY), table(FREEZE)
    policy, review = json.loads(bodies[POLICY]), json.loads(bodies[REVIEW])
    if (review['result'] != 'PASS' or review['material_finding_count'] != 0
            or review['sealed_input_manifest_sha256'] != INPUT_HASHES[SEAL]):
        raise ValueError('SOURCE02 requires independent acceptance.')
    identity = {r['share_code']: r for r in identities}
    freeze = {r['share_code']: r for r in frozen}
    if (len(identity) != len(identities) or len(freeze) != len(frozen) or len(identity) != 79
            or set(identity) != set(freeze) or len(matrix) != 711):
        raise ValueError('Accepted exact-scope identity mismatch.')
    grouped = {code: {} for code in identity}
    for row in matrix:
        group, code = row['field_group'], row['share_code']
        if code not in grouped or group in grouped[code]:
            raise ValueError('Duplicate/unknown accepted field.')
        grouped[code][group] = row
    official = {}
    def proofs(value):
        if isinstance(value, dict):
            if value.get('body_sha256'):
                digest = value['body_sha256']
                record = official.setdefault(digest, {'path': value['raw_path'], 'proofs': {}})
                record['proofs'][_canonical(value)] = value
            for child in value.values(): proofs(child)
        elif isinstance(value, list):
            for child in value: proofs(child)
    members = []
    for code in sorted(identity):
        idn, business, groups = identity[code], freeze[code], grouped[code]
        if set(groups) != set(policy['business_field_groups']) or idn['mapping_status'] != 'EXACT':
            raise ValueError('Missing accepted exact field/mapping.')
        legal = json.loads(groups['LEGAL_IDENTITY']['normalized_output'])
        klass = json.loads(groups['SHARE_CLASS']['normalized_output'])['share_class']
        normalize_class = lambda value: {'美元现汇': 'UNLETTERED_USD_SPOT', '美元现钞': 'UNLETTERED_USD_CASH'}.get(value, value)
        source_identity = canonical_eid_identity(idn['canonical_eid_detail_url'], code)
        if (legal['share_code'] != code or legal['eid_fund_id'] != idn['eid_fund_id']
                or klass != legal['share_class'] or klass != normalize_class(idn['share_class'])
                or klass != normalize_class(business['share_class'])
                or legal['currency'] != idn['currency'] or legal['currency'] != business['currency']
                or legal['currency'] != json.loads(groups['CURRENCY']['normalized_output'])['currency']
                or business['parent_code'] != idn['parent_code']):
            raise ValueError('Exact class/currency/parent binding mismatch.')
        fields = []
        for group, row in sorted(groups.items()):
            if row['eid_fund_id'] != idn['eid_fund_id'] or row['parent_code'] != business['parent_code']:
                raise ValueError('Cross-fund field binding.')
            if (row['business_state'], row['availability_evidence_basis']) != (business['eligibility'], business['evidence_basis']):
                raise ValueError('Business freeze changed.')
            proofs(json.loads(row['provenance']))
            fields.append(dict(group=group, value_json=row['normalized_output'], provenance_json=row['provenance'],
                evidence_basis=row['evidence_basis'], official_source_claim=row['official_source_claim'] == 'true',
                policy_id=row['policy_id'] or None, policy_version='V1' if row['policy_id'] else None,
                policy_effective_date=row['policy_effective_date'] or None,
                source_metadata_json=_canonical({k: v for k, v in row.items() if k not in {'normalized_output', 'provenance'}})))
        proofs(json.loads(idn['mapping_provenance']))
        members.append(dict(share_code=code, parent_code=business['parent_code'], share_class=klass,
            currency=legal['currency'], target_index=json.loads(groups['TARGET_INDEX']['normalized_output'])['target_index'],
            manager_name=legal['manager_name'], business_state=business['eligibility'],
            availability_evidence_basis=business['evidence_basis'], source_identity=source_identity,
            availability_json=_canonical(business), identity_json=_canonical(idn), fields=fields))
    artifacts = []
    for name, digest in INPUT_HASHES.items():
        artifacts.append(dict(path=PREFIX+name, content_hash=digest, size=len(bodies[name]),
            provenance_kind='OWNER_POLICY_AUTHORITY' if name == OWNER else 'ACCEPTED_LOCAL_ARTIFACT',
            retention_date='2026-10-19', provenance_json=_canonical(dict(artifact_sha256=digest,
                accepted_review_sha256=INPUT_HASHES[REVIEW], official_source_claim=False))))
    for digest, record in sorted(official.items()):
        data = read(record['path'])
        if sha256(data).hexdigest() != digest:
            raise ValueError(f'Official archived body hash mismatch: {digest}')
        evidence = list(record['proofs'].values())
        artifacts.append(dict(path=record['path'], content_hash=digest, size=len(data),
            provenance_kind='OFFICIAL_ARCHIVED_RESPONSE',
            retention_date=max(p['retrieved_at'][:10] for p in evidence), provenance_json=_canonical(evidence)))
    return dict(schema_version=1, members=members, artifacts=artifacts,
        assessment_cutoff='2026-10-18', publication_version_date='2026-10-18',
        publication_version_date_semantics='ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE',
        source_version='SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018',
        coverage=policy['coverage'], policy_scope=policy['policy_scope']['exact_share_codes'],
        acceptance=dict(status='PASS_FOR_WU014_V1_SCOPE', source_work=review['reviewed_source_work_sha'],
            review_sha256=INPUT_HASHES[REVIEW], sealed_input_manifest_sha256=INPUT_HASHES[SEAL],
            owner_instruction_sha256=INPUT_HASHES[OWNER], source_base_sha=policy['source_base_sha'],
            business_freeze_sha=policy['business_freeze_sha']))


def load_packaged(*, snapshot_version=DEFAULT_VERSION):
    from ..universe import candidate_from_resource
    data = json.loads(files('pam.market').joinpath('data/source02-v1.json').read_bytes())
    return candidate_from_resource(data, snapshot_version)


def load_accepted(root, *, reader=None, snapshot_version=DEFAULT_VERSION):
    from ..universe import candidate_from_resource
    return candidate_from_resource(_build_accepted(root, reader), snapshot_version)
