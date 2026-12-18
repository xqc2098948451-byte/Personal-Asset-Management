"""Closed current-source projection. Archive values never choose SQL names.

Operational refresh state and unfinished write intents are not imported. Pure
archive validation only uses model clean methods with no ORM queries and fully
resolved archive-local relation caches.

SOURCE05 physical-availability/ordinary quote fallback pins are not a formal
history archive. Their runtime originals remain untouched. This projection
copies such pins/intents only for current quotes, latest verified reports and
true personal/formal protection closure; omitted rows retain count/hash audit.
"""
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from types import SimpleNamespace
from uuid import UUID

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db.models import JSONField, DateField, DateTimeField

from pam.market.contracts import canonical
from pam.market.models import PIN_CLASSES
from . import split_contract as personal, split_market_contract as legacy
from .bundle import iter_records, DependencyGraph, insert_row, market_import_rows
from .restore import RestoreInvalid

SCHEMA_VERSION = 2
SOURCE_SCOPE = 'ALL_CONFIRMED_CURRENT_WITH_EXPLICIT_PROTECTION'
PROJECTION_MODE = 'CURRENT_CONFIRMED_SOURCES_WITH_EXPLICIT_PROTECTION_V2'
MAX_MARKET_BYTES = legacy.MAX_MARKET_BYTES
MAX_BODY_BYTES = legacy.MAX_BODY_BYTES
MAX_BODIES_BYTES = legacy.MAX_BODIES_BYTES
MAX_PACKAGE_BYTES = legacy.MAX_PACKAGE_BYTES
MAX_PRIVATE_BYTES = legacy.MAX_PRIVATE_BYTES
STATE_COLUMNS = legacy.STATE_COLUMNS
TABLES = {**legacy.TABLES,
'market_funddisclosure': tuple('id source_id evidence_id catalog_evidence_id kind parent_code document_id source_date payload payload_hash observed_at'.split()),
'market_yieldbenchmarksnapshot': tuple('id business_date payload payload_hash captured_at'.split()),
'market_dailyreferencesnapshot': tuple('id feed_key business_date payload payload_hash captured_at'.split()),
'market_intradayreferencesnapshot': tuple('id feed_key payload payload_hash captured_at'.split()),
'market_fundfeesnapshot': tuple('id code payload payload_hash captured_at'.split()),
'market_bondmetricsnapshot': tuple('id quote_id reference_id input_key payload payload_hash computed_at'.split()),
'market_bondreferencesnapshot': tuple('id source_id evidence_id code payload payload_hash observed_at'.split()),
'market_pinrelease': tuple('group owner_id reason released_at'.split()),
'market_rawbodywriteintent': tuple('id source_id profile_id profile_version validator_binding http_method host path request_sha256 request_context response_sha256 expected_size mime_type captured_at prepared_at state published_evidence_id reconciliation_reason'.split()),
'market_bondsourceadmission': tuple('id source_id contract_hash review_sha256 reviewed_candidate status'.split()),
'market_bondinstrumentrevision': tuple('id source_id admission_id evidence_id code document_date payload payload_hash retention_class created_at'.split()),
'market_bondrevisionevidence': tuple('id evidence_id revision_id'.split()),
'market_bondenrichmentrequest': tuple('id code origin reference quote_identities created_at'.split()),
'market_bondcollectionfailure': tuple('id source_id evidence_id code reason recorded_at'.split()),
'market_funduniversesnapshot': tuple('id snapshot_version manifest_hash manifest assessment_cutoff publication_version_date publication_version_date_semantics source_version acceptance official_dates coverage coverage_state created_at'.split()),
'market_funduniversemember': tuple('id snapshot_id share_code parent_code share_class currency target_index business_state availability_evidence_basis direct_sales_evidence_basis policy_id policy_version policy_effective_date payload payload_hash'.split()),
'market_funduniverseartifact': tuple('id snapshot_id body_id path provenance_kind retention_date provenance_json'.split()),
'market_funduniversepublication': tuple('id snapshot_id previous_snapshot_id created_at'.split()),
'market_funduniversecurrent': tuple('id publication_id previous_snapshot_id'.split()),
'market_funduniversevalidationwindow': tuple('id review_sha256 opened_at'.split()),
'market_funduniversevalidationclosure': tuple('id window_id reason authorization_reference closed_at'.split()),
'market_purchaseconstraintobservation': tuple('id upstream_snapshot_id snapshot_version manifest_hash source_id semantic_key share_code share_class currency channel constraint_scope status limit_text limit_unit effective_date source_date source_url fetched_at checked_at evidence_hash parser_version revision validation_status retention_class payload body_id created_at'.split()),
'market_purchaseconstraintartifact': tuple('id snapshot_version manifest_hash body_id path provenance_kind retention_date provenance_json'.split()),
'market_purchaseconstraintvalidationwindow': tuple('id snapshot_version manifest_hash opened_at'.split()),
'market_purchaseconstraintvalidationclosure': tuple('id window_id reason authorization_reference closed_at'.split()),
'market_bondquotesnapshot': tuple('id source_id raw_evidence_id validator_binding request_context_date quote_date date_binding manifest snapshot_hash created_at'.split()),
'market_bondquoteside': tuple('id snapshot_id instrument_code bond_name source_bond_type category side price_basis currency face_unit price coupon remaining_maturity original_tenor raw_quote_time quote_timestamp maturity_date maturity_revision_id ytm_value ytm_origin ytm_status ytm_reason field_provenance'.split()),
'market_bondquotepublication': tuple('id snapshot_id created_at'.split()),
'market_bondquotecurrent': tuple('id source_id instrument_code side price_basis currency face_unit quote_id previous_quote_id'.split()),
}
PRODUCT_SUMMARY_TABLES = {
'market_fundproductsummaryattempt': tuple('id code local_date claimed_at slot_at'.split()),
'market_fundproductsummaryevidence': tuple('id attempt_id kind request_url body_id mime_type captured_at'.split()),
'market_fundproductsummarysnapshot': tuple('id code payload payload_hash document_id observed_at'.split()),
'market_fundproductsummaryresult': tuple('id attempt_id status reason completed_at snapshot_id'.split()),
}
TABLES.update(PRODUCT_SUMMARY_TABLES)
from .fund_returns import TABLES as FUND_RETURN_TABLES
TABLES.update(FUND_RETURN_TABLES)
from .dividend_returns import TABLES as DIVIDEND_RETURN_TABLES
TABLES.update(DIVIDEND_RETURN_TABLES)
from .dividend_data import TABLES as DIVIDEND_DATA_TABLES
TABLES.update(DIVIDEND_DATA_TABLES)
from .calendar_data import TABLES as CALENDAR_TABLES
TABLES.update(CALENDAR_TABLES)
from .fund_portfolios import TABLES as PORTFOLIO_TABLES
TABLES.update(PORTFOLIO_TABLES)
from .gold_data import TABLES as GOLD_DATA_TABLES
TABLES.update(GOLD_DATA_TABLES)

YIELD_RUNTIME_AUDIT = {
'market_yieldcollectionattempt': tuple('id local_date claimed_at source_key request_budget'.split()),
'market_yieldwirereceipt': tuple('id attempt_id sequence request_url claimed_at'.split()),
'market_yieldcollectionresult': tuple('id attempt_id status reason request_count snapshot_id completed_at'.split()),
}
AUDIT_ONLY = {**legacy.AUDIT_ONLY, **YIELD_RUNTIME_AUDIT,
'market_dailyreferenceattempt': tuple('id feed_key local_date sequence host request_url requested_date claimed_at initial'.split()),
'market_dailyreferenceresult': tuple('id attempt_id status reason completed_at retry_at snapshot_id'.split()),
'market_intradayreferenceattempt': tuple('id feed_key slot_at claimed_at token host request_url'.split()),
'market_intradayreferenceresult': tuple('id attempt_id status reason completed_at retry_at snapshot_id'.split()),
'market_fundfeeattempt': tuple('id code local_date sequence host request_url claimed_at initial'.split()),
'market_fundfeeresult': tuple('id attempt_id status reason completed_at retry_at snapshot_id'.split()),
'market_bondquoterefreshstate': tuple('source_id snapshot_id raw_evidence_id request_context_date outcome attempted_at'.split()),
}
UNSUPPORTED = ('bondquoterefreshstate',)


OPTIONAL_TABLES = ('market_bondreferencesnapshot','market_bondmetricsnapshot','market_funddisclosure','market_yieldbenchmarksnapshot','market_dailyreferencesnapshot','market_fundfeesnapshot','market_intradayreferencesnapshot',*PRODUCT_SUMMARY_TABLES,*FUND_RETURN_TABLES,*DIVIDEND_RETURN_TABLES,*DIVIDEND_DATA_TABLES,*CALENDAR_TABLES,*PORTFOLIO_TABLES,*GOLD_DATA_TABLES)


def records(tables, table):
    if table in OPTIONAL_TABLES and table not in tables:return []
    return list(iter_records(tables[table]))


