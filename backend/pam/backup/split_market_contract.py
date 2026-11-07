"""Closed MARKET_LATEST v2 NAV contract; no package-directed SQL or model names.

Only admitted SOURCE01 NAV and current fund identity are implemented. Other
business datasets fail closed when nonempty, including SOURCE05 quotes. Old
unselected provenance is count/hash audit, never a second raw-history archive.
"""
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime, timezone
import hashlib
import json
from uuid import UUID
from zoneinfo import ZoneInfo

from django.apps import apps
from django.db import connection
from django.db.models import UUIDField

from pam.market.contracts import canonical as market_canonical, from_payload, SemanticKey
from pam.market.funds import NAV_CONTRACTS, SOURCE_REVIEW_SHA256, require_contract
from pam.market.models import PIN_CLASSES

from . import split_contract as personal
from .restore import RestoreInvalid

# Metadata-only binding obtained by Root's fixed read-only native probe. This
# is one existing protected fixture, never an admitted network/source contract.
LEGACY_SOURCE_ID = '28a8cc2244a9468fbeae1517caa7c3d3'
LEGACY_OBSERVATION_ID = 'f964ec381ab0431a95070d411893a60d'
LEGACY_EVIDENCE_ID = 'ee08feb2a5b247ee9de243a78810bc92'
LEGACY_BODY = '0a324afb8047bdce0c0be9c8958942f77371c8985a65ca0a1180f72d9f19ca60'
LEGACY_PAYLOAD = 'aa6977646f1265d1692f3d4415fe3d57f3846dce6ebbb4c75c2469ed756de546'
LEGACY_KEY = '["nav","SYNTHETIC-WU040","A","CNY","UNIT_NAV"]'
LEGACY_SPEC = dict(identifier='WU040-SYNTHETIC', version='v1', host='synthetic.invalid',
    paths=['/synthetic-only'], mime_types=['text/plain'], max_bytes=4096,
    terms_review='SYNTHETIC_NO_NETWORK', min_interval_seconds=1,
    calendar_id='synthetic-calendar', timezone='Asia/Shanghai')


class _LegacyFixture:
    from types import SimpleNamespace
    spec = SimpleNamespace(**LEGACY_SPEC)
    key = LEGACY_KEY


LEGACY = _LegacyFixture()

MAX_MARKET_BYTES = 128 * 1024 * 1024
MAX_BODY_BYTES = 16 * 1024 * 1024
MAX_BODIES_BYTES = 512 * 1024 * 1024
MAX_PACKAGE_BYTES = 768 * 1024 * 1024
MAX_PRIVATE_BYTES = 2 * 1024 * 1024 * 1024
SCHEMA_VERSION = 1
SOURCE_SCOPE = 'SOURCE01_SIX_NAV_AND_PREDECLARED_LEGACY_ONLY'
PROJECTION_MODE = 'LATEST_ACCEPTED_NAV_WITH_EXPLICIT_PROTECTION_V1'

TABLES = {
    'market_marketsource': tuple('id identifier version spec validation_status'.split()),
    'market_retentionpolicy': tuple('id version payload created_at'.split()),
    'market_rawbody': tuple('content_hash size availability prune_intent intent_policy intent_data_generation intent_protection_generation intent_core_generation intent_started_at'.split()),
    'market_rawmarketevidence': tuple('id source_id body_id content_hash request_path fetched_at as_of_date parser_version mime_type size'.split()),
    'market_observation': tuple('id source_id evidence_id kind retention_class semantic_key as_of_date calendar_id source_timezone payload payload_hash schema_version created_at previous_identity nav_revision'.split()),
    'market_evidenceparse': tuple('id evidence_id observation_identity parsed_at'.split()),
    'market_bodyreference': tuple('id body_id observation_id evidence_id'.split()),
    'market_protectionowner': tuple('name version'.split()),
    'market_retentionpin': tuple('id group owner_id reference pin_class reason target_kind target_identity scope durable created_at expires_at policy_version protection_version'.split()),
    'market_activescope': tuple('id owner_id source_id semantic_key reference'.split()),
    'market_sourcevalidationrecord': tuple('id source_id evidence_id recorded_at access_success parse_success new_data_date validation_status'.split()),
    'market_sourceadmission': tuple('id source_id status contract_hash review_sha256 reviewed_candidate created_at'.split()),
    'market_fundmetadatarevision': tuple('id source_id admission_id evidence_id code share_class currency retention_class payload payload_hash created_at'.split()),
}
# These names are trusted literals. A nonempty unsupported business table cannot
# silently vanish into an otherwise valid latest NAV package.
UNSUPPORTED = tuple(('bondsourceadmission bondinstrumentrevision bondrevisionevidence '
    'bondenrichmentrequest bondcollectionfailure funduniversesnapshot funduniversemember '
    'funduniverseartifact funduniversepublication funduniversecurrent funduniversevalidationwindow '
    'funduniversevalidationclosure purchaseconstraintobservation purchaseconstraintartifact '
    'purchaseconstraintvalidationwindow purchaseconstraintvalidationclosure bondquotesnapshot '
    'bondquoteside bondquotepublication bondquotecurrent bondquoterefreshstate rawbodywriteintent').split())
