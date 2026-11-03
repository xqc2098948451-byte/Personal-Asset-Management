"""The fixed 79-share EID universe and 26 mandatory NAVs; no inferred freshness."""
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

import httpx

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from pam.jobs.scheduler import BatchResult, JobOutcome, commit_batch
from .adapters.fund_nav import FundNAVAdapter, ParsedNAV, parse_nav
from .adapters.fund_universe import load_packaged as universe_candidate
from .adapters.purchase_constraints import load_packaged as constraint_candidate
from .collection_reports import (BudgetUnavailable, assert_eid_host_available, claim_collection_batch,
                                 defer_collection_source, make_collection_report)
from .contracts import NAV, canonical
from .eid_transport import (EIDHTTP, EIDRequest, HOST, NAV_PATH, DETAIL_PATH, FC_PATH, MAX_BYTES,
                            _HTML, detail_signature)
from .evidence import archive
from .funds import NAVContract, NAV_CONTRACTS
from .models import ActiveScope, EvidenceParse, MarketSource, Observation, SourceValidationRecord
from .observations import select_latest
from .purchase_constraint_store import PurchaseConstraintStore
from .registry import SourceSpec, register_source
from . import nav_disclosure_policy
from .universe_store import UniverseStore

CATALOG_SHA256 = '31e628a7b8f4c2b5c71576736b2dae84db210757e9b8c9b51cdf5093c1159459'
CONTRACT_VERSION = 'ALL-CONFIRMED-EID-v1'
PARSER_VERSION = 'EID_EXACT_NAV_V1'
_catalog = json.loads(files('pam.market').joinpath('data/all-confirmed-funds-v1.json').read_bytes())
if sha256(canonical(_catalog).encode()).hexdigest() != CATALOG_SHA256:
    raise ValueError('Confirmed EID catalog changed without reviewed version.')
if (len(_catalog['shares']) != 79 or len(_catalog['parents']) != 23
    or len(_catalog['required_cny_nav_codes']) != 23
    or any(_catalog['shares'][code]['currency'] != 'CNY' for code in _catalog['required_cny_nav_codes'])):
    raise ValueError('Confirmed EID scope changed.')


def catalog():
    # No caller may mutate the pristine contract through this public accessor.
    return json.loads(canonical(_catalog))


def confirmed_nav_codes():
    return tuple(sorted(set(NAV_CONTRACTS) | set(_catalog['required_cny_nav_codes'])))


def _eid_spec(identifier, path):
    return SourceSpec(identifier, CONTRACT_VERSION, HOST, (path,),
        ('application/json', 'text/html', 'text/plain'), MAX_BYTES,
        'UDR006_ALL_CONFIRMED_EID_PUBLIC_GET', 5.1, 'EID-DISCLOSURE-CALENDAR-UNKNOWN', 'Asia/Shanghai')


_eid_contracts = {}
for _code in confirmed_nav_codes():
    if _code in NAV_CONTRACTS: continue
    _row = _catalog['shares'][_code]
    _eid_contracts[_code] = NAVContract(_code, _row['share_class'], _row['currency'], PARSER_VERSION,
        _eid_spec('eid-nav-' + _code, NAV_PATH),
        dict(code=_code, share_class=_row['share_class'], currency=_row['currency'], unit='CNY_PER_SHARE',
             parent_code=_row['parent_code'], eid_fund_id=_row['nav']['eid_fund_id'],
             eid_classification=_row['nav']['eid_classification'], catalog_sha256=CATALOG_SHA256))


def resolve_confirmed_nav_contract(code):
    contract = NAV_CONTRACTS.get(code) or _eid_contracts.get(code)
    if contract is None: raise ValueError('NAV code is outside mandatory confirmed scope.')
    # Return a fresh EID contract metadata dictionary; old six remain their literal objects.
    return contract if code in NAV_CONTRACTS else replace(contract, metadata=dict(contract.metadata))