def read_tables(database, allowlist=TABLES):
    attempt='market_fundproductsummaryattempt'
    if attempt in allowlist:
        columns=personal.table_columns_in(database,attempt)
        if columns==set(TABLES[attempt])-{'slot_at'}:
            allowlist={**allowlist,attempt:tuple(c for c in TABLES[attempt]if c!='slot_at')}
    for table in (*OPTIONAL_TABLES, *YIELD_RUNTIME_AUDIT, 'market_dailyreferenceattempt', 'market_dailyreferenceresult','market_fundfeeattempt','market_fundfeeresult','market_intradayreferenceattempt','market_intradayreferenceresult'):
        if table in allowlist and not personal.table_columns_in(database,table):
            allowlist={k:v for k,v in allowlist.items()if k!=table}
    return legacy.read_tables(database, allowlist)


_SCHEMA_PREFIXES = (
    (tuple(PORTFOLIO_TABLES), tuple(GOLD_DATA_TABLES), 'fund-portfolio'),
    (tuple(GOLD_DATA_TABLES), tuple(CALENDAR_TABLES), 'gold'),
    (tuple(CALENDAR_TABLES), tuple(DIVIDEND_DATA_TABLES), 'calendar'),
    (tuple(DIVIDEND_DATA_TABLES), tuple(DIVIDEND_RETURN_TABLES), 'dividend-data'),
    (tuple(DIVIDEND_RETURN_TABLES), tuple(FUND_RETURN_TABLES), 'dividend-return'),
    (tuple(FUND_RETURN_TABLES), tuple(PRODUCT_SUMMARY_TABLES), 'fund-return'),
    (tuple(PRODUCT_SUMMARY_TABLES), ('market_intradayreferencesnapshot',), 'product-summary'),
    (('market_intradayreferencesnapshot',), ('market_fundfeesnapshot',), 'intraday'),
    (('market_fundfeesnapshot',), ('market_dailyreferencesnapshot',), 'fund fee'),
    (('market_dailyreferencesnapshot',), ('market_yieldbenchmarksnapshot',), 'daily reference'),
    (('market_yieldbenchmarksnapshot',), ('market_funddisclosure',), 'yield bundle'),
    (('market_funddisclosure',), ('market_bondmetricsnapshot',), 'fund disclosure'),
    (('market_bondmetricsnapshot',), ('market_bondreferencesnapshot',), 'derived'),
)
_SCHEMA_GRAPH = DependencyGraph({
    group: (prerequisite,) for group, prerequisite, _ in _SCHEMA_PREFIXES
} | {('market_bondreferencesnapshot',): ()})
_SCHEMA_ERRORS = {
    group: f'MARKET_LATEST impossible {label} schema prefix.' for group, _, label in _SCHEMA_PREFIXES
}


def validate_tables(tables):
    allowlist={k:v for k,v in TABLES.items()if k in tables or k not in OPTIONAL_TABLES}
    attempt='market_fundproductsummaryattempt'
    if attempt in tables and tables[attempt]['columns']==list(TABLES[attempt][:-1]):
        allowlist={**allowlist,attempt:TABLES[attempt][:-1]}
    # A legacy import into a migrated, empty target can carry the four
    # empty destination tables. Nonempty facts always require their prefix.
    schema = tables.keys()
    if (PORTFOLIO_TABLES.keys() <= schema and not GOLD_DATA_TABLES.keys() & schema
            and all(tables[name]['rows'] == [] for name in PORTFOLIO_TABLES)):
        schema = schema - PORTFOLIO_TABLES.keys()
    _SCHEMA_GRAPH.require_closed(schema, partial=(tuple(GOLD_DATA_TABLES),), errors=_SCHEMA_ERRORS)
    legacy.validate_tables(tables, allowlist=allowlist)


def _models():
    return {m._meta.db_table: m for m in apps.get_app_config('market').get_models() if m._meta.db_table in TABLES}


def _objects(tables, *, subset=None):
    """Missing archive FK values must never fall through to a live ORM lookup."""
    result = {}
    raw_index = {}
    for table, model in _models().items():
        if subset is not None and table not in subset:
            continue
        result[table] = {}
        raw_index[table] = {}
        for row in records(tables, table):
            values = {}
            for field in model._meta.local_fields:
                value = row.get(field.column) if table=='market_fundproductsummaryattempt' and field.column=='slot_at' else row[field.column]
                target = field.target_field if field.is_relation else field
                if value is not None:
                    if isinstance(target, JSONField): value = json.loads(value)
                    elif isinstance(target, DateTimeField):
                        value = datetime.fromisoformat(value)
                        if value.tzinfo is None: value = value.replace(tzinfo=timezone.utc)
                    elif isinstance(target, DateField): value = date.fromisoformat(value)
                    else: value = target.to_python(value)
                values[field.attname] = value
            identity = row[TABLES[table][0]]
            result[table][identity] = model(**values)
            raw_index[table][identity] = row
    for table, model in _models().items():
        for identity, obj in result[table].items():
            raw = raw_index[table][identity]
            for field in model._meta.local_fields:
                if not field.is_relation or raw[field.column] is None: continue
                parent = field.remote_field.model._meta.db_table
                other = result.get(parent, {}).get(raw[field.column])
                if other is None: raise RestoreInvalid('MARKET_LATEST closed foreign key is missing.')
                field.set_cached_value(obj, other)
    return result


NEW_OWNERS = frozenset(('fund-portfolio-disclosures','wu014-fund-universe','wu016-purchase-constraints','WU017_BOND_QUOTE',
    'SOURCE05_SOURCE_VALIDATION','bond-contract-current','bond-contract-validation','bond-contract-history','bond-reference-current','fund-live-disclosures','EID_PRODUCT_SUMMARY_HISTORY','FUND_RETURN_HISTORY','OFFICIAL_CALENDAR_HISTORY'))


def _table(table, rows):
    return dict(columns=list(TABLES[table]), rows=sorted([[r[c] for c in TABLES[table]] for r in rows],key=personal.canonical))


def _nav_tables(tables):
    source_ids = {r['source_id'] for r in records(tables, 'market_observation')}
    source_ids.update(r['id'] for r in records(tables,'market_marketsource') if r['identifier'].startswith(
        ('eid-nav-','official-live-nav-','official-dividend-nav-','official-gold-nav-')))
    source_ids.update(r['source_id'] for r in records(tables, 'market_sourceadmission'))
    source_ids.update(r['source_id'] for r in records(tables, 'market_activescope'))
    # EID capture receipts deliberately have no accepted business date. A
    # successful parse has a second typed evidence identity sharing the body.
    evidence = {r['id'] for r in records(tables,'market_rawmarketevidence')
        if r['source_id'] in source_ids and r['as_of_date'] is not None}
    bodies = {r['body_id'] for r in records(tables,'market_rawmarketevidence') if r['id'] in evidence}
    selected = {}
    for table in legacy.TABLES:
        values = records(tables, table)
        if table == 'market_marketsource': values = [r for r in values if r['id'] in source_ids]
        elif table == 'market_rawmarketevidence': values = [r for r in values if r['id'] in evidence]
        elif table == 'market_rawbody': values = [r for r in values if r['content_hash'] in bodies]
        elif table == 'market_sourcevalidationrecord': values = [r for r in values if r['source_id'] in source_ids
            and (r['evidence_id'] is None or r['evidence_id'] in evidence)]
        elif table == 'market_retentionpin': values = [r for r in values if r['owner_id'] not in NEW_OWNERS
            and not (r['target_kind']=='body' and r['target_identity'] not in bodies)]
        selected[table] = _table(table, values)
    return selected