AUDIT_ONLY = {
    'market_pinrelease': tuple('group owner_id reason released_at'.split()),
    'market_sourcerefreshpolicy': tuple('policy_id version timezone active_start active_end min_interval_seconds max_opportunities_per_day enabled'.split()),
    'market_sourcerefreshstate': tuple('key scope identifier generation status pending_id payload'.split()),
    'market_sourcerefreshattempt': tuple('opportunity_id policy_id policy_version profile_id profile_version source_id host_id local_date local_hour reserved_at claimed_at completed_at phase outcome'.split()),
}
STATE_COLUMNS = tuple('id data_generation protection_generation policy_id integrity_ok migration_complete protection_complete'.split())


def read_tables(database, allowlist=TABLES):
    result = {}
    total_bytes = 0
    for table, columns in allowlist.items():
        if {r[1] for r in database.execute(f'PRAGMA table_info("{table}")')} != set(columns):
            raise RestoreInvalid('MARKET_LATEST source columns differ.')
        rows = []
        for r in database.execute('SELECT ' + ','.join('"'+c+'"' for c in columns) +
                f' FROM "{table}" LIMIT ?', (personal.MAX_TABLE_ROWS + 1,)):
            total_bytes += len(personal.canonical(list(r)))
            if total_bytes > MAX_MARKET_BYTES:
                raise RestoreInvalid('MARKET_LATEST source projection byte bound exceeded.')
            rows.append(list(r))
        result[table] = dict(columns=list(columns), rows=sorted(rows, key=personal.canonical))
    return result


def records(tables, table):
    return [dict(zip(TABLES[table], r, strict=True)) for r in tables[table]['rows']]


def validate_tables(tables, allowlist=TABLES):
    if type(tables) is not dict or set(tables) != set(allowlist):
        raise RestoreInvalid('MARKET_LATEST table allowlist differs.')
    models = {m._meta.db_table: m for m in apps.get_app_config('market').get_models()}
    total = 0
    for table, columns in allowlist.items():
        value = tables[table]
        if (type(value) is not dict or set(value) != {'columns', 'rows'} or
                value['columns'] != list(columns) or type(value['rows']) is not list):
            raise RestoreInvalid('MARKET_LATEST column allowlist differs.')
        rows = value['rows']
        total += len(rows)
        if len(rows) > personal.MAX_TABLE_ROWS or total > personal.MAX_TOTAL_ROWS:
            raise RestoreInvalid('MARKET_LATEST row bound exceeded.')
        fields = {f.column: f for f in models[table]._meta.local_fields}
        seen = set()
        for row in rows:
            if type(row) is not list or len(row) != len(columns):
                raise RestoreInvalid('MARKET_LATEST row shape differs.')
            if row[0] in seen:
                raise RestoreInvalid('MARKET_LATEST duplicate primary identity.')
            seen.add(row[0])
            for column, cell in zip(columns, row, strict=True):
                field = fields[column]
                kind = field.db_type(connection).lower()
                if cell is None:
                    if not field.null:
                        raise RestoreInvalid('MARKET_LATEST required scalar is missing.')
                elif 'int' in kind or kind == 'bool':
                    if (type(cell) is not int or not -(2**63) <= cell < 2**63 or
                            (kind == 'bool' and cell not in (0, 1))):
                        raise RestoreInvalid('MARKET_LATEST integer scalar is invalid.')
                elif type(cell) is not str or len(cell.encode()) > personal.MAX_CELL_BYTES:
                    raise RestoreInvalid('MARKET_LATEST text scalar is invalid.')
                elif isinstance(field, UUIDField) and (len(cell) != 32 or UUID(cell).hex != cell):
                    raise RestoreInvalid('MARKET_LATEST UUID scalar is invalid.')
                elif field.max_length is not None and len(cell) > field.max_length:
                    raise RestoreInvalid('MARKET_LATEST text field bound exceeded.')
        if rows != sorted(rows, key=personal.canonical):
            raise RestoreInvalid('MARKET_LATEST row order is not canonical.')