def parse_eid_nav(code, body, *, start, end, observed_on):
    if code not in _catalog['required_cny_nav_codes'] or type(body) is not bytes or len(body) > MAX_BYTES:
        raise ValueError('Typed exact CNY NAV scope/body required.')
    expected = _catalog['shares'][code]; binding = expected['nav']
    data = json.loads(body)
    if type(data) is not dict or type(data.get('aaData')) is not list or len(data['aaData']) > 20:
        raise ValueError('EID NAV response shape/size rejected.')
    rows = {}
    for row in data['aaData']:
        if type(row) is not dict or row.get('code') != code:
            raise ValueError('EID exact share mismatch.')
        # Research documented empty parent/other records; they cannot establish NAV.
        if row.get('shareNetValue') in ('', None): continue
        if (str(row.get('fund', {}).get('idStr')) != binding['eid_fund_id']
            or str(row.get('classification', {}).get('code')) != binding['eid_classification']
            or row.get('shortName') != binding['eid_raw_share_name']
            or any(word in row['shortName'] for word in ('美元', '美钞', '美汇', 'USD'))):
            raise ValueError('EID class/currency/fund/name identity mismatch.')
        if type(row['shareNetValue']) is not str or type(row.get('totalNetValue')) is not str:
            raise ValueError('Exact source decimal strings required.')
        try:
            day = date.fromisoformat(row['valuationDate'])
            value = Decimal(row['shareNetValue'])
            cumulative = Decimal(row['totalNetValue']) if row['totalNetValue'] else None
            nav = NAV(code, expected['share_class'], 'CNY', day, value, cumulative)
            nav.validate(observed_on)
        except (TypeError, KeyError, InvalidOperation):
            raise ValueError('Invalid EID dated NAV.') from None
        if not start <= day <= end: raise ValueError('NAV date outside exact request.')
        if day in rows and rows[day].payload() != nav.payload():
            raise ValueError('EID duplicate date conflict.')
        rows[day] = nav
    if not rows: raise ValueError('No exact-share unit NAV.')
    return rows[max(rows)]


def parse_confirmed_nav(contract, raw_bytes, *, observed_on):
    """Pure backup/restore revalidation; the original six parsers remain unchanged."""
    expected = resolve_confirmed_nav_contract(contract.code)
    if contract.digest != expected.digest: raise ValueError('Unreviewed confirmed NAV contract.')
    if contract.code in NAV_CONTRACTS: return parse_nav(contract, raw_bytes, observed_on=observed_on)
    return ParsedNAV(parse_eid_nav(contract.code, raw_bytes, start=observed_on-timedelta(days=30),
        end=observed_on, observed_on=observed_on), 'EID aaData exact code/classification/fundId shareNetValue')


def validate_fc_catalog(parent_code, rows):
    if parent_code not in _catalog['parents'] or type(rows) is not list or len(rows) > 400:
        raise ValueError('EID FC scope rejected.')
    known = _catalog['parents'][parent_code]['known_fc']
    for row in rows:
        if type(row) is not dict or row.get('fundCode') != parent_code:
            raise ValueError('EID FC parent mismatch.')
        identity = str(row.get('uploadInfoId', ''))
        if identity not in known or sha256(canonical(row).encode()).hexdigest() != known[identity]:
            raise ValueError('UNKNOWN_ANNOUNCEMENT')
    return rows


def _detail_nav(code, body, nav):
    """Current labelled detail must corroborate the exact JSON NAV record."""
    binding = _catalog['shares'][code]
    signature = detail_signature(body)
    if signature['fields'].get('sp_fundCode') != binding['parent_code']:
        raise ValueError('EID detail parent mismatch.')
    root = _HTML(body).root
    target_id = binding['nav']['eid_section_locator'].removeprefix('#')
    sections = [n for n in root.walk() if n.attrs.get('id') == target_id]
    if len(sections) != 1: raise ValueError('EID exact detail section missing.')
    section = sections[0]
    links = [n for n in section.walk() if n.tag == 'a' and 'list_net_classification.do' in n.attrs.get('href', '')]
    if not links or links[0].parent.parent.text() != binding['nav']['eid_exact_title']:
        raise ValueError('EID exact detail title mismatch.')
    headers = None; matched = False
    for node in section.walk():
        if node.tag != 'tr': continue
        cells = [c.text() for c in node.children if not isinstance(c, str) and c.tag in ('td', 'th')]
        if cells and cells[0] == '估值日期': headers = cells; continue
        if cells and cells[0] == nav.as_of_date.isoformat() and headers:
            if any(x not in headers for x in ('估值日期', '单位净值', '累计净值')):
                raise ValueError('EID NAV labels missing.')
            unit, cumulative = cells[headers.index('单位净值')], cells[headers.index('累计净值')]
            if Decimal(unit) != nav.unit_nav or (Decimal(cumulative) if cumulative else None) != nav.cumulative_nav:
                raise ValueError('EID detail/query NAV conflict.')
            matched = True
    if not matched: raise ValueError('EID detail current dated NAV not corroborated.')