def _owner_supported(owner, reference, tables, personal_tables, nav_tables):
    def has(table, field, value): return any(r[field] == value for r in records(tables,table))
    if owner == 'fund-portfolio-disclosures':
        return has('market_rawmarketevidence', 'id', UUID(reference).hex)
    if owner not in NEW_OWNERS:
        return legacy._owner_reference_supported(owner,reference,nav_tables,personal_tables)
    if owner=='wu014-fund-universe':
        kind, sep, identity = reference.partition(':')
        if not sep: return False
        if kind=='WU014_CURRENT': return has('market_funduniversesnapshot','id',UUID(identity).hex)
        if kind=='WU014_VALIDATION':
            identity=UUID(identity).hex
            return has('market_funduniversevalidationwindow','id',identity) and not has('market_funduniversevalidationclosure','window_id',identity)
    elif owner=='wu016-purchase-constraints':
        kind,sep,value=reference.partition(':')
        if kind=='WU016_CURRENT': return has('market_purchaseconstraintobservation','snapshot_version',value)
        if kind=='WU016_REVISION': return has('market_purchaseconstraintobservation','revision',value)
        if kind=='WU016_VALIDATION':
            identity=UUID(value).hex
            return has('market_purchaseconstraintvalidationwindow','id',identity) and not has('market_purchaseconstraintvalidationclosure','window_id',identity)
    elif owner=='WU017_BOND_QUOTE': return has('market_bondquotepublication','snapshot_id',UUID(reference).hex)
    elif owner in ('bond-contract-current','bond-contract-history'):
        return has('market_bondinstrumentrevision','id',UUID(reference).hex)
    elif owner=='bond-contract-validation': return reference=='SOURCE06_WU018_IMPLEMENTATION_RC_WINDOW'
    elif owner=='bond-reference-current': return has('market_bondreferencesnapshot','id',UUID(reference).hex)
    elif owner=='fund-live-disclosures': return has('market_funddisclosure','id',UUID(reference).hex)
    elif owner=='EID_PRODUCT_SUMMARY_HISTORY':
        kind,sep,identity=reference.partition(':')
        try: return kind=='EID_SUMMARY' and bool(sep) and has('market_fundproductsummaryevidence','id',UUID(identity).hex)
        except (ValueError,TypeError): return False
    elif owner=='FUND_RETURN_HISTORY':
        kind,sep,identity=reference.partition(':')
        try:return kind=='FUND_RETURN' and bool(sep) and has('market_fundreturnevidence','id',UUID(identity).hex)
        except (ValueError,TypeError):return False
    elif owner=='OFFICIAL_CALENDAR_HISTORY':
        kind,sep,identity=reference.partition(':')
        try:return kind=='CALENDAR_DOCUMENT' and bool(sep) and has('market_calendardocument','id',UUID(identity).hex)
        except (ValueError,TypeError):return False
    elif owner=='SOURCE05_SOURCE_VALIDATION':
        for row in records(tables,'market_rawbodywriteintent'):
            if row['state']!='PUBLISHED' or row['published_evidence_id'] is None: continue
            if reference==':'.join(('SOURCE05',row['profile_id'],row['profile_version'],row['validator_binding'],row['id'],row['published_evidence_id'])):
                return True
    return False


def _validate_quotes(objects):
    from pam.market.bond_quote_store import _side_payload
    from pam.market.bond_quotes import DateBindingEvidence, PRODUCER, BEIJING, exact_number, CATEGORIES, source_binding
    used_queries = {}
    for snapshot in objects['market_bondquotesnapshot'].values():
        ev=snapshot.raw_evidence
        expected_binding = source_binding(ev.source.identifier)
        intents=[i for i in objects['market_rawbodywriteintent'].values() if i.published_evidence_id==ev.pk]
        if len(intents)!=1 or intents[0].request_context!={'quotationDate':snapshot.request_context_date.isoformat()}:
            raise ValueError('Quote request day differs from completed intent')
        binding=dict(snapshot.date_binding)
        for field in ('request_context_date','ui_title_date'): binding[field]=date.fromisoformat(binding[field])
        binding['raw_evidence_id']=UUID(binding['raw_evidence_id'])
        candidate=SimpleNamespace(raw_evidence_id=ev.pk,raw_sha256=ev.content_hash,request_context_date=snapshot.request_context_date.isoformat())
        day=DateBindingEvidence(**binding).validate(candidate,snapshot.created_at.astimezone(BEIJING).date())
        query=binding['query_identity']
        if query in used_queries and used_queries[query]!=ev.pk: raise ValueError('Quote query reused')
        used_queries[query]=ev.pk
        manifest=snapshot.manifest
        if (snapshot.source_id!=ev.source_id or (ev.source.identifier,ev.source.version,snapshot.validator_binding)!=expected_binding
            or snapshot.quote_date!=day or day>ev.fetched_at.astimezone(BEIJING).date()
            or sha256(canonical(manifest).encode()).hexdigest()!=snapshot.snapshot_hash or manifest['producer']!=PRODUCER
            or manifest['source_binding']!=list(expected_binding) or manifest['date_binding']!=snapshot.date_binding
            or manifest['raw_evidence_id']!=str(ev.pk) or manifest['raw_sha256']!=ev.content_hash
            or manifest['quote_date']!=day.isoformat()): raise ValueError('Quote binding differs')
        sides=[r for r in objects['market_bondquoteside'].values() if r.snapshot_id==snapshot.pk]
        if not sides or sorted([_side_payload(r) for r in sides],key=canonical)!=sorted(manifest['sides'],key=canonical):
            raise ValueError('Quote publication incomplete')
        for side in sides:
            if ((side.price_basis,side.currency,side.face_unit)!=('DIRTY','CNY',100)
                or side.side not in ('CLIENT_BUY','CLIENT_SELL') or CATEGORIES.get(side.source_bond_type)!=side.category
                or exact_number(side.price,positive=True)!=side.price or exact_number(side.coupon)!=side.coupon
                or (side.ytm_origin,side.ytm_status,side.ytm_value,side.ytm_reason)!=('SYSTEM_CALCULATED','NOT_EVALUATED',None,'CURRENT_CONVENTIONS_UNPROVEN')):
                raise ValueError('Quote side differs')
            if side.maturity_revision_id:
                revision=side.maturity_revision
                if (revision.code!=side.instrument_code or revision.document_date>day or revision.payload['category']!=side.category
                    or revision.payload['fields']['兑付日']['value']!=side.maturity_date.isoformat()): raise ValueError('Quote maturity differs')
            elif side.maturity_date is not None: raise ValueError('Quote maturity link missing')
    published={p.snapshot_id for p in objects['market_bondquotepublication'].values()}
    for current in objects['market_bondquotecurrent'].values():
        q=current.quote
        if (q.snapshot_id not in published or current.source_id!=q.snapshot.source_id or any(getattr(current,k)!=getattr(q,k)
            for k in ('instrument_code','side','price_basis','currency','face_unit'))): raise ValueError('Quote current identity differs')