def _source_contract(source):
    if (source['id'], source['identifier'], source['version'], json.loads(source['spec']), source['validation_status']) == (
            LEGACY_SOURCE_ID, 'WU040-SYNTHETIC', 'v1', LEGACY_SPEC, 'NOT_VALIDATED'):
        return LEGACY
    candidates = list(NAV_CONTRACTS.values())
    if source['identifier'].startswith('eid-nav-'):
        from pam.market.confirmed_funds import resolve_confirmed_nav_contract
        candidates.append(resolve_confirmed_nav_contract(source['identifier'].removeprefix('eid-nav-')))
    if source['identifier'].startswith('official-live-nav-'):
        from pam.market.fund_live_nav import resolve_live_nav_contract
        candidates.append(resolve_live_nav_contract(source['identifier'].removeprefix('official-live-nav-')))
    if source['identifier'].startswith('official-dividend-nav-'):
        from pam.market.dividend_live_nav import resolve_contract
        candidates.append(resolve_contract(source['identifier'].removeprefix('official-dividend-nav-')))
    if source['identifier'].startswith('official-gold-nav-'):
        from pam.market.gold_nav import resolve_contract
        candidates.append(resolve_contract(source['identifier'].removeprefix('official-gold-nav-')))
    for candidate in candidates:
        contract = candidate if candidate.parser in ('EID_EXACT_NAV_V1','EXACT_FUND_LIVE_CNY_NAV_V3',
                                                     'DIVIDEND_EID_DETAIL_NAV_V1','GOLD_EID_DETAIL_NAV_V1') else require_contract(candidate)
        expected = asdict(contract.spec)
        expected['paths'], expected['mime_types'] = list(expected['paths']), list(expected['mime_types'])
        if (source['identifier'], source['version'], json.loads(source['spec']), source['validation_status']) == (
                contract.spec.identifier, contract.spec.version, expected, 'NOT_VALIDATED'):
            return contract
    raise RestoreInvalid('Unsupported active MARKET_LATEST source identity.')


def _owner_reference_supported(owner, reference, tables, personal_tables):
    """Trusted read-only resolvers, without querying or mutating the live ORM."""
    if owner == 'WU040_SYNTHETIC_ONLY':
        return reference == 'synthetic-preservation' and any(
            r['id'] == LEGACY_SOURCE_ID for r in records(tables, 'market_marketsource'))
    if owner == 'wu013-fund-nav':
        if reference.startswith('NAV_CURRENT:'):
            identity = UUID(reference.removeprefix('NAV_CURRENT:')).hex
            return any(r['id'] == identity for r in records(tables, 'market_observation'))
        if reference.startswith('SOURCE01_VALIDATION:'):
            identity = UUID(reference.removeprefix('SOURCE01_VALIDATION:')).hex
            return any(r['id'] == identity and r['id'] != LEGACY_SOURCE_ID for r in records(tables, 'market_marketsource'))
        return any(reference == f"NAV_SCOPE:{UUID(r['source_id'])}:{r['semantic_key']}"
            for r in records(tables, 'market_activescope'))
    table = {'WU021_VALUATION_CURRENT': 'calculation_inputcapture',
        'WU021_EXACT_REPLAY': 'calculation_exactreplayevidence',
        'WU022_SNAPSHOT_CAPTURE': 'history_monthlysnapshot',
        'WU023_HISTORICAL_EVIDENCE': 'history_historicalreplayevidence'}.get(owner)
    if table is None or personal_tables is None:
        return False
    identity = UUID(reference).hex
    index = personal.TABLES[table].index('id')
    return any(row[index] == identity for row in personal_tables[table]['rows'])