class ConfirmedFundCollectors:
    def __init__(self, store, owners, *, scope_checker, clock, client=None, reporter=None):
        if not callable(scope_checker) or not callable(clock) or (reporter is not None and not callable(reporter)):
            raise ValueError('Guarded confirmed-source runtime required.')
        self.store, self.owners, self.scope_checker, self.clock, self.reporter = store, owners, scope_checker, clock, reporter
        # The confirmed public EID paths have an explicit HTTP exception; native
        # TLS preflight still fails before HTTP. Other sources retain their TLS transport.
        self.client = client if client is not None else EIDHTTP(clock=clock, scheme='http')
        self.manager = FundNAVAdapter(store, owners, validation_mode='NORMAL_V2')
        self.universe_store = UniverseStore(store, owners)
        self.constraint_store = PurchaseConstraintStore(store, owners)
        self.reader = lambda path: (Path(__file__).resolve().parents[3] / path).read_bytes()

    def _begin(self, context, source_id):
        self.scope_checker(context, 'callback')
        now = self.clock(); require_utc(now)
        # This is a single durable whole-source claim, never one claim per code.
        try:
            if source_id in ('SOURCE02', 'SOURCE04'): assert_eid_host_available(now)
            claim_collection_batch(self.store.root.parent, source_id, str(context.ref.run_id), now)
        except BudgetUnavailable:
            if self.reporter is not None:
                self.reporter(context, make_collection_report(context, source_id, 'SKIPPED', attempted_at=now,
                    reason='SOURCE_BUDGET_UNAVAILABLE'))
            return None
        if isinstance(self.client, EIDHTTP): self.client.blocked = False
        self._batch_started = now
        self._requests = []
        return now

    def _fetch(self, context, request, identifier):
        self.scope_checker(context, 'wire')
        response = self.client.get(request, guard=lambda: self.scope_checker(context, 'wire'))
        now = self.clock(); require_utc(response.fetched_at)
        allowed = (request.url, request.url.replace('https://', 'http://', 1))
        if (response.url not in allowed or response.fetched_at > now
            or response.fetched_at < self._batch_started):
            raise ValueError('EID exact request/capture mismatch.')
        source = run_short_write(lambda: register_source(_eid_spec(identifier, request.path)))
        return source, response

    def _archive(self, source, response, request, *, day=None):
        evidence = archive(source, self.store, response.body, fetched_at=response.fetched_at,
            mime_type=response.headers['content-type'], request_path=request.path,
            parser_version=PARSER_VERSION if request.kind == 'nav' else CONTRACT_VERSION, as_of_date=day)
        self._requests.append(dict(evidence_id=str(evidence.pk), request_sha256=request.digest,
            kind=request.kind, code=request.code, start=request.start.isoformat() if request.start else None,
            end=request.end.isoformat() if request.end else None, offset=request.offset,
            scheme=response.url.partition(':')[0]))
        return evidence

    def _batch(self, context, key, source_id, operation, *, count=1, day=None, refs=(), status=None):
        self.scope_checker(context, 'publication')
        values = []
        def save():
            value = operation(); values.append(value)
            return BatchResult(candidates=count, accepted=count, skipped=int(count == 0))
        commit_batch(context, key, dict(source_id=source_id, data_date=day.isoformat() if day else None,
            catalog_sha256=CATALOG_SHA256, publication_refs=list(refs), status=status), save)
        return values[0] if values else None

    def _witness(self, context, source_id, refs):
        # Small bounded checkpoints fit the existing 4096-byte JobBatch contract.
        for offset in range(0, len(refs), 16):
            part = refs[offset:offset+16]
            self._batch(context, 'witness:' + source_id + ':' + str(offset), source_id,
                        lambda: None, count=0, refs=part)

    def _finish(self, context, source_id, started, items, evidence, refs, *, requested, received):
        failures = sum(item['status'] == 'FAILED' for item in items)
        successes = len(items) - failures
        status = ('PARTIAL' if successes else 'FAILED') if failures else (
            'PUBLISHED' if any(i['status'] == 'PUBLISHED' for i in items) else 'UNCHANGED_RECONFIRMED')
        self._witness(context, source_id, refs)
        days = [item['business_date'] for item in items if item['business_date']]
        report = make_collection_report(context, source_id, status, attempted_at=started,
            checked_at=self.clock() if received else None,
            captured_at=max((e.fetched_at for e in evidence), default=None), business_dates=days,
            counts=dict(requested=requested, received=received,
                published=sum(i['status'] == 'PUBLISHED' for i in items), failed=failures),
            evidence_refs=list(dict.fromkeys(str(e.pk) for e in evidence)), publication_refs=refs,
            reason='LAST_GOOD_PRESERVED' if failures else (
                nav_disclosure_policy.REASON if nav_disclosure_policy.active() else 'CALENDAR_UNKNOWN'
            ) if source_id == 'SOURCE01' else 'ORIGINAL_FACT_DATES_RETAINED',
            items=items, requests=self._requests)
        if self.reporter is not None: self.reporter(context, report)
        if isinstance(self.client, EIDHTTP) and self.client.blocked:
            defer_collection_source(self.store.root.parent, source_id, self.clock()+timedelta(hours=1))
        if failures:
            from pam.jobs.market_refresh import MarketJobFailure
            raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True, latest_source_as_of=None,
            last_success_data_date=max(map(date.fromisoformat, days)) if days else None)

    @staticmethod
    def _item(code, status, *, day=None, evidence=(), refs=(), reason=''):
        return dict(code=code, status=status, business_date=day.isoformat() if day else None,
            evidence_refs=[str(e.pk) for e in evidence], publication_refs=list(refs), reason=reason)

    def nav(self, context):
        codes = context.config.get('codes')
        if type(codes) is not list or tuple(sorted(codes)) != confirmed_nav_codes():
            raise ValueError('Exact 26-code confirmed NAV batch required.')
        started = self._begin(context, 'SOURCE01')
        if started is None: return JobOutcome(True)
        items, evidence, refs, requested, received = [], [], [], 0, 0
        local_day = started.astimezone(ZoneInfo('Asia/Shanghai')).date()
        from .http import PublicHTTP
        from .registry import SourceRegistry
        self.manager.client = PublicHTTP(SourceRegistry(tuple(c.spec for c in NAV_CONTRACTS.values())),
            max_attempts=1, request_guard=lambda: self.scope_checker(context, 'wire'))
        for code in codes:
            requested += 1
            contract = resolve_confirmed_nav_contract(code)
            try:
                if code in NAV_CONTRACTS:
                    self.scope_checker(context, 'wire')
                    result = self.manager.refresh(code, now=self.clock(), _commit=lambda operation, data_date=None, c=code:
                        self._batch(context, 'nav:' + c, 'SOURCE01', operation, day=data_date))
                    if result.reason == 'REFRESH_FAILED' or result.status == 'CONFLICT':
                        raise ValueError('MANAGER_NAV_FAILED')
                    received += 1
                    rows = result.rows; evs = list(EvidenceParse.objects.filter(observation_identity__in=[r.pk for r in rows],
                        evidence__fetched_at__gte=started).select_related('evidence').values_list('evidence_id', flat=True))
                    from .models import RawMarketEvidence
                    collected = list(RawMarketEvidence.objects.filter(pk__in=evs))
                    if not collected: raise ValueError('NO_ACTUAL_CAPTURE')
                    evidence.extend(collected)
                    current_refs = [dict(kind='nav', id=str(r.pk)) for r in rows]; refs.extend(current_refs)
                    items.append(self._item(code, 'PUBLISHED' if result.changed else 'UNCHANGED_RECONFIRMED',
                        day=result.nav.as_of_date, evidence=collected, refs=current_refs))
                    continue
                request = EIDRequest.nav(code, local_day-timedelta(days=30), local_day)
                source, response = self._fetch(context, request, contract.spec.identifier)
                received += 1
                raw_ev = self._archive(source, response, request); evidence.append(raw_ev)
                nav = parse_eid_nav(code, response.body, start=request.start, end=request.end, observed_on=local_day)
                ev = self._archive(source, response, request, day=nav.as_of_date); evidence.append(ev)
                # The labelled current detail corroborates semantics, independently of the query fields.
                requested += 1
                detail_request = EIDRequest.detail(_catalog['shares'][code]['parent_code'])
                detail_source, detail = self._fetch(context, detail_request, 'eid-detail-' + detail_request.code)
                received += 1
                detail_ev = self._archive(detail_source, detail, detail_request); evidence.append(detail_ev)
                _detail_nav(code, detail.body, nav)
                before = select_latest(source.pk, contract.key)
                def publish():
                    # This callback is already inside commit_batch's outer short
                    # write. Do not call the standalone committing accept helper.
                    digest = sha256(canonical(nav.payload()).encode()).hexdigest()
                    siblings = list(Observation.objects.filter(source=source, semantic_key=contract.key,
                                                               as_of_date=nav.as_of_date))
                    row = next((r for r in siblings if r.payload_hash == digest), None)
                    if row is None:
                        row = Observation.objects.create(source=source, evidence=ev, kind='nav', retention_class='B',
                            semantic_key=contract.key, as_of_date=nav.as_of_date, calendar_id=contract.spec.calendar_id,
                            source_timezone='Asia/Shanghai', payload=nav.payload(), payload_hash=digest,
                            nav_revision=max((r.nav_revision for r in siblings), default=-1)+1)
                    EvidenceParse.objects.create(evidence=ev, observation_identity=row.pk)
                    scope = f'NAV_SCOPE:{source.pk}:{contract.key}'
                    ActiveScope.objects.get_or_create(owner_id='wu013-fund-nav', source=source,
                        semantic_key=contract.key, defaults={'reference': scope})
                    selection = select_latest(source.pk, contract.key)
                    self.manager._protect_current(selection.rows, conflict=selection.status == 'CONFLICT')
                    self.manager._retire_superseded()
                    newest = row.as_of_date > max((r.as_of_date for r in before.rows), default=date.min)
                    SourceValidationRecord.objects.create(source=source, evidence=ev, access_success=True,
                        parse_success=True, new_data_date=row.as_of_date if newest and selection.status != 'CONFLICT' else None,
                        validation_status='NOT_VALIDATED')
                    return row
                row = self._batch(context, 'nav:' + code, 'SOURCE01', publish, day=nav.as_of_date)
                if select_latest(source.pk, contract.key).status == 'CONFLICT': raise ValueError('NAV_CONFLICT')
                row_refs = [dict(kind='nav', id=str(row.pk))]; refs.extend(row_refs)
                changed = not before.rows or any(r.payload_hash != row.payload_hash or r.as_of_date != row.as_of_date for r in before.rows)
                items.append(self._item(code, 'PUBLISHED' if changed else 'UNCHANGED_RECONFIRMED', day=nav.as_of_date,
                    evidence=(ev, detail_ev), refs=row_refs))
            except (ValueError, httpx.HTTPError, PermissionError, KeyError, InvalidOperation):
                items.append(self._item(code, 'FAILED', reason='EXACT_NAV_VALIDATION_FAILED'))
        return self._finish(context, 'SOURCE01', started, items, evidence, refs, requested=requested, received=received)

    def _baseline_universe(self, context):
        current = self.universe_store.current()
        if current is None:
            current = self.universe_store.publish(universe_candidate(), reader=self.reader, created_at=self.clock(),
                _commit=lambda operation: self._batch(context, 'archived-universe', 'SOURCE02', operation, count=79,
                    status='ARCHIVED_ACCEPTED'))
        return current

    def universe(self, context):
        started = self._begin(context, 'SOURCE02')
        if started is None: return JobOutcome(True)
        baseline = self._baseline_universe(context)
        refs = [dict(kind='universe', id=str(baseline.pk))]
        items, evidence, requested, received = [], [], 0, 0
        for parent, target in _catalog['parents'].items():
            requested += 1
            try:
                request = EIDRequest.detail(parent)
                source, response = self._fetch(context, request, 'eid-detail-' + parent); received += 1
                ev = self._archive(source, response, request); evidence.append(ev)
                if detail_signature(response.body) != target['detail']:
                    raise ValueError('METADATA_OR_LEGAL_CHANGE_PENDING_PARSE')
                for code in target['share_codes']:
                    items.append(self._item(code, 'UNCHANGED_RECONFIRMED', day=baseline.publication_version_date,
                        evidence=(ev,), refs=refs, reason='ORIGINAL_FACT_DATES_RETAINED'))
            except (ValueError, httpx.HTTPError, PermissionError, KeyError):
                for code in target['share_codes']:
                    items.append(self._item(code, 'FAILED', day=baseline.publication_version_date,
                        refs=refs, reason='METADATA_OR_LEGAL_CHANGE_PENDING_PARSE'))
        return self._finish(context, 'SOURCE02', started, items, evidence, refs, requested=requested, received=received)

    def constraints(self, context):
        started = self._begin(context, 'SOURCE04')
        if started is None: return JobOutcome(True)
        upstream = self._baseline_universe(context)
        current = self.constraint_store.current()
        if current is None:
            self.constraint_store.publish(constraint_candidate(), upstream=upstream, reader=self.reader, created_at=self.clock(),
                _commit=lambda operation: self._batch(context, 'archived-constraints', 'SOURCE04', operation, count=79,
                    status='ARCHIVED_ACCEPTED'))
            current = self.constraint_store.current()
        from .models import PurchaseConstraintObservation
        facts = {r.share_code: r for r in PurchaseConstraintObservation.objects.filter(snapshot_version=current.snapshot_version)}
        refs = [dict(kind='constraint', id=str(r.pk)) for r in facts.values()]
        items, evidence, requested, received = [], [], 0, 0
        today = started.astimezone(ZoneInfo('Asia/Shanghai')).date()
        checkpoint = date.fromisoformat(_catalog['archived_checkpoint'])
        for parent, target in _catalog['parents'].items():
            captured = []
            try:
                rows, total = [], None
                for offset in range(0, 80, 20):
                    requested += 1
                    request = EIDRequest.fc(parent, checkpoint, today, offset)
                    source, response = self._fetch(context, request, 'eid-fc-' + parent); received += 1
                    ev = self._archive(source, response, request); evidence.append(ev); captured.append(ev)
                    page = json.loads(response.body)
                    if (type(page.get('aaData')) is not list or type(page.get('iTotalRecords')) is not int
                        or page['iTotalRecords'] != page.get('iTotalDisplayRecords') or not 0 <= page['iTotalRecords'] <= 80
                        or len(page['aaData']) > 20):
                        raise ValueError('INCOMPLETE_FC_CATALOG')
                    if total is not None and total != page['iTotalRecords']: raise ValueError('FC_CHANGED_DURING_PAGINATION')
                    total = page['iTotalRecords']; rows.extend(page['aaData'])
                    if len(rows) >= total: break
                    if len(page['aaData']) != 20: raise ValueError('INCOMPLETE_FC_CATALOG')
                if len(rows) != total or len({str(r.get('uploadInfoId')) for r in rows}) != len(rows):
                    raise ValueError('INCOMPLETE_FC_CATALOG')
                validate_fc_catalog(parent, rows)
                for code in target['share_codes']:
                    fact = facts[code]
                    items.append(self._item(code, 'UNCHANGED_RECONFIRMED', day=fact.source_date,
                        evidence=captured, refs=[dict(kind='constraint', id=str(fact.pk))], reason='ORIGINAL_FACT_DATES_RETAINED'))
            except (ValueError, httpx.HTTPError, PermissionError, KeyError):
                for code in target['share_codes']:
                    fact = facts[code]
                    items.append(self._item(code, 'FAILED', day=fact.source_date,
                        refs=[dict(kind='constraint', id=str(fact.pk))], reason='UNKNOWN_ANNOUNCEMENT_OR_INCOMPLETE_CATALOG'))
        return self._finish(context, 'SOURCE04', started, items, evidence, refs, requested=requested, received=received)