def validate_semantics(tables, snapshot_at, personal_tables=None):
    try:
        validate_tables(tables)
        cutoff=datetime.fromisoformat(snapshot_at)
        if cutoff.tzinfo is None: raise ValueError('Snapshot time lacks timezone')
        objects=_objects(tables)
        nav_tables = _nav_tables(tables)
        legacy.validate_semantics(nav_tables,snapshot_at,personal_tables)
        from pam.market.registry import source05_raw_evidence_spec
        from pam.market.official_profiles import QUOTE_SOURCE_PROFILES, QUOTE_SOURCE_VERSION
        from pam.market.bond_conventions import DOCUMENTS
        from pam.market.fund_disclosure_store import MONITOR_SOURCE_PREFIX
        nav_sources={r['id'] for r in records(nav_tables,'market_marketsource')}
        for source in objects['market_marketsource'].values():
            if source.pk.hex in nav_sources: continue
            if source.identifier.startswith('fund-portfolio-'):
                from pam.market.fund_portfolio_store import validate_source
                validate_source(source)
            elif source.identifier.startswith(MONITOR_SOURCE_PREFIX):
                from pam.market.purchase_monitor_store import validate_source
                validate_source(source)
            elif source.identifier.startswith('eid-live-'):
                from pam.market.fund_disclosure_store import live_spec,spec_dict
                kind=source.identifier[len('eid-live-'):-7].upper();parent=source.identifier[-6:]
                if source.spec!=spec_dict(live_spec(kind,parent)) or source.validation_status!='NOT_VALIDATED':
                    raise ValueError('Unreviewed current fund disclosure source')
            elif source.identifier in QUOTE_SOURCE_PROFILES:
                if (source.spec,source.version,source.validation_status)!=(
                        source05_raw_evidence_spec(source_id=source.identifier),QUOTE_SOURCE_VERSION,'NOT_VALIDATED'):
                    raise ValueError('Unreviewed SOURCE05 source')
            elif source.identifier.startswith(('eid-detail-','eid-fc-')):
                from pam.market.confirmed_funds import catalog, _eid_spec
                from pam.market.eid_transport import DETAIL_PATH, FC_PATH
                prefix='eid-detail-' if source.identifier.startswith('eid-detail-') else 'eid-fc-'
                code=source.identifier.removeprefix(prefix)
                if code not in catalog()['parents']: raise ValueError('Unknown EID parent')
                expected=asdict(_eid_spec(source.identifier,DETAIL_PATH if prefix=='eid-detail-' else FC_PATH))
                expected['paths']=list(expected['paths']);expected['mime_types']=list(expected['mime_types'])
                if (source.spec,source.version,source.validation_status)!=(expected,expected['version'],'NOT_VALIDATED'):
                    raise ValueError('Unreviewed EID source')
            elif source.identifier.startswith('chinabond-reference-'):
                from pam.market.bond_reference import reference_spec
                if (source.spec,source.version,source.validation_status)!=(reference_spec(source.identifier.removeprefix('chinabond-reference-')),'1','NOT_VALIDATED'):
                    raise ValueError('Unreviewed observed bond reference source')
            else:
                contract=DOCUMENTS[source.identifier]
                spec=asdict(contract.spec);spec['paths']=list(spec['paths']);spec['mime_types']=list(spec['mime_types'])
                if (source.spec,source.version,source.validation_status)!=(spec,contract.spec.version,'NOT_VALIDATED'):
                    raise ValueError('Unreviewed bond source')
        for evidence in objects['market_rawmarketevidence'].values():
            if evidence.source.identifier.startswith(MONITOR_SOURCE_PREFIX):
                from pam.market.purchase_monitor_store import validate_raw_evidence
                validate_raw_evidence(evidence)
            if evidence.source.identifier.startswith('eid-live-') and (evidence.parser_version!='FUND_LIVE_CNY_V3' or evidence.as_of_date is not None):
                raise ValueError('Current fund raw parser/date differs')
            if evidence.source.identifier.startswith(('eid-detail-','eid-fc-')) and (
                evidence.parser_version!='ALL-CONFIRMED-EID-v1' or evidence.as_of_date is not None):
                raise ValueError('EID check provenance differs')
            if evidence.source.identifier.startswith('eid-nav-') and evidence.parser_version!='EID_EXACT_NAV_V1':
                raise ValueError('EID NAV capture parser differs')
            if (evidence.source.identifier.startswith('official-dividend-nav-')
                    and evidence.parser_version!='DIVIDEND_EID_DETAIL_NAV_V1'):
                raise ValueError('Dividend NAV capture parser differs')
            if evidence.source.identifier.startswith('official-gold-nav-') and evidence.parser_version!='GOLD_EID_DETAIL_NAV_V1':
                raise ValueError('Gold NAV capture parser differs')
        for body in objects['market_rawbody'].values():
            if (not personal.SHA256.fullmatch(body.content_hash) or not 0<=body.size<=MAX_BODY_BYTES or body.availability!='PRESENT'
                or any(getattr(body,k) is not None for k in TABLES['market_rawbody'][3:])): raise ValueError('Required raw unavailable')
        # Each clean method here is archive-local, with no ORM query. Related
        # objects were resolved above; the archive cannot cause a live DB read.
        from .fund_returns import validate_objects as validate_returns, archive_policy_context
        from pam.market import fund_product_summary_store as summaries
        from pam.market.disclosure_reuse import canonical_document
        summary_evidence = objects['market_fundproductsummaryevidence']
        return_evidence = objects['market_fundreturnevidence']
        for pin in objects['market_retentionpin'].values():
            if pin.owner_id != summaries.OWNER or summaries.ORIGINAL_PIN_KEY not in pin.scope:
                continue
            original = return_evidence[UUID(pin.scope[summaries.ORIGINAL_PIN_KEY]).hex]
            local = summary_evidence[UUID(pin.reference.removeprefix('EID_SUMMARY:')).hex]
            if (local.kind != 'document' or local.body_id != original.body_id or pin.target_identity != local.body_id
                    or canonical_document(local.request_url) != canonical_document(original.request_url)
                    or original.captured_at > local.captured_at):
                raise ValueError('Shared product summary original differs')
        with (archive_policy_context(personal_tables,cutoff),
              summaries.archive_document_origins(return_evidence.values())):
            validate_returns(objects,cutoff)
            # Summary evidence, snapshots and results also revalidate their
            # fund-fees attempt; every related clean must share archive policy.
            for table in ('market_fundproductsummaryattempt', 'market_fundproductsummaryevidence'):
                for obj in objects[table].values():obj.clean()
            archive_evidence = objects['market_fundproductsummaryevidence'].values()
            for snapshot in objects['market_fundproductsummarysnapshot'].values():
                summaries.validate_snapshot(snapshot, archive_evidence=archive_evidence)
            for result in objects['market_fundproductsummaryresult'].values():
                summaries.validate_result(result, archive_evidence=archive_evidence)
        from .dividend_returns import validate_objects as validate_dividend_returns
        validate_dividend_returns(objects,cutoff)
        from .dividend_data import validate_objects as validate_dividend_data
        validate_dividend_data(objects,cutoff)
        from .gold_data import validate_objects as validate_gold_data
        validate_gold_data(objects,cutoff)
        from .fund_portfolios import validate_objects as validate_portfolios
        validate_portfolios(objects, cutoff)
        from .calendar_data import validate_objects as validate_calendars
        validate_calendars(objects,cutoff)
        from pam.market.calendar_runtime import archive_context
        with archive_context(objects):
            for obj in objects['market_intradayreferencesnapshot'].values():obj.clean()
        for table in ('market_rawmarketevidence','market_bondsourceadmission','market_bondinstrumentrevision',
            'market_bondrevisionevidence','market_bondcollectionfailure','market_bondreferencesnapshot','market_bondmetricsnapshot','market_funddisclosure','market_yieldbenchmarksnapshot','market_dailyreferencesnapshot','market_fundfeesnapshot','market_funduniversesnapshot',
            'market_funduniversemember','market_funduniverseartifact','market_funduniversevalidationwindow',
            'market_funduniversevalidationclosure','market_purchaseconstraintobservation','market_purchaseconstraintartifact',
            'market_purchaseconstraintvalidationwindow','market_purchaseconstraintvalidationclosure','market_rawbodywriteintent'):
            for obj in objects[table].values(): obj.clean()
        if any(obj.computed_at>cutoff for obj in objects['market_bondmetricsnapshot'].values()):
            raise ValueError('Derived bond computation lies after snapshot cutoff')
        if any(obj.captured_at>cutoff for obj in objects['market_yieldbenchmarksnapshot'].values()):
            raise ValueError('Yield bundle lies after snapshot cutoff')
        if any(obj.captured_at>cutoff for obj in objects['market_dailyreferencesnapshot'].values()):
            raise ValueError('Daily reference lies after snapshot cutoff')
        if any(obj.captured_at>cutoff for obj in objects['market_intradayreferencesnapshot'].values()):
            raise ValueError('Intraday reference lies after snapshot cutoff')
        if any(obj.captured_at>cutoff for obj in objects['market_fundfeesnapshot'].values()):
            raise ValueError('Fund fee lies after snapshot cutoff')
        for table,field in (('market_fundproductsummaryattempt','claimed_at'),('market_fundproductsummaryevidence','captured_at'),
                ('market_fundproductsummarysnapshot','observed_at'),('market_fundproductsummaryresult','completed_at')):
            if any(getattr(obj,field)>cutoff for obj in objects[table].values()):
                raise ValueError('Product summary lies after snapshot cutoff')
        from .calculation_closure import validate_yield_closure
        validate_yield_closure(objects['market_yieldbenchmarksnapshot'], personal_tables)
        from pam.market.universe_store import _official_dates
        from pam.market.universe import validate_member_payload
        for snapshot in objects['market_funduniversesnapshot'].values():
            members=sorted([r for r in objects['market_funduniversemember'].values() if r.snapshot_id==snapshot.pk],key=lambda r:r.share_code)
            actual=[dict(share_code=r.share_code,payload_hash=r.payload_hash) for r in members]
            if actual!=snapshot.manifest['members'] or snapshot.official_dates!=_official_dates([validate_member_payload(r.payload) for r in members]):
                raise ValueError('Incomplete universe members')
            artifacts=[r for r in objects['market_funduniverseartifact'].values() if r.snapshot_id==snapshot.pk]
            if len(artifacts)!=len(snapshot.manifest['artifacts'])+1 or {r.path for r in artifacts}!={a['path'] for a in snapshot.manifest['artifacts']}|{'wu014:manifest:'+snapshot.manifest_hash}:
                raise ValueError('Incomplete universe artifacts')
        for pub in objects['market_funduniversepublication'].values():
            if pub.previous_snapshot_id==pub.snapshot_id: raise ValueError('Universe publication cycle')
        for current in objects['market_funduniversecurrent'].values():
            if current.pk!=1 or current.previous_snapshot_id!=current.publication.previous_snapshot_id: raise ValueError('Universe current differs')
        from pam.market.adapters.purchase_constraints import load_packaged
        versions={r.snapshot_version for r in objects['market_purchaseconstraintobservation'].values()}
        for version in versions:
            candidate=load_packaged(snapshot_version=version)
            facts=sorted([r for r in objects['market_purchaseconstraintobservation'].values() if r.snapshot_version==version],key=lambda r:r.share_code)
            artifacts=[r for r in objects['market_purchaseconstraintartifact'].values() if r.snapshot_version==version]
            if [r.payload for r in facts]!=[f.payload() for f in candidate.facts] or len(artifacts)!=len(candidate.artifacts) or {r.path for r in artifacts}!={a.path for a in candidate.artifacts}:
                raise ValueError('Incomplete purchase constraint checkpoint')
        intents={r.published_evidence_id:r for r in objects['market_rawbodywriteintent'].values()}
        for intent in intents.values():
            ev=intent.published_evidence
            if (intent.state!='PUBLISHED' or not intent.reconciliation_reason or ev is None or ev.source_id!=intent.source_id
                or ev.content_hash!=intent.response_sha256 or ev.body_id!=intent.response_sha256 or ev.size!=intent.expected_size
                or ev.mime_type!=intent.mime_type or ev.fetched_at!=intent.captured_at or ev.request_path!=intent.path
                or ev.parser_version!=intent.validator_binding or ev.as_of_date is not None): raise ValueError('Published intent differs')
            pins=[p for p in objects['market_retentionpin'].values() if p.group==intent.pk]
            from pam.market.body_intents import _scope
            if len(pins)!=1 or (pins[0].owner_id,pins[0].target_kind,pins[0].target_identity,pins[0].pin_class,pins[0].durable,pins[0].expires_at,pins[0].scope)!=('SOURCE05_SOURCE_VALIDATION','body',intent.response_sha256,'SOURCE_VALIDATION',True,None,_scope(intent,ev)):
                raise ValueError('Published intent protection differs')
        for ev in objects['market_rawmarketevidence'].values():
            if ev.source.identifier in QUOTE_SOURCE_PROFILES and ev.pk not in intents:
                raise ValueError('Published raw intent missing')
        parsed={r.evidence_id for r in objects['market_evidenceparse'].values()}
        parsed.update(r.evidence_id for r in objects['market_bondrevisionevidence'].values())
        parsed.update(r.evidence_id for r in objects['market_bondreferencesnapshot'].values())
        for validation in objects['market_sourcevalidationrecord'].values():
            ev=validation.evidence if validation.evidence_id else None
            if (validation.validation_status!='NOT_VALIDATED' or (ev is not None and ev.source_id!=validation.source_id)
                or (validation.parse_success and (not validation.access_success or ev is None or ev.pk not in parsed))
                or (validation.new_data_date is not None and (not validation.parse_success or ev is None or validation.new_data_date!=ev.as_of_date))):
                raise ValueError('Source validation audit differs')
        _validate_quotes(objects)
        quotes=objects['market_bondquoteside']
        for request in objects['market_bondenrichmentrequest'].values():
            if request.origin=='ABC_QUOTE':
                if not request.quote_identities or any(UUID(i).hex not in quotes or quotes[UUID(i).hex].instrument_code!=request.code for i in request.quote_identities):
                    raise ValueError('Enrichment quote origin differs')
            elif request.origin not in ('VALIDATION','PROTECTED') or request.quote_identities or not request.reference: raise ValueError('Enrichment origin differs')
        policies={p.version for p in objects['market_retentionpolicy'].values()}
        for release in objects['market_pinrelease'].values():
            pins=[p for p in objects['market_retentionpin'].values() if p.group==release.group]
            if not pins or not release.reason.strip() or any(p.owner_id!=release.owner_id for p in pins):
                raise ValueError('Historical protection release differs')
        for pin in records(tables,'market_retentionpin'):
            if pin['policy_version'] not in policies or pin['pin_class'] not in PIN_CLASSES or not _owner_supported(pin['owner_id'],pin['reference'],tables,personal_tables,nav_tables):
                raise ValueError('Unknown protection owner/reference')
            if pin['target_kind']=='body':
                if pin['target_identity'] not in objects['market_rawbody']: raise ValueError('Protected body missing')
            elif pin['target_kind']=='observation':
                if UUID(pin['target_identity']).hex not in objects['market_observation']: raise ValueError('Protected observation missing')
            elif pin['target_kind']!='window': raise ValueError('Unknown protection target')
    except (ValidationError,ValueError,KeyError,TypeError,AttributeError,RecursionError,OverflowError) as exc:
        raise RestoreInvalid('MARKET_LATEST confirmed-source semantics differ.') from exc