def validate_semantics(tables, snapshot_at, personal_tables=None):
    """Read-only validation uses only archive values and trusted frozen contracts."""
    validate_tables(tables)
    snapshot_time = datetime.fromisoformat(snapshot_at)
    if snapshot_time.tzinfo is None:
        raise RestoreInvalid('MARKET_LATEST snapshot time lacks timezone.')
    sources = {r['id']: r for r in records(tables, 'market_marketsource')}
    contracts = {key: _source_contract(row) for key, row in sources.items()}
    bodies = {r['content_hash']: r for r in records(tables, 'market_rawbody')}
    evidence = {r['id']: r for r in records(tables, 'market_rawmarketevidence')}
    observations = {r['id']: r for r in records(tables, 'market_observation')}
    admissions = {r['id']: r for r in records(tables, 'market_sourceadmission')}
    admitted_sources = set()
    for row in admissions.values():
        c = contracts.get(row['source_id'])
        if (c is None or c is LEGACY or row['status'] != 'PASS' or row['contract_hash'] != c.digest or
                row['review_sha256'] != SOURCE_REVIEW_SHA256 or
                row['reviewed_candidate'] != '0548ce8f3a5417c80543c888fda5f1a92250489e'):
            raise RestoreInvalid('MARKET_LATEST admission binding differs.')
        admitted_sources.add(row['source_id'])
    exact_nav_sources = {key for key, value in contracts.items()
        if getattr(value, 'parser', None) in ('EID_EXACT_NAV_V1', 'EXACT_FUND_LIVE_CNY_NAV_V3',
                                                 'DIVIDEND_EID_DETAIL_NAV_V1','GOLD_EID_DETAIL_NAV_V1')}
    if set(sources) - {LEGACY_SOURCE_ID} - exact_nav_sources != admitted_sources:
        raise RestoreInvalid('MARKET_LATEST source lacks exact admission.')
    for body in bodies.values():
        if (not personal.SHA256.fullmatch(body['content_hash']) or not 0 <= body['size'] <= MAX_BODY_BYTES or
                body['availability'] != 'PRESENT' or any(body[k] is not None for k in TABLES['market_rawbody'][3:])):
            raise RestoreInvalid('MARKET_LATEST required body is unavailable or pruning.')
    for row in evidence.values():
        c = contracts.get(row['source_id'])
        body = bodies.get(row['body_id'])
        parser = 'synthetic-v1' if c is LEGACY else (c.parser if c.parser in (
            'EID_EXACT_NAV_V1','EXACT_FUND_LIVE_CNY_NAV_V3','DIVIDEND_EID_DETAIL_NAV_V1','GOLD_EID_DETAIL_NAV_V1') else 'WU013-NAV-v1')
        if (c is None or body is None or row['content_hash'] != body['content_hash'] or row['size'] != body['size'] or
                row['size'] > c.spec.max_bytes or row['request_path'] not in c.spec.paths or
                row['mime_type'] not in c.spec.mime_types or row['parser_version'] != parser or
                row['as_of_date'] is None or date.fromisoformat(row['as_of_date']) > snapshot_time.astimezone(ZoneInfo(c.spec.timezone)).date()):
            raise RestoreInvalid('MARKET_LATEST evidence provenance differs.')
        if c is LEGACY and (row['id'], row['body_id'], row['size'], row['as_of_date']) != (
                LEGACY_EVIDENCE_ID, LEGACY_BODY, 40, '2026-10-28'):
            raise RestoreInvalid('MARKET_LATEST legacy raw binding differs.')
    for row in observations.values():
        c = contracts.get(row['source_id'])
        ev = evidence.get(row['evidence_id'])
        payload = json.loads(row['payload'])
        typed = from_payload(row['kind'], payload)
        if c is None:
            raise RestoreInvalid('MARKET_LATEST observation source missing.')
        typed.validate(snapshot_time.astimezone(ZoneInfo(c.spec.timezone)).date())
        if (c is None or ev is None or row['kind'] != 'nav' or row['retention_class'] != 'B' or
                row['schema_version'] != 1 or row['semantic_key'] != c.key or
                row['semantic_key'] != typed.semantic_key().serialize() or
                market_canonical(payload) != market_canonical(typed.payload()) or
                row['payload_hash'] != hashlib.sha256(market_canonical(payload).encode()).hexdigest() or
                row['source_id'] != ev['source_id'] or row['as_of_date'] != ev['as_of_date'] or
                row['as_of_date'] != typed.as_of_date.isoformat() or
                row['calendar_id'] != c.spec.calendar_id or row['source_timezone'] != c.spec.timezone or
                row['nav_revision'] < 0):
            raise RestoreInvalid('MARKET_LATEST NAV identity/date/hash differs.')
        if c is LEGACY and (row['id'], row['evidence_id'], row['as_of_date'], row['payload_hash']) != (
                LEGACY_OBSERVATION_ID, LEGACY_EVIDENCE_ID, '2026-10-28', LEGACY_PAYLOAD):
            raise RestoreInvalid('MARKET_LATEST legacy normalized binding differs.')
        if row['previous_identity'] is not None:
            previous = observations.get(row['previous_identity'])
            if previous is not None and (previous['source_id'], previous['semantic_key'], previous['as_of_date']) != (
                    row['source_id'], row['semantic_key'], row['as_of_date']):
                raise RestoreInvalid('MARKET_LATEST correction lineage differs.')
    for row in records(tables, 'market_evidenceparse'):
        obs = observations.get(row['observation_identity'])
        ev = evidence.get(row['evidence_id'])
        if obs is None or ev is None or (obs['source_id'], obs['as_of_date']) != (ev['source_id'], ev['as_of_date']):
            raise RestoreInvalid('MARKET_LATEST parse linkage differs.')
    parsed = {r['observation_identity'] for r in records(tables, 'market_evidenceparse')}
    if not set(observations).issubset(parsed):
        raise RestoreInvalid('MARKET_LATEST accepted observation has no parse evidence.')
    for row in records(tables, 'market_bodyreference'):
        obs, ev = observations.get(row['observation_id']), evidence.get(row['evidence_id'])
        if obs is None or ev is None or row['body_id'] != ev['body_id'] or (
                obs['source_id'], obs['as_of_date']) != (ev['source_id'], ev['as_of_date']):
            raise RestoreInvalid('MARKET_LATEST required reference linkage differs.')
    for row in records(tables, 'market_fundmetadatarevision'):
        c, admission, ev = contracts.get(row['source_id']), admissions.get(row['admission_id']), evidence.get(row['evidence_id'])
        if (c is None or c is LEGACY or admission is None or ev is None or admission['source_id'] != row['source_id'] or
                ev['source_id'] != row['source_id'] or row['code'] != c.code or
                (row['share_class'], row['currency'], row['retention_class']) != (c.share_class, c.currency, 'C') or
                json.loads(row['payload']) != c.metadata or row['payload_hash'] != hashlib.sha256(
                    market_canonical(c.metadata).encode()).hexdigest()):
            raise RestoreInvalid('MARKET_LATEST current metadata differs.')
    owners = {r['name'] for r in records(tables, 'market_protectionowner')}
    from pam.market.retention import Policy
    policies = set()
    for row in records(tables, 'market_retentionpolicy'):
        policy = Policy(**json.loads(row['payload'])).validate()
        if policy.version != row['version']:
            raise RestoreInvalid('MARKET_LATEST retention policy binding differs.')
        policies.add(row['version'])
    for row in records(tables, 'market_retentionpin'):
        if row['owner_id'] not in owners or row['policy_version'] not in policies or row['pin_class'] not in PIN_CLASSES:
            raise RestoreInvalid('MARKET_LATEST protection binding differs.')
        if not _owner_reference_supported(row['owner_id'], row['reference'], tables, personal_tables):
            raise RestoreInvalid('MARKET_LATEST unknown active protection owner/reference.')
        if row['target_kind'] == 'observation':
            if UUID(row['target_identity']).hex not in observations:
                raise RestoreInvalid('MARKET_LATEST protected observation missing.')
        elif row['target_kind'] == 'body':
            if row['target_identity'] not in bodies:
                raise RestoreInvalid('MARKET_LATEST protected body missing.')
        elif row['target_kind'] == 'window':
            scope = json.loads(row['scope'])
            source = UUID(row['target_identity']).hex
            if (source not in sources or set(scope) != {'semantic_key', 'start', 'end', 'calendar_id', 'required_complete'} or
                    scope['semantic_key'] != contracts[source].key or
                    date.fromisoformat(scope['start']) > date.fromisoformat(scope['end']) or
                    scope['calendar_id'] != contracts[source].spec.calendar_id or type(scope['required_complete']) is not bool):
                raise RestoreInvalid('MARKET_LATEST protected window differs.')
        else:
            raise RestoreInvalid('MARKET_LATEST unknown protection target.')
    if LEGACY_SOURCE_ID in sources:
        pins = records(tables, 'market_retentionpin')
        expected = {('observation', str(UUID(LEGACY_OBSERVATION_ID))), ('body', LEGACY_BODY)}
        actual = {(r['target_kind'], r['target_identity']) for r in pins
            if (r['owner_id'], r['reference'], r['pin_class']) == (
                'WU040_SYNTHETIC_ONLY', 'synthetic-preservation', 'EXPLICIT_HISTORICAL_EVIDENCE')}
        if not expected.issubset(actual):
            raise RestoreInvalid('MARKET_LATEST legacy fixture lacks original protection.')
    for row in records(tables, 'market_activescope'):
        if row['owner_id'] not in owners or row['source_id'] not in contracts or row['semantic_key'] != contracts[row['source_id']].key:
            raise RestoreInvalid('MARKET_LATEST active source scope differs.')
        if not _owner_reference_supported(row['owner_id'], row['reference'], tables, personal_tables):
            raise RestoreInvalid('MARKET_LATEST unknown active scope owner/reference.')
    parsed_evidence = {r['evidence_id'] for r in records(tables, 'market_evidenceparse')}
    for row in records(tables, 'market_sourcevalidationrecord'):
        ev = evidence.get(row['evidence_id']) if row['evidence_id'] else None
        if (row['source_id'] not in sources or row['validation_status'] != 'NOT_VALIDATED' or
                (row['evidence_id'] and (ev is None or ev['source_id'] != row['source_id'])) or
                (row['parse_success'] and (not row['access_success'] or ev is None or row['evidence_id'] not in parsed_evidence)) or
                (row['new_data_date'] is not None and (not row['parse_success'] or row['new_data_date'] != ev['as_of_date']))):
            raise RestoreInvalid('MARKET_LATEST validation audit differs.')


def date_vector(tables):
    sources = {r['id']: r for r in records(tables, 'market_marketsource')}
    groups = defaultdict(list)
    for row in records(tables, 'market_observation'):
        groups[(row['source_id'], row['semantic_key'])].append(row)
    vector = []
    for (source, key), values in sorted(groups.items()):
        for day in sorted({r['as_of_date'] for r in values}, reverse=True):
            same = [r for r in values if r['as_of_date'] == day]
            superseded = {r['previous_identity'] for r in same if r['previous_identity']}
            leaves = [r for r in same if r['id'] not in superseded]
            if not leaves:
                raise RestoreInvalid('MARKET_LATEST correction cycle.')
            if len({r['payload_hash'] for r in leaves}) == 1:
                vector.append(dict(source_id=source, source_identifier=sources[source]['identifier'],
                    semantic_key=key, date=day, status='LEGACY_PROTECTED_ONLY' if source == LEGACY_SOURCE_ID else 'ACCEPTED',
                    identities=sorted(r['id'] for r in leaves)))
                break
        else:
            vector.append(dict(source_id=source, source_identifier=sources[source]['identifier'],
                semantic_key=key, date=None, status='CONFLICT', identities=[]))
    return vector


def validate_body_provenance(tables, read_body, snapshot_at):
    """Reparse copied bytes with fixed trusted SOURCE01 parsers, without HTTP."""
    from pam.market.adapters.fund_nav import parse_nav
    sources = {r['id']: _source_contract(r) for r in records(tables, 'market_marketsource')}
    evidence = {r['id']: r for r in records(tables, 'market_rawmarketevidence')}
    observations = {r['id']: r for r in records(tables, 'market_observation')}
    parsed = {}
    cache = {}
    for identity, row in evidence.items():
        contract = sources[row['source_id']]
        if contract is LEGACY:
            continue  # Exact predeclared body/payload hash, never official NAV.
        key = (row['source_id'], row['body_id'])
        if key not in cache:
            fetched = datetime.fromisoformat(row['fetched_at'])
            if fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=timezone.utc)
            cutoff = min(datetime.fromisoformat(snapshot_at).astimezone(ZoneInfo(contract.spec.timezone)).date(),
                fetched.astimezone(ZoneInfo(contract.spec.timezone)).date())
            if contract.parser == 'EID_EXACT_NAV_V1':
                from pam.market.confirmed_funds import parse_confirmed_nav
                cache[key] = parse_confirmed_nav(contract, read_body(row['body_id']), observed_on=cutoff).nav
            elif contract.parser == 'EXACT_FUND_LIVE_CNY_NAV_V3':
                from pam.market.fund_live_nav import parse_live_nav
                cache[key] = parse_live_nav(contract, read_body(row['body_id']), observed_on=cutoff).nav
            elif contract.parser == 'GOLD_EID_DETAIL_NAV_V1':
                from pam.market.gold_nav import parse_nav as parse_gold_nav
                cache[key] = parse_gold_nav(contract, read_body(row['body_id']), observed_on=cutoff).nav
            elif contract.parser == 'DIVIDEND_EID_DETAIL_NAV_V1':
                from pam.market.dividend_live_nav import exact_navs
                cache[key] = exact_navs(contract.metadata['parent_code'], read_body(row['body_id']),
                                        observed_on=cutoff)[contract.code]
            else:
                cache[key] = parse_nav(contract, read_body(row['body_id']), observed_on=cutoff).nav
        nav = cache[key]
        if nav.as_of_date.isoformat() != row['as_of_date'] or nav.semantic_key().serialize() != contract.key:
            raise RestoreInvalid('MARKET_LATEST raw NAV source/date differs.')
        parsed[identity] = nav.payload()
    for row in observations.values():
        if row['source_id'] != LEGACY_SOURCE_ID and market_canonical(json.loads(row['payload'])) != market_canonical(parsed[row['evidence_id']]):
            raise RestoreInvalid('MARKET_LATEST normalized NAV differs from copied raw bytes.')
    for row in records(tables, 'market_evidenceparse'):
        observation = observations[row['observation_identity']]
        if observation['source_id'] != LEGACY_SOURCE_ID and market_canonical(json.loads(observation['payload'])) != market_canonical(parsed[row['evidence_id']]):
            raise RestoreInvalid('MARKET_LATEST deduplicated parse differs from copied raw bytes.')