def date_vector(tables):
    return legacy.date_vector(_nav_tables(tables))


def _date_counts(rows, key):
    counts=defaultdict(int)
    for row in rows: counts[key(row)]+=1
    return [dict(date=day,count=count) for day,count in sorted(counts.items())]


def validate_projection_extra(projection,tables):
    audit=projection['source05_date_audit']
    if type(audit) is not dict or set(audit)!={'retained_quote_dates','omitted_quote_dates','omitted_completed_intent_request_dates'}:
        raise RestoreInvalid('MARKET_LATEST SOURCE05 date audit differs.')
    if audit['retained_quote_dates']!=sorted({r['quote_date'] for r in records(tables,'market_bondquotesnapshot')}):
        raise RestoreInvalid('MARKET_LATEST retained quote dates differ.')
    for key in ('omitted_quote_dates','omitted_completed_intent_request_dates'):
        values=audit[key]
        if type(values) is not list or len(values)>personal.MAX_TABLE_ROWS:
            raise RestoreInvalid('MARKET_LATEST omitted date audit exceeds its bound.')
        dates=[]
        for item in values:
            if type(item) is not dict or set(item)!={'date','count'} or type(item['date']) is not str or type(item['count']) is not int or not 1<=item['count']<=personal.MAX_TABLE_ROWS:
                raise RestoreInvalid('MARKET_LATEST omitted date audit scalar differs.')
            if date.fromisoformat(item['date']).isoformat()!=item['date']:
                raise RestoreInvalid('MARKET_LATEST omitted date is invalid.')
            dates.append(item['date'])
        if dates!=sorted(set(dates)): raise RestoreInvalid('MARKET_LATEST omitted date order differs.')
    if sum(r['count'] for r in audit['omitted_quote_dates'])!=projection['omitted_counts']['market_bondquotesnapshot']:
        raise RestoreInvalid('MARKET_LATEST omitted quote date counts differ.')
    if sum(r['count'] for r in audit['omitted_completed_intent_request_dates'])>projection['omitted_counts']['market_rawbodywriteintent']:
        raise RestoreInvalid('MARKET_LATEST omitted intent date counts differ.')


def validate_metadata_original(row, body):
    from pam.market.fund_disclosures import parse_metadata
    from pam.market.fund_disclosure_store import VERSION
    digest = sha256(body).hexdigest()
    if row.evidence.body_id == digest:
        old_manager = 'manager_parser_version' not in row.payload
        # V2 reports before the parent-name fallback used the same parser
        # identifier. Reproduce either exact historical projection.
        for old_parent_name in (False, True) if old_manager else (False,):
            expected = dict(parse_metadata(row.parent_code, body, legacy_replay='manager_name' not in row.payload,
                legacy_manager=old_manager, legacy_parent_name=old_parent_name),
                body_sha256=digest, parser_version=VERSION)
            if row.payload == expected:
                return
    raise RestoreInvalid('Fund disclosure parsed original differs.')