def select_projection(database, snapshot_at, personal_tables):
    for suffix in UNSUPPORTED:
        if database.execute(f'SELECT 1 FROM "market_{suffix}" LIMIT 1').fetchone():
            raise RestoreInvalid('Nonempty unsupported MARKET_LATEST business dataset: ' + suffix)
    all_tables = read_tables(database)
    audit = read_tables(database, AUDIT_ONLY)
    state = read_tables(database, {'market_marketstate': STATE_COLUMNS})['market_marketstate']
    if len(state['rows']) != 1:
        raise RestoreInvalid('MARKET_LATEST singleton state missing.')
    source_state = dict(zip(STATE_COLUMNS, state['rows'][0], strict=True))
    if not source_state['integrity_ok'] or not source_state['migration_complete']:
        raise RestoreInvalid('MARKET_LATEST source integrity/migration is not verified.')
    rows = {t: records(all_tables, t) for t in TABLES}
    obs = {r['id']: r for r in rows['market_observation']}
    evidence = {r['id']: r for r in rows['market_rawmarketevidence']}
    # Validate every normalized row, even ones later omitted, against exact source
    # identities. Unknown high-frequency kinds/sources cannot hide in audit.
    source_by_id = {r['id']: r for r in rows['market_marketsource']}
    for row in obs.values():
        c = _source_contract(source_by_id[row['source_id']])
        if row['kind'] != 'nav' or row['semantic_key'] != c.key:
            raise RestoreInvalid('Unsupported active high-frequency MARKET_LATEST kind/key.')
        typed = from_payload(row['kind'], json.loads(row['payload']))
        typed.validate(datetime.fromisoformat(snapshot_at).astimezone(ZoneInfo(c.spec.timezone)).date())
        if (typed.as_of_date.isoformat() != row['as_of_date'] or typed.semantic_key().serialize() != row['semantic_key'] or
                hashlib.sha256(market_canonical(typed.payload()).encode()).hexdigest() != row['payload_hash']):
            raise RestoreInvalid('MARKET_LATEST source normalized data differs.')
    legacy_only = (set(obs) == {LEGACY_OBSERVATION_ID} and
        set(evidence) == {LEGACY_EVIDENCE_ID} and
        {r['content_hash'] for r in rows['market_rawbody']} == {LEGACY_BODY} and
        not rows['market_fundmetadatarevision'])
    if not source_state['protection_complete'] and not legacy_only:
        raise RestoreInvalid('MARKET_LATEST source protection coverage is unknown.')
    if any(r['availability'] == 'PRUNING' for r in rows['market_rawbody']):
        raise RestoreInvalid('MARKET_LATEST unreconciled source pruning blocks backup.')
    chosen, ev_ids, body_ids = set(), set(), set()
    reasons = defaultdict(set)
    groups = defaultdict(list)
    vector = []
    for row in obs.values():
        groups[(row['source_id'], row['semantic_key'])].append(row)
    for (source, key), values in sorted(groups.items()):
        for day in sorted({r['as_of_date'] for r in values}, reverse=True):
            same = [r for r in values if r['as_of_date'] == day]
            superseded = {r['previous_identity'] for r in same if r['previous_identity']}
            leaves = [r for r in same if r['id'] not in superseded]
            if not leaves:
                raise RestoreInvalid('MARKET_LATEST correction cycle.')
            if len({r['payload_hash'] for r in leaves}) == 1:
                chosen.update(r['id'] for r in same)
                vector.append(dict(source_id=source, source_identifier=source_by_id[source]['identifier'],
                    semantic_key=key, date=day, status='LEGACY_PROTECTED_ONLY' if source == LEGACY_SOURCE_ID else 'ACCEPTED',
                    identities=sorted(r['id'] for r in leaves)))
                if source == LEGACY_SOURCE_ID:
                    for r in same: reasons[r['id']].add('PREDECLARED_WU040_LEGACY_FIXTURE')
                break
            for r in same:
                chosen.add(r['id'])
                reasons[r['id']].add('UNRESOLVED_CONFLICT')
        else:
            vector.append(dict(source_id=source, source_identifier=source_by_id[source]['identifier'],
                semantic_key=key, date=None, status='CONFLICT', identities=[]))
    released = {r[0] for r in audit['market_pinrelease']['rows']}
    pins = [r for r in rows['market_retentionpin'] if r['group'] not in released]
    for pin in pins:
        if pin['target_kind'] == 'observation':
            identity = UUID(pin['target_identity']).hex
            if identity not in obs:
                raise RestoreInvalid('MARKET_LATEST active pin target missing.')
            chosen.add(identity)
            reasons[identity].add(pin['pin_class'])
            reasons[identity].add('UNRELEASED_OWNER_PRESERVED')
        elif pin['target_kind'] == 'body':
            body_ids.add(pin['target_identity'])
        elif pin['target_kind'] == 'window':
            scope = json.loads(pin['scope'])
            source = UUID(pin['target_identity']).hex
            for row in obs.values():
                if row['source_id'] == source and row['semantic_key'] == scope['semantic_key'] and scope['start'] <= row['as_of_date'] <= scope['end']:
                    chosen.add(row['id'])
                    reasons[row['id']].add(pin['pin_class'])
        else:
            raise RestoreInvalid('MARKET_LATEST unknown protection target.')
    for row in rows['market_bodyreference']:
        chosen.add(row['observation_id'])
        body_ids.add(row['body_id'])
        ev_ids.add(row['evidence_id'])
        reasons[row['observation_id']].add('BODY_REFERENCE')
    # Current fund identity is immutable by admitted contract. Keep the latest
    # revision per exact source/code/share/currency plus its real raw dependency.
    metadata = {}
    for row in rows['market_fundmetadatarevision']:
        key = tuple(row[k] for k in ('source_id', 'code', 'share_class', 'currency'))
        if key not in metadata or (row['created_at'], row['id']) > (metadata[key]['created_at'], metadata[key]['id']):
            metadata[key] = row
    ev_ids.update(r['evidence_id'] for r in metadata.values())
    # Shared raw bodies and same-date correction dependencies are fixed-point
    # closed. A selected/required body cannot silently lose its other observations.
    while True:
        before = (len(chosen), len(ev_ids), len(body_ids))
        ev_ids.update(obs[i]['evidence_id'] for i in chosen)
        body_ids.update(evidence[i]['body_id'] for i in ev_ids)
        ev_ids.update(r['id'] for r in evidence.values() if r['body_id'] in body_ids)
        for row in obs.values():
            if row['evidence_id'] in ev_ids and row['id'] not in chosen:
                chosen.add(row['id'])
                reasons[row['id']].add('SHARED_BODY_OR_LOW_FREQUENCY_CLOSURE')
        if before == (len(chosen), len(ev_ids), len(body_ids)):
            break
    source_ids = {evidence[i]['source_id'] for i in ev_ids}
    source_ids.update(r['source_id'] for r in rows['market_activescope'])
    # An admitted source may have no first disclosure yet; source identity still
    # belongs to the current low-frequency closure, without inventing NAV dates.
    source_ids.update(r['source_id'] for r in rows['market_sourceadmission'])
    selected = {}
    for table, values in rows.items():
        if table == 'market_observation': values = [r for r in values if r['id'] in chosen]
        elif table == 'market_rawmarketevidence': values = [r for r in values if r['id'] in ev_ids]
        elif table == 'market_rawbody': values = [r for r in values if r['content_hash'] in body_ids]
        elif table == 'market_evidenceparse': values = [r for r in values if r['evidence_id'] in ev_ids and r['observation_identity'] in chosen]
        elif table == 'market_sourcevalidationrecord': values = [r for r in values if r['evidence_id'] in ev_ids]
        elif table == 'market_retentionpin': values = pins
        elif table == 'market_fundmetadatarevision': values = list(metadata.values())
        elif table == 'market_marketsource': values = [r for r in values if r['id'] in source_ids]
        elif table == 'market_sourceadmission': values = [r for r in values if r['source_id'] in source_ids]
        selected[table] = dict(columns=list(TABLES[table]), rows=sorted(
            [[r[c] for c in TABLES[table]] for r in values], key=personal.canonical))
    validate_semantics(selected, snapshot_at, personal_tables)
    projection = dict(mode='LATEST_ACCEPTED_NAV_WITH_EXPLICIT_PROTECTION_V1',
        source_counts={t: len(v['rows']) for t, v in all_tables.items()},
        omitted_counts={t: len(all_tables[t]['rows']) - len(selected[t]['rows']) for t in TABLES},
        source_table_hashes=personal.table_hashes(all_tables),
        audit_only={t: dict(count=len(v['rows']), sha256=personal.digest(v)) for t, v in audit.items()},
        source_state=dict(zip(STATE_COLUMNS, state['rows'][0], strict=True)),
        unsupported_datasets='REQUIRED_EMPTY', operational_state='NOT_IMPORTED_DISABLED_TRUSTED_DEFAULTS')
    exceptions = [dict(identity=i, reason=reason) for i in sorted(reasons) for reason in sorted(reasons[i])]
    exceptions += [dict(identity=p['target_identity'], reason=p['pin_class']) for p in pins if p['target_kind'] != 'observation']
    exceptions += [dict(identity=r['evidence_id'], reason='CURRENT_LOW_FREQUENCY_CLOSURE') for r in metadata.values()]
    return selected, date_vector(selected), sorted(exceptions, key=personal.canonical), projection