def validate_body_provenance(tables, read_body, snapshot_at):
    objects = _objects(tables)
    from .fund_returns import validate_originals as validate_return_originals
    validate_return_originals(objects,read_body)
    from .dividend_returns import validate_originals as validate_dividend_return_originals
    validate_dividend_return_originals(objects,read_body)
    from .dividend_data import validate_originals as validate_dividend_data_originals
    validate_dividend_data_originals(objects,read_body)
    from .gold_data import validate_originals as validate_gold_originals
    validate_gold_originals(objects,read_body)
    from .fund_portfolios import validate_originals as validate_portfolio_originals
    validate_portfolio_originals(objects, read_body)
    from .calendar_data import validate_originals as validate_calendar_originals
    validate_calendar_originals(objects,read_body)
    from .product_summaries import validate_originals
    validate_originals(objects,read_body)
    legacy.validate_body_provenance(_nav_tables(tables),read_body,snapshot_at)
    from pam.market.fund_disclosure_store import MONITOR_SOURCE_PREFIX, announcement_payload
    from pam.market.fund_live_collectors import validate_catalog
    from zoneinfo import ZoneInfo
    for row in objects['market_funddisclosure'].values():
        body=read_body(row.evidence.body_id)
        if sha256(body).hexdigest()!=row.evidence.body_id:raise RestoreInvalid('Fund disclosure raw hash differs.')
        if row.kind=='METADATA':
            validate_metadata_original(row,body)
            continue
        if row.source.identifier.startswith(MONITOR_SOURCE_PREFIX):
            from pam.market.purchase_monitor_store import validate_original
            try:
                validate_original(row, body, read_body(row.catalog_evidence.body_id))
            except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, ValidationError) as exc:
                raise RestoreInvalid('Purchase monitor disclosure parsed original differs.') from exc
            continue
        else:
            raw=read_body(row.catalog_evidence.body_id)
            if sha256(raw).hexdigest()!=row.catalog_evidence.body_id:raise RestoreInvalid('Fund catalog raw hash differs.')
            values=json.loads(raw)['aaData'];day=row.observed_at.astimezone(ZoneInfo('Asia/Shanghai')).date()
            validate_catalog(row.parent_code,values,today=day)
            matches=[v for v in values if str(v['uploadInfoId'])==row.document_id]
            if len(matches)!=1 or sha256(canonical(matches[0]).encode()).hexdigest()!=row.payload['catalog_row_sha256']:
                raise RestoreInvalid('Fund announcement catalog identity differs.')
            try:
                expected = announcement_payload(row.parent_code, body, matches[0], evidence=row.evidence,
                                                parser_version=row.payload['parser_version'])
            except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
                raise RestoreInvalid('Fund disclosure parsed original differs.') from exc
        if row.payload!=expected:raise RestoreInvalid('Fund disclosure parsed original differs.')
    from pam.market.bond_metric_store import build_payload,input_key
    for row in objects['market_bondmetricsnapshot'].values():
        r=row.reference
        expected=build_payload(row.quote,r,read_body(r.evidence.body_id)if r else None,
            legacy=row.input_key==input_key(row.quote,r,legacy=True))
        if row.payload!=expected:raise RestoreInvalid('MARKET_LATEST derived bond original differs.')
    from pam.market.bond_conventions import DOCUMENTS,parse_listing
    for revision in objects['market_bondinstrumentrevision'].values():
        parsed=parse_listing(DOCUMENTS[revision.source.identifier],read_body(revision.evidence.body_id),
            observed_on=min(datetime.fromisoformat(snapshot_at).date(),revision.evidence.fetched_at.date()))
        if parsed!=revision.payload: raise RestoreInvalid('MARKET_LATEST bond raw payload differs.')
    from pam.market.bond_reference import parse_reference
    for revision in objects['market_bondreferencesnapshot'].values():
        if parse_reference(revision.code,read_body(revision.evidence.body_id))!=revision.payload:
            raise RestoreInvalid('MARKET_LATEST observed bond reference raw payload differs.')
    from pam.market.official_profiles import quote_profile
    from pam.market.source05_security import validate_source05_response,_parse_json
    from pam.market.adapters.chinabond_abc import _project_rows,ChinaBondQuoteCandidate
    from pam.market.bond_quotes import normalize,DateBindingEvidence,OwnerTimezonePolicy
    from pam.market.bond_quote_store import _side_payload
    for intent in objects['market_rawbodywriteintent'].values():
        profile = quote_profile(profile_id=intent.profile_id, source_id=intent.source.identifier)
        body=read_body(intent.response_sha256)
        verdict=validate_source05_response(body,endpoint=f'{profile.scheme}://{profile.host}{profile.path}',
            method=profile.method,request=json.loads(profile.request_body(intent.request_context['quotationDate'])),
            mime=intent.mime_type,schema_version=intent.validator_binding,profile_id=profile.profile_id)
        if not verdict.accepted: raise RestoreInvalid('MARKET_LATEST SOURCE05 raw validator rejected.')
        for snapshot in objects['market_bondquotesnapshot'].values():
            if snapshot.raw_evidence_id!=intent.published_evidence_id: continue
            c=ChinaBondQuoteCandidate(profile.source_id,profile.profile_id,profile.version,profile.validator_binding,
                intent.published_evidence_id,intent.response_sha256,intent.request_context['quotationDate'],intent.captured_at,_project_rows(_parse_json(body)))
            b=dict(snapshot.date_binding)
            for key in ('request_context_date','ui_title_date'): b[key]=date.fromisoformat(b[key])
            b['raw_evidence_id']=UUID(b['raw_evidence_id'])
            policy=snapshot.manifest['timezone_policy']
            if policy is not None:
                policy=dict(policy)
                for field in ('effective_from','effective_until'):
                    if policy[field] is not None: policy[field]=date.fromisoformat(policy[field])
                policy=OwnerTimezonePolicy(**policy)
            normalized=normalize(c,date_binding=DateBindingEvidence(**b),observed_on=snapshot.quote_date,timezone_policy=policy)
            if snapshot.manifest['exclusions']!=[list(value) for value in normalized.exclusions]:
                raise RestoreInvalid('MARKET_LATEST raw quote exclusions differ.')
            actual={(r.instrument_code,r.side):r for r in normalized.sides}
            if set(actual)!={(r.instrument_code,r.side) for r in objects['market_bondquoteside'].values() if r.snapshot_id==snapshot.pk}:
                raise RestoreInvalid('MARKET_LATEST raw quote sides differ.')
            for row in objects['market_bondquoteside'].values():
                if row.snapshot_id!=snapshot.pk: continue
                expected=actual[(row.instrument_code,row.side)]
                payload=expected.payload()
                stored=_side_payload(row)
                if any(stored[k]!=v for k,v in payload.items() if k!='provenance'):
                    raise RestoreInvalid('MARKET_LATEST raw quote values differ.')
                if any(row.field_provenance.get(k)!=v for k,v in payload['provenance'].items()):
                    raise RestoreInvalid('MARKET_LATEST raw quote provenance differs.')
    for artifact in objects['market_funduniverseartifact'].values():
        if artifact.provenance_kind=='NORMALIZED_LOCAL_MANIFEST' and read_body(artifact.body_id)!=canonical(artifact.snapshot.manifest).encode():
            raise RestoreInvalid('MARKET_LATEST raw universe manifest differs.')
    for row in objects['market_purchaseconstraintobservation'].values():
        if read_body(row.body_id)!=canonical(row.payload).encode(): raise RestoreInvalid('MARKET_LATEST raw constraint fact differs.')


def select_projection(database, snapshot_at, personal_tables, *, report_dependencies=None):
    all_tables=read_tables(database)
    rows={t:records(all_tables,t) for t in TABLES}
    audit=read_tables(database,AUDIT_ONLY)
    state=read_tables(database,{'market_marketstate':STATE_COLUMNS})['market_marketstate']
    if len(state['rows'])!=1: raise RestoreInvalid('MARKET_LATEST source state missing.')
    source_state=dict(zip(STATE_COLUMNS,state['rows'][0],strict=True))
    if not all(source_state[k] for k in ('integrity_ok','migration_complete','protection_complete')):
        raise RestoreInvalid('MARKET_LATEST source protection/integrity is unknown.')
    if any(r['availability']=='PRUNING' for r in rows['market_rawbody']): raise RestoreInvalid('MARKET_LATEST unreconciled pruning.')
    released={r[0] for r in audit['market_pinrelease']['rows']}
    active_pins=[p for p in rows['market_retentionpin'] if p['group'] not in released]
    nav_tables = _nav_tables(all_tables)
    for pin in active_pins:
        if not _owner_supported(pin['owner_id'],pin['reference'],all_tables,personal_tables,nav_tables):
            raise RestoreInvalid('MARKET_LATEST unknown active protection owner/reference.')
    selected={t:set() for t in TABLES}
    index={t:{r[TABLES[t][0]]:r for r in values} for t,values in rows.items()}
    def take(t,r): selected[t].add(r[TABLES[t][0]])
    # These originals have explicit permanent historical protection: future
    # fee checks and accepted plan snapshots can refer to any old document.
    for table in (*PRODUCT_SUMMARY_TABLES,*FUND_RETURN_TABLES,*DIVIDEND_RETURN_TABLES,*DIVIDEND_DATA_TABLES,*CALENDAR_TABLES,*PORTFOLIO_TABLES,*GOLD_DATA_TABLES):
        for row in rows[table]: take(table,row)
    for code in {r['code'] for r in rows['market_fundfeesnapshot']}:
        values=[r for r in rows['market_fundfeesnapshot'] if r['code']==code]
        take('market_fundfeesnapshot',max(values,key=lambda r:(r['captured_at'],r['id'])))
    for key in ('SP500', 'NASDAQ100', 'SGE_AU9999','XAU_CFD'):
        current=[r for r in rows['market_intradayreferencesnapshot'] if r['feed_key']==key]
        if current:
            take('market_intradayreferencesnapshot',max(current,key=lambda r:(r['captured_at'],r['id'])))
        values = [r for r in rows['market_dailyreferencesnapshot'] if r['feed_key'] == key]
        if values:
            take('market_dailyreferencesnapshot', max(values, key=lambda r: (r['business_date'], r['captured_at'], r['id'])))
    from .calculation_closure import yield_capture_ids
    protected_yields = yield_capture_ids(personal_tables)
    for identity in protected_yields:
        if identity not in index['market_yieldbenchmarksnapshot']:
            raise RestoreInvalid('MARKET_LATEST personal yield capture closure missing.')
        selected['market_yieldbenchmarksnapshot'].add(identity)
    if rows['market_yieldbenchmarksnapshot']:
        latest_yield=max(rows['market_yieldbenchmarksnapshot'],key=lambda r:(r['business_date'],r['captured_at'],r['id']))
        take('market_yieldbenchmarksnapshot',latest_yield)
    if report_dependencies is not None:
        if type(report_dependencies) is not dict or set(report_dependencies)!={'evidence_ids','publication_refs'}:
            raise RestoreInvalid('MARKET_LATEST source receipt dependency declaration differs.')
        for identity in report_dependencies['evidence_ids']:
            identity=UUID(identity).hex
            if identity not in index['market_rawmarketevidence']: raise RestoreInvalid('MARKET_LATEST source receipt raw dependency missing.')
            selected['market_rawmarketevidence'].add(identity)
        kinds={'nav':'market_observation','universe':'market_funduniversesnapshot',
            'constraint':'market_purchaseconstraintobservation','bond_contract':'market_bondinstrumentrevision',
            'bond_quote':'market_bondquotesnapshot','bond_reference':'market_bondreferencesnapshot','fund_disclosure':'market_funddisclosure'}
        for kind,identity in report_dependencies['publication_refs']:
            table=kinds.get(kind)
            if table is None or UUID(identity).hex not in index[table]: raise RestoreInvalid('MARKET_LATEST source receipt publication missing.')
            selected[table].add(UUID(identity).hex)
    for t in ('market_retentionpolicy','market_activescope','market_funduniversecurrent','market_bondquotecurrent'):
        for r in rows[t]: take(t,r)
    for pin in active_pins:
        ordinary=((pin['owner_id'],pin['pin_class']) in {
            ('SOURCE05_SOURCE_VALIDATION','SOURCE_VALIDATION'),('WU017_BOND_QUOTE','LATEST_ACCEPTED_FALLBACK')})
        if not ordinary: take('market_retentionpin',pin)
    # Current valid day plus newer unresolved conflicts, without ordinary old
    # NAV history. Exact raw shared dependencies may subsequently add rows.
    for r in rows['market_observation']:
        source=index['market_marketsource'][r['source_id']]
        c=legacy._source_contract(source)
        if r['kind']!='nav' or r['semantic_key']!=c.key: raise RestoreInvalid('Unsupported active observation source/kind.')
        from pam.market.contracts import from_payload
        from zoneinfo import ZoneInfo
        typed=from_payload(r['kind'],json.loads(r['payload']))
        typed.validate(datetime.fromisoformat(snapshot_at).astimezone(ZoneInfo(c.spec.timezone)).date())
        if (typed.as_of_date.isoformat()!=r['as_of_date'] or typed.semantic_key().serialize()!=r['semantic_key']
            or sha256(canonical(typed.payload()).encode()).hexdigest()!=r['payload_hash']):
            raise RestoreInvalid('MARKET_LATEST source normalized data differs.')
    for _, _, same, _, _ in legacy.nav_days(rows['market_observation'],
            cycle_message='MARKET_LATEST NAV correction cycle.'):
        for row in same:
            take('market_observation', row)
    for table,fields in (('market_fundmetadatarevision',('source_id','code','share_class','currency')),
        ('market_bondinstrumentrevision',('source_id','code')),('market_bondreferencesnapshot',('source_id','code'))):
        groups=defaultdict(list)
        for r in rows[table]: groups[tuple(r[f] for f in fields)].append(r)
        for values in groups.values():
            field=('document_date' if table=='market_bondinstrumentrevision' else
                'observed_at' if table=='market_bondreferencesnapshot' else 'created_at')
            latest=max(r[field] for r in values)
            for r in values:
                if r[field]==latest: take(table,r)
    # Future/temporary rules and exact conflicts need the immutable notice set.
    # Raw validation pins also retain any previous metadata used as evidence.
    for r in rows['market_funddisclosure']: take('market_funddisclosure',r)
    constraints=rows['market_purchaseconstraintobservation']
    if constraints:
        latest=max((r['created_at'],r['snapshot_version']) for r in constraints)[1]
        for r in constraints:
            if r['snapshot_version']==latest: take('market_purchaseconstraintobservation',r)
    # Failed date binding can still be the latest report's actual raw evidence.
    # It enters via verified report dependencies; it is not an all-intent dump.
    for table,closure in (('market_funduniversevalidationwindow','market_funduniversevalidationclosure'),
        ('market_purchaseconstraintvalidationwindow','market_purchaseconstraintvalidationclosure')):
        closed={r['window_id'] for r in rows[closure]}
        for r in rows[table]:
            if r['id'] not in closed: take(table,r)
    for table in ('market_sourceadmission','market_bondsourceadmission'):
        for r in rows[table]: take(table,r)
    # Trusted installed relations define FK closure; archive values cannot name
    # models. Reverse raw/snapshot relations preserve genuine shared bodies.
    while True:
        before=sum(map(len,selected.values()))
        for t,model in _models().items():
            for identity in list(selected[t]):
                if identity not in index[t]: raise RestoreInvalid('MARKET_LATEST protected identity missing.')
                r=index[t][identity]
                for f in model._meta.local_fields:
                    if f.is_relation and r[f.column] is not None:
                        parent=f.remote_field.model._meta.db_table
                        if r[f.column] not in index.get(parent,{}): raise RestoreInvalid('MARKET_LATEST source FK missing.')
                        selected[parent].add(r[f.column])
        for pin in rows['market_retentionpin']:
            if pin['id'] not in selected['market_retentionpin']: continue
            kind=pin['target_kind'];identity=pin['target_identity']
            if kind=='body': selected['market_rawbody'].add(identity)
            elif kind=='observation': selected['market_observation'].add(UUID(identity).hex)
            elif kind=='window':
                scope=json.loads(pin['scope'])
                for r in rows['market_observation']:
                    if r['source_id']==UUID(identity).hex and r['semantic_key']==scope['semantic_key'] and scope['start']<=r['as_of_date']<=scope['end']: take('market_observation',r)
            else: raise RestoreInvalid('MARKET_LATEST unknown pin target.')
        bodies=selected['market_rawbody']
        for t,field in (('market_rawmarketevidence','body_id'),('market_funduniverseartifact','body_id'),('market_purchaseconstraintartifact','body_id'),('market_purchaseconstraintobservation','body_id')):
            for r in rows[t]:
                if r[field] in bodies: take(t,r)
        ev=selected['market_rawmarketevidence']
        for r in rows['market_rawbodywriteintent']:
            if r['state']=='PUBLISHED' and r['published_evidence_id'] in ev: take('market_rawbodywriteintent',r)
        for t,field in (('market_observation','evidence_id'),('market_bondinstrumentrevision','evidence_id'),('market_bondreferencesnapshot','evidence_id'),('market_funddisclosure','evidence_id'),('market_bondquotesnapshot','raw_evidence_id'),('market_bondrevisionevidence','evidence_id'),('market_sourcevalidationrecord','evidence_id')):
            for r in rows[t]:
                if r[field] in ev: take(t,r)
        for parse in rows['market_evidenceparse']:
            if parse['evidence_id'] not in ev:
                continue
            # Repeated captures may parse to an older accepted NAV whose
            # original evidence differs from the retained capture.
            observation = parse['observation_identity']
            if observation not in index['market_observation']:
                raise RestoreInvalid('MARKET_LATEST retained parse observation missing.')
            selected['market_observation'].add(observation)
            take('market_evidenceparse', parse)
        for r in rows['market_bodyreference']: take('market_bodyreference',r)
        universe=selected['market_funduniversesnapshot']
        for t in ('market_funduniversemember','market_funduniverseartifact','market_funduniversepublication'):
            for r in rows[t]:
                if r['snapshot_id'] in universe: take(t,r)
        # Native publication guards need the original CURRENT protection that
        # existed when an ancestor was accepted. Preserve its actual later
        # release and replay that release only after the publication chain.
        for pin in rows['market_retentionpin']:
            if pin['owner_id']=='wu014-fund-universe' and pin['reference'].startswith('WU014_CURRENT:'):
                if UUID(pin['reference'].partition(':')[2]).hex in universe:
                    take('market_retentionpin',pin)
        groups={index['market_retentionpin'][i]['group'] for i in selected['market_retentionpin']}
        for release in rows['market_pinrelease']:
            if release['group'] in groups: take('market_pinrelease',release)
        versions={index['market_purchaseconstraintobservation'][i]['snapshot_version'] for i in selected['market_purchaseconstraintobservation']}
        for t in ('market_purchaseconstraintobservation','market_purchaseconstraintartifact','market_purchaseconstraintvalidationwindow'):
            for r in rows[t]:
                if r['snapshot_version'] in versions: take(t,r)
        for t in ('market_bondquoteside','market_bondquotepublication'):
            for r in rows[t]:
                if r['snapshot_id'] in selected['market_bondquotesnapshot']: take(t,r)
        for r in rows['market_bondmetricsnapshot']:
            if r['quote_id']in selected['market_bondquoteside']:take('market_bondmetricsnapshot',r)
        for pin in rows['market_retentionpin']:
            if pin['owner_id']=='bond-reference-current' and UUID(pin['reference']).hex in selected['market_bondreferencesnapshot']:
                take('market_retentionpin',pin)
            if pin['owner_id']=='WU017_BOND_QUOTE' and UUID(pin['reference']).hex in selected['market_bondquotesnapshot']:
                take('market_retentionpin',pin)
            elif pin['owner_id']=='SOURCE05_SOURCE_VALIDATION' and pin['group'] in selected['market_rawbodywriteintent']:
                take('market_retentionpin',pin)
        for r in rows['market_bondenrichmentrequest']:
            quotes=json.loads(r['quote_identities'])
            if r['origin']=='ABC_QUOTE' and any(UUID(i).hex in selected['market_bondquoteside'] for i in quotes):
                take('market_bondenrichmentrequest',r)
            elif r['origin'] in ('VALIDATION','PROTECTED') and any(index['market_bondinstrumentrevision'][i]['code']==r['code'] for i in selected['market_bondinstrumentrevision']):
                take('market_bondenrichmentrequest',r)
            if r['origin']=='ABC_QUOTE' and r['id'] in selected['market_bondenrichmentrequest']:
                # JSON identities are logical FKs. Retaining one admitted
                # request makes every referenced side a required dependency;
                # the next fixed-point pass closes snapshots/raw/intents/pins.
                selected['market_bondquoteside'].update(UUID(i).hex for i in quotes)
        for r in rows['market_bondcollectionfailure']:
            if r['source_id'] in selected['market_marketsource']: take('market_bondcollectionfailure',r)
        for t in ('market_funduniversevalidationclosure','market_purchaseconstraintvalidationclosure'):
            parent=t.replace('closure','window')
            for r in rows[t]:
                if r['window_id'] in selected[parent]: take(t,r)
        if before==sum(map(len,selected.values())): break
    tables={t:_table(t,[r for r in values if r[TABLES[t][0]] in selected[t]]) for t,values in rows.items()if t in all_tables}
    validate_semantics(tables,snapshot_at,personal_tables)
    projection = legacy.projection_audit(all_tables, tables, audit, source_state, PROJECTION_MODE)
    projection['source05_date_audit'] = dict(
        retained_quote_dates=sorted({r['quote_date'] for r in records(tables,'market_bondquotesnapshot')}),
        omitted_quote_dates=_date_counts([r for r in rows['market_bondquotesnapshot'] if r['id'] not in selected['market_bondquotesnapshot']],lambda r:r['quote_date']),
        omitted_completed_intent_request_dates=_date_counts([r for r in rows['market_rawbodywriteintent'] if r['state']=='PUBLISHED' and r['id'] not in selected['market_rawbodywriteintent']],lambda r:json.loads(r['request_context'])['quotationDate']))
    exceptions=[dict(identity=p['target_identity'].replace('-','') if p['target_kind']=='observation' else p['target_identity'],reason=p['pin_class']) for p in records(tables,'market_retentionpin')]
    exceptions += [dict(identity=r['evidence_id'],reason='CURRENT_LOW_FREQUENCY_CLOSURE') for r in records(tables,'market_fundmetadatarevision')]
    exceptions += [dict(identity=identity,reason='PERSONAL_CAPTURE_CLOSURE') for identity in sorted(protected_yields)]
    return tables,date_vector(tables),sorted(exceptions,key=personal.canonical),projection


def import_projection(database, tables):
    """Import validated rows under native guards and exact one-row permissions.

    Completed intents necessarily pass PREPARED and the native guarded terminal
    transition inside the same restore transaction. No such state is committed
    early, and no unfinished source intent is ever eligible for this importer.
    """
    allowed=set()
    database.create_function('pam_market_allowed',2,lambda operation,identity:int((operation,identity) in allowed))
    def insert(table,row,permit=None):
        allowed.clear()
        if permit: allowed.add(permit)
        insert_row(database, table, row)
        allowed.clear()
    order=('market_marketsource','market_retentionpolicy','market_protectionowner','market_sourceadmission',
        'market_bondsourceadmission','market_rawbody',*PRODUCT_SUMMARY_TABLES,*FUND_RETURN_TABLES,*DIVIDEND_RETURN_TABLES,*DIVIDEND_DATA_TABLES,*CALENDAR_TABLES,*GOLD_DATA_TABLES,'market_rawmarketevidence',*PORTFOLIO_TABLES,'market_observation',
        'market_evidenceparse','market_bodyreference','market_fundmetadatarevision','market_sourcevalidationrecord','market_funddisclosure',
        'market_activescope','market_bondinstrumentrevision','market_bondrevisionevidence','market_bondcollectionfailure','market_bondreferencesnapshot','market_yieldbenchmarksnapshot','market_dailyreferencesnapshot','market_fundfeesnapshot','market_intradayreferencesnapshot',
        'market_funduniversesnapshot','market_funduniversemember','market_funduniverseartifact',
        'market_funduniversevalidationwindow','market_funduniversevalidationclosure',
        'market_purchaseconstraintobservation','market_purchaseconstraintartifact',
        'market_purchaseconstraintvalidationwindow','market_purchaseconstraintvalidationclosure','market_retentionpin')
    try:
        dependencies = {
            'market_fundshareparentevidence': ('market_rawmarketevidence',),
            'market_fundportfoliodisclosure': ('market_rawmarketevidence',),
            'market_fundportfolioresult': ('market_fundportfolioattempt', 'market_fundportfoliodisclosure',
                                           'market_rawmarketevidence'),
            'market_bondrevisionevidence': ('market_bondinstrumentrevision', 'market_rawmarketevidence'),
            'market_funddisclosure': ('market_rawmarketevidence',),
            'market_funduniversemember': ('market_funduniversesnapshot',),
            'market_funduniverseartifact': ('market_funduniversesnapshot',),
            'market_funduniversevalidationclosure': ('market_funduniversevalidationwindow',),
            'market_purchaseconstraintvalidationclosure': ('market_purchaseconstraintvalidationwindow',),
        }
        permits = {
            'market_funduniversesnapshot': ('universe-stage', 'manifest_hash'),
            'market_funduniversemember': ('universe-members', 'snapshot_id'),
            'market_funduniverseartifact': ('universe-members', 'snapshot_id'),
            'market_funduniversevalidationclosure': ('universe-validation-close', 'window_id'),
            'market_purchaseconstraintobservation': ('purchase-stage', 'manifest_hash'),
            'market_purchaseconstraintartifact': ('purchase-stage', 'manifest_hash'),
            'market_purchaseconstraintvalidationwindow': ('purchase-stage', 'manifest_hash'),
            'market_purchaseconstraintvalidationclosure': ('purchase-close', 'window_id'),
        }
        for table, row in market_import_rows(tables, records, order=order, parents=dependencies):
            operation = permits.get(table)
            insert(table, row, (operation[0], row[operation[1]]) if operation else None)
        for row in records(tables,'market_rawbodywriteintent'):
            if row['state']!='PUBLISHED': raise RestoreInvalid('Only completed evidence intents may restore.')
            staged={**row,'state':'PREPARED','published_evidence_id':None,'reconciliation_reason':''}
            insert('market_rawbodywriteintent',staged,('write_intent',row['id']))
            allowed.add(('write_intent',row['id']))
            database.execute('UPDATE market_rawbodywriteintent SET state=?,published_evidence_id=?,reconciliation_reason=? WHERE id=?',
                ('PUBLISHED',row['published_evidence_id'],row['reconciliation_reason'],row['id']))
            allowed.clear()
        # Native SOURCE02 guards bind each publication to the preceding pointer.
        # Reconstruct that finite accepted chain, then verify exact final tables.
        publications=records(tables,'market_funduniversepublication')
        current=records(tables,'market_funduniversecurrent')
        pending=list(publications)
        preceding=None
        while pending:
            ready=[r for r in pending if r['previous_snapshot_id']==preceding]
            if len(ready)!=1: raise RestoreInvalid('Universe publication ancestry is incomplete or ambiguous.')
            row=ready[0]
            permit=('universe-publish',row['snapshot_id'])
            insert('market_funduniversepublication',row,permit)
            allowed.add(permit)
            if preceding is None:
                database.execute('INSERT INTO market_funduniversecurrent(id,publication_id,previous_snapshot_id) VALUES(1,?,?)',
                    (row['id'],row['previous_snapshot_id']))
            else:
                database.execute('UPDATE market_funduniversecurrent SET publication_id=?,previous_snapshot_id=? WHERE id=1',
                    (row['id'],row['previous_snapshot_id']))
            allowed.clear()
            preceding=row['snapshot_id']
            pending.remove(row)
        if bool(publications)!=bool(current): raise RestoreInvalid('Universe current/publication closure differs.')
        for table,operation,key in (('market_bondquotesnapshot','bond-quote-stage','snapshot_hash'),
            ('market_bondquoteside','bond-quote-side','snapshot_id'),
            ('market_bondquotepublication','bond-quote-publish','snapshot_id')):
            for row in records(tables,table): insert(table,row,(operation,row[key]))
        sides={r['id']:r for r in records(tables,'market_bondquoteside')}
        for row in records(tables,'market_bondquotecurrent'):
            insert('market_bondquotecurrent',row,('bond-quote-publish',sides[row['quote_id']]['snapshot_id']))
        for row in records(tables,'market_bondmetricsnapshot'):insert('market_bondmetricsnapshot',row)
        for row in records(tables,'market_bondenrichmentrequest'): insert('market_bondenrichmentrequest',row)
        for row in records(tables,'market_pinrelease'):
            insert('market_pinrelease',row,('release',row['group']))
    finally:
        allowed.clear()
        database.create_function('pam_market_allowed',2,lambda operation,identity:0)
