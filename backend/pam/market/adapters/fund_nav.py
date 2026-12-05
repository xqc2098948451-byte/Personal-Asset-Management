"""Official held-fund NAV parsing and atomic protected publication, without scheduler."""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import re
from uuid import uuid4
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

import httpx
import xlrd
from django.db import connection

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.market.contracts import NAV, canonical, from_payload
from pam.market.evidence import archive
from pam.market.funds import (MORGAN_IDENTITIES, NAV_CONTRACTS, NAV_SOURCES, PARSER_VERSION, SOURCE_REVIEW_SHA256,
                              require_contract)
from pam.market.http import PublicHTTP
from pam.market.models import (ActiveScope, EvidenceParse, FundMetadataRevision, MarketSource,
    Observation, PinRelease, RawMarketEvidence, RetentionPin, SourceAdmission, SourceValidationRecord)
from pam.market.observations import correction_predecessors, record_attempt, select_latest
from pam.market.registry import SourceRegistry, register_source
from pam.market.retention import _pin_rows
from pam.market.guards import _permit

OWNER = 'wu013-fund-nav'
_PUBLIC_NAV_CLIENT = PublicHTTP(SourceRegistry(NAV_SOURCES), max_attempts=1)
# A reviewed full deadline map is required; no production calendar has been admitted.
ADMITTED_NAV_CALENDARS = frozenset()

@dataclass(frozen=True)
class ParsedNAV:
    nav: NAV
    locator: str

@dataclass(frozen=True)
class NAVResult:
    status: str
    reason: str
    nav: NAV | None = None
    rows: tuple = ()
    metadata: object | None = None
    changed: bool = False
    publication: str | None = None
    capture: RawMarketEvidence | None = None

@dataclass(frozen=True)
class DisclosureSchedule:
    """Explicit complete per-NAV-date deadlines, reviewed against the selected fund rule.

    Trading/valuation/working days and year-end exceptions cannot share a guessed T+n.
    Dates/deadlines come from an independently admitted complete calendar revision.
    """
    identifier: str
    version: str
    timezone: str
    contract_hash: str
    coverage_start: date
    coverage_end: date
    deadlines: tuple[tuple[date, datetime], ...]

def schedule_digest(schedule):
    if (not isinstance(schedule, DisclosureSchedule) or not schedule.identifier or not schedule.version
            or type(schedule.coverage_start) is not date or type(schedule.coverage_end) is not date
            or schedule.coverage_start > schedule.coverage_end or not isinstance(schedule.deadlines, tuple)
            or not schedule.deadlines):
        raise ValueError('A complete explicit fund disclosure schedule is required.')
    ZoneInfo(schedule.timezone)
    seen = set()
    values = []
    for day, deadline in schedule.deadlines:
        require_utc(deadline)
        if (type(day) is not date or day in seen or not schedule.coverage_start <= day <= schedule.coverage_end
                or deadline.astimezone(ZoneInfo(schedule.timezone)).date() < day):
            raise ValueError('Invalid/duplicate disclosure deadline.')
        seen.add(day)
        values.append((day.isoformat(),deadline.isoformat()))
    return sha256(canonical(dict(identifier=schedule.identifier, version=schedule.version,
        timezone=schedule.timezone, contract_hash=schedule.contract_hash,
        coverage_start=schedule.coverage_start.isoformat(), coverage_end=schedule.coverage_end.isoformat(),
        deadlines=sorted(values))).encode()).hexdigest()

def _freshness(nav, contract, now, schedule):
    try:
        valid = (schedule_digest(schedule) in ADMITTED_NAV_CALENDARS
            and schedule.identifier == contract.spec.calendar_id and schedule.timezone == contract.spec.timezone
            and schedule.contract_hash == contract.digest
            and schedule.coverage_start <= nav.as_of_date <= now.astimezone(ZoneInfo(schedule.timezone)).date() <= schedule.coverage_end)
        if not valid:
            raise ValueError()
        due = [day for day, deadline in schedule.deadlines if deadline <= now]
        if nav.as_of_date not in {day for day, _ in schedule.deadlines}:
            raise ValueError()
        return ('STALE','DISCLOSURE_OVERDUE') if due and nav.as_of_date < max(due) else ('FRESH','WITHIN_DISCLOSURE_WINDOW')
    except (ValueError, TypeError, AttributeError):
        return 'STALE','CALENDAR_UNKNOWN'

def _one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError('Official field missing or ambiguous.')
    return matches[0]

def _date(text):
    if re.fullmatch(r'\d{8}', text):
        text = f'{text[:4]}-{text[4:6]}-{text[6:]}'
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text) is None:
        raise ValueError('An explicit NAV business date is required.')
    return date.fromisoformat(text)

def _value(text):
    if not isinstance(text, str) or re.fullmatch(r'\d+(?:\.\d+)?', text) is None or len(text) > 64:
        raise ValueError('Invalid official NAV decimal.')
    return Decimal(text)

def parse_nav(contract, body, *, observed_on):
    from pam.market.gold_nav import PARSER as GOLD_PARSER, parse_nav as parse_gold_nav
    if contract.parser == GOLD_PARSER:
        return parse_gold_nav(contract, body, observed_on=observed_on)
    require_contract(contract)
    if not isinstance(body, bytes) or not body or len(body) > contract.spec.max_bytes:
        raise ValueError('NAV response is missing/oversized.')
    if contract.parser == 'SOUTH_BIFF8':
        try:
            book = xlrd.open_workbook(file_contents=body, on_demand=True, formatting_info=False)
            if book.biff_version != 80 or book.nsheets != 1:
                raise ValueError('Unexpected South workbook identity.')
            sheet = book.sheet_by_index(0)
            if [sheet.cell_value(0,i) for i in range(4)] != ['截止时间','份额净值(元)','份额累计净值(元)','日涨跌幅(%)']:
                raise ValueError('South NAV header/unit mismatch.')
            rows = [(str(sheet.cell_value(i,0)),str(sheet.cell_value(i,1)),str(sheet.cell_value(i,2)))
                    for i in range(1,sheet.nrows)]
            if not rows or len(rows) != len({_date(r[0]) for r in rows}):
                raise ValueError('South NAV date rows missing/duplicated.')
            # Validate every dated row before selecting, including future/invalid values.
            for day, unit, cumulative in rows:
                NAV(contract.code,contract.share_class,contract.currency,_date(day),_value(unit),_value(cumulative)).validate(observed_on)
            day,unit,cumulative = max(rows,key=lambda r:_date(r[0]))
            locator = 'BIFF8 sheet0 dated row / 截止时间 / 份额净值(元) / 份额累计净值(元)'
        except (xlrd.XLRDError, IndexError, TypeError, UnicodeError) as exc:
            raise ValueError('Invalid South NAV workbook.') from exc
    elif contract.parser == 'MORGAN_XML':
        if re.search(br'<!\s*(?:DOCTYPE|ENTITY)', body, re.I):
            raise ValueError('XML declarations/entities are outside the NAV schema.')
        try:
            root = ET.fromstring(body)
            rows = [row.attrib for row in root.iter('Fund') if row.attrib.get('FundCode') == contract.code]
            if not rows or len(rows) != len({_date(r['FundDate']) for r in rows}):
                raise ValueError('Morgan exact-code date rows missing/duplicated.')
            for r in rows:
                if (r.get('FundName'),r.get('FundType')) != MORGAN_IDENTITIES[contract.code]:
                    raise ValueError('Morgan official share/currency/type identity contradicts the admitted exact alias.')
                NAV(contract.code,contract.share_class,contract.currency,_date(r['FundDate']),
                    _value(r['NetValue']),_value(r['TotalNetValue'])).validate(observed_on)
            latest = max(rows,key=lambda r:_date(r['FundDate']))
            day,unit,cumulative = latest['FundDate'],latest['NetValue'],latest['TotalNetValue']
            locator = f'XML Fund[@FundCode={contract.code}]/FundDate/NetValue/TotalNetValue'
        except (ET.ParseError,KeyError,TypeError) as exc:
            raise ValueError('Invalid Morgan NAV XML schema.') from exc
    else:
        try:
            text = body.decode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise ValueError('Invalid official HTML encoding.') from exc
        if contract.code not in text:
            raise ValueError('HTML does not identify the exact admitted fund.')
        if contract.parser == 'EFUND_HTML':
            script_code = _one(r'\bvar\s+fundCode\s*=\s*"(\d{6})"\s*;',text)
            field_code = _one(r'<td[^>]*class="[^"]*\bfundcode\b[^"]*"[^>]*data-fundCode="(\d{6})"[^>]*>\s*(\d{6})\s*</td>',text)
            if script_code != contract.code or any(code != contract.code for code in field_code):
                raise ValueError('E Fund primary product identity differs from the exact requested share.')
            if '单位净值(元)' not in text or '累计净值(元)' not in text:
                raise ValueError('E Fund NAV unit labels changed.')
            unit = _one(r'<div id="net-today"[^>]*>\s*([0-9.]+)\s*</div>',text)
            cumulative = _one(r'<div id="net-totsl"[^>]*>\s*([0-9.]+)\s*</div>',text)
            day = _one(r'<span class="nav-update">\s*(\d{4}-\d{2}-\d{2})\s*</span>',text)
            table = _one(r'<tbody id="navTBody">(.*?)</tbody>',text)
            first = re.match(r'\s*<tr[^>]*>(.*?)</tr>', table,re.S)
            cells = re.findall(r'<td[^>]*>\s*([^<]+)\s*</td>',first.group(1)) if first else []
            if len(cells) != 5 or tuple(c.strip() for c in (cells[0],cells[1],cells[3])) != (day,unit,cumulative):
                raise ValueError('E Fund current panel/history mismatch.')
            locator = '#net-today/#net-totsl/.nav-update and #navTBody first row'
        else:
            if _one(r'<td id="fundCode">\s*(\d{6})\s*</td>',text) != contract.code:
                raise ValueError('Fullgoal primary product identity mismatch.')
            panel = _one(r'<div class="pd_intro_data"[^>]*>(.*?)<div class="tit_flex_box"',text)
            day,unit = _one(r'单位净值\((\d{4}-\d{2}-\d{2})\)</p><div[^>]*><strong[^>]*>([0-9.]+)</strong>',panel)
            cumulative = _one(r'累计净值</p><div[^>]*><strong[^>]*>([0-9.]+)</strong>',panel)
            if not re.search(r'<td[^>]*>'+re.escape(day)+r'</td><td[^>]*>'+re.escape(unit)+r'</td><td[^>]*>'+re.escape(cumulative)+r'</td>',text):
                raise ValueError('Fullgoal current panel/history mismatch.')
            locator = '.pd_intro_data dated unit/cumulative NAV and matching history row'
    nav = NAV(contract.code,contract.share_class,contract.currency,_date(day),_value(unit),_value(cumulative))
    nav.validate(observed_on)
    return ParsedNAV(nav,locator)

def publish_observed_nav(source, evidence, contract, nav, manager, *, previous=None,
                         created_at=None, scoped_retirement=False):
    """Append a source observation within the caller's fenced write transaction."""
    if previous is None:
        previous = select_latest(source.pk, contract.key)
    payload = nav.payload()
    digest = sha256(canonical(payload).encode()).hexdigest()
    siblings = list(Observation.objects.filter(source=source, semantic_key=contract.key,
                                               as_of_date=nav.as_of_date))
    row = next((item for item in siblings if item.payload_hash == digest), None)
    inserted = row is None
    if inserted:
        timestamps = {} if created_at is None else {'created_at': created_at}
        row = Observation.objects.create(
            source=source, evidence=evidence, kind='nav', retention_class='B',
            semantic_key=contract.key, as_of_date=nav.as_of_date,
            calendar_id=contract.spec.calendar_id, source_timezone=contract.spec.timezone,
            payload=payload, payload_hash=digest,
            nav_revision=max((item.nav_revision for item in siblings), default=-1) + 1,
            **timestamps,
        )
    EvidenceParse.objects.create(evidence=evidence, observation_identity=row.pk)
    ActiveScope.objects.get_or_create(owner_id=OWNER, source=source, semantic_key=contract.key,
        defaults={'reference': f'NAV_SCOPE:{source.pk}:{contract.key}'})
    selection = select_latest(source.pk, contract.key)
    manager._protect_current(selection.rows, conflict=selection.status == 'CONFLICT')
    if scoped_retirement:
        manager._retire_superseded(affected_rows=(*previous.rows, *siblings))
    else:
        manager._retire_superseded()
    previous_day = max((item.as_of_date for item in previous.rows), default=date.min)
    SourceValidationRecord.objects.create(
        source=source, evidence=evidence, access_success=True, parse_success=True,
        new_data_date=row.as_of_date if row.as_of_date > previous_day and selection.status == 'ACCEPTED' else None,
        validation_status='NOT_VALIDATED',
    )
    return row, selection.status, previous_day, inserted


def publish_detail_nav(code, nav, body, response, *, contract, parser_version, store,
                       manager, write_guard, identity_error, commit=run_short_write,
                       archive_guard=None, before_publish=None, archive_response=archive):
    """Stage the exact response before publishing its typed share NAV."""
    if (nav.instrument, nav.share_class, nav.currency) != (code, contract.share_class, 'CNY'):
        raise ValueError(identity_error)

    def register():
        write_guard()
        return register_source(contract.spec)

    source = commit(register)
    evidence = archive_response(source, store, body, fetched_at=response.fetched_at,
        mime_type=response.headers['content-type'], request_path=contract.spec.paths[0],
        parser_version=parser_version, as_of_date=nav.as_of_date,
        write_guard=archive_guard, _commit=commit)

    def save():
        write_guard()
        created_at = before_publish() if before_publish is not None else None
        row, status, _, _ = publish_observed_nav(
            source, evidence, contract, nav, manager, created_at=created_at)
        return row, status

    return commit(save)


class FundNAVAdapter:
    def __init__(self, store, owners, *, client=None, validation_mode='LEGACY_VALIDATION_V1'):
        if type(validation_mode) is not str or validation_mode not in ('LEGACY_VALIDATION_V1', 'NORMAL_V2'):
            raise ValueError('Unknown NAV validation mode.')
        self._validation_mode = validation_mode
        self.store, self.owners = store, owners
        # The same client shares budgets across both E Fund/Morgan exact scopes.
        self.client = client if client is not None else _PUBLIC_NAV_CLIENT
        self.validation_active = True
        owners.register(OWNER, self._resolve)

    def _resolve(self, reference):
        if reference == '__protection_scope__' or reference.startswith('NAV_SCOPE:'):
            return True
        if reference.startswith('NAV_CURRENT:'):
            try:
                row = Observation.objects.get(pk=reference.removeprefix('NAV_CURRENT:'))
            except (Observation.DoesNotExist,ValueError):
                return None
            latest = select_latest(row.source_id,row.semantic_key)
            # An old-date unresolved conflict remains protected until its own correction.
            siblings = list(Observation.objects.filter(source_id=row.source_id,semantic_key=row.semantic_key,as_of_date=row.as_of_date))
            superseded = correction_predecessors(siblings)
            active = [r for r in siblings if r.pk not in superseded]
            # A surviving middle edge keeps an older retained predecessor
            # inactive. Removing it while both endpoints exist would revive
            # that predecessor. This dependency needs the row, not its body.
            bridge = row.previous_identity in {r.pk for r in siblings} and row.pk in superseded
            conflict = len({r.payload_hash for r in active}) > 1
            return bridge or row.pk in {r.pk for r in latest.rows} or (conflict and row.pk in {r.pk for r in active})
        if reference.startswith('SOURCE01_VALIDATION:'):
            # Normal runtime cannot retire an existing formal validation window.
            if self._validation_mode == 'NORMAL_V2':
                return True
            return self.validation_active
        return None

    def _protect_current(self, rows, *, conflict):
        released = PinRelease.objects.values_list('group',flat=True)
        pin_class = 'UNRESOLVED_CONFLICT' if conflict else 'LATEST_ACCEPTED_FALLBACK'
        for row in rows:
            reference = f'NAV_CURRENT:{row.pk}'
            if not RetentionPin.objects.filter(owner_id=OWNER,reference=reference,pin_class=pin_class,
                target_kind='observation',target_identity=str(row.pk)).exclude(group__in=released).exists():
                _pin_rows(OWNER,reference,[row.pk],pin_class,'Exact current/fallback/conflict NAV',True,False,None,uuid4())

    def _retire_superseded(self, *, affected_rows=None):
        released = PinRelease.objects.values_list('group',flat=True)
        pins = RetentionPin.objects.filter(owner_id=OWNER,reference__startswith='NAV_CURRENT:',
                                          target_kind='observation').exclude(group__in=released)
        if affected_rows is not None:
            pins = pins.filter(reference__in={f'NAV_CURRENT:{row.pk}' for row in affected_rows})
        for pin in pins:
            if self._resolve(pin.reference) is False:
                with _permit(('release',pin.group.hex)):
                    PinRelease.objects.get_or_create(group=pin.group,defaults=dict(owner_id=OWNER,
                        reason='Exact NAV dependency superseded; current/other-owner protections rechecked by retention service'))

    def _source(self, contract):
        require_contract(contract)
        source = register_source(contract.spec)
        def save():
            row = SourceAdmission.objects.filter(source=source).first()
            if not row:
                row = SourceAdmission.objects.create(source=source, contract_hash=contract.digest,
                    review_sha256=SOURCE_REVIEW_SHA256, reviewed_candidate='0548ce8f3a5417c80543c888fda5f1a92250489e')
            row.clean()
            return source
        return run_short_write(save)

    def current(self, code, *, now, calendar=None):
        require_utc(now)
        contract = require_contract(NAV_CONTRACTS[code])
        source = self._source(contract)
        def capture():
            selection = select_latest(source.pk,contract.key)
            if not selection.rows:
                return NAVResult('MISSING','NO_ACCEPTED_OBSERVATION')
            rows = selection.rows
            for row in rows:
                row.clean()
            self._protect_current(rows,conflict=selection.status == 'CONFLICT')
            metadata = FundMetadataRevision.objects.filter(source=source,code=code).order_by('-created_at','id').first()
            if metadata:
                metadata.clean()
            if selection.status == 'CONFLICT':
                return NAVResult('CONFLICT','UNRESOLVED_CONFLICT',rows=rows,metadata=metadata)
            nav = from_payload('nav',rows[0].payload)
            status,reason = _freshness(nav,contract,now,calendar)
            return NAVResult(status,reason,nav,rows,metadata)
        return run_short_write(capture)

    def refresh(self, code, *, now, correction_of=None, calendar=None, _commit=None, _on_error=None):
        require_utc(now)
        contract = require_contract(NAV_CONTRACTS[code])
        source = self._source(contract)
        access = False
        try:
            response = self.client.get(contract.spec.identifier,contract.spec.paths[0])
            access = True
            if response.url != f'https://{contract.spec.host}{contract.spec.paths[0]}' or response.headers['content-type'] not in contract.spec.mime_types:
                raise ValueError('Response is outside the admitted literal NAV target/MIME.')
            require_utc(response.fetched_at)
            if response.fetched_at > utc_now():
                raise ValueError('Response fetch time is in the future.')
            parsed = parse_nav(contract,response.body,observed_on=min(now.astimezone(ZoneInfo(contract.spec.timezone)).date(),
                response.fetched_at.astimezone(ZoneInfo(contract.spec.timezone)).date()))
        except (ValueError, httpx.HTTPError,KeyError) as exc:
            record_attempt(source,access_success=access)
            if _on_error is not None:
                _on_error(exc)
            old = self.current(code,now=now,calendar=calendar)
            return NAVResult('CONFLICT' if old.status == 'CONFLICT' else 'STALE' if old.nav else 'MISSING',
                             'UNRESOLVED_CONFLICT' if old.status == 'CONFLICT' else 'REFRESH_FAILED',old.nav,old.rows,old.metadata)
        ev = archive(source,self.store,response.body,fetched_at=response.fetched_at,
            mime_type=response.headers['content-type'],request_path=contract.spec.paths[0],
            parser_version=PARSER_VERSION,as_of_date=parsed.nav.as_of_date)
        digest = sha256(canonical(parsed.nav.payload()).encode()).hexdigest()
        def publish():
            if not connection.in_atomic_block:
                raise ValueError('NAV publication requires the publishing transaction.')
            source.refresh_from_db()
            SourceAdmission.objects.get(source=source).clean()
            ev.body.refresh_from_db()
            if ev.body.availability != 'PRESENT':
                raise ValueError('Publication requires an intact present body.')
            if correction_of:
                previous = Observation.objects.get(pk=correction_of)
                if (previous.source_id,previous.semantic_key,previous.as_of_date) != (source.pk,contract.key,parsed.nav.as_of_date):
                    raise ValueError('NAV correction cannot cross source/identity/date.')
            before = select_latest(source.pk,contract.key)
            siblings = list(Observation.objects.filter(source=source,semantic_key=contract.key,as_of_date=parsed.nav.as_of_date))
            superseded = correction_predecessors(siblings)
            matches = [r for r in siblings if r.payload_hash == digest and r.pk not in superseded
                       and (correction_of is None or r.previous_identity == correction_of)]
            row = max(matches,key=lambda r:r.nav_revision) if matches else None
            revision = max((r.nav_revision for r in siblings),default=-1)+1
            row = row or Observation.objects.create(source=source,evidence=ev,kind='nav',retention_class='B',
                semantic_key=contract.key,as_of_date=parsed.nav.as_of_date,calendar_id=contract.spec.calendar_id,
                source_timezone=contract.spec.timezone,payload=parsed.nav.payload(),payload_hash=digest,
                previous_identity=correction_of,nav_revision=revision)
            EvidenceParse.objects.create(evidence=ev,observation_identity=row.pk)
            mh = sha256(canonical(contract.metadata).encode()).hexdigest()
            FundMetadataRevision.objects.get_or_create(source=source,code=code,share_class=contract.share_class,
                currency=contract.currency,payload_hash=mh,defaults=dict(admission=SourceAdmission.objects.get(source=source),
                    evidence=ev,payload=contract.metadata))
            scope_ref = f'NAV_SCOPE:{source.pk}:{contract.key}'
            if not ActiveScope.objects.filter(owner_id=OWNER,source=source,semantic_key=contract.key).exists():
                ActiveScope.objects.create(owner_id=OWNER,source=source,semantic_key=contract.key,reference=scope_ref)
            if self._validation_mode == 'LEGACY_VALIDATION_V1' and self.validation_active:
                validation_group = uuid4()
                _pin_rows(OWNER,f'SOURCE01_VALIDATION:{source.pk}',[row.pk],'SOURCE_VALIDATION',
                    'Full effective SOURCE01 implementation/RC validation window',True,False,None,validation_group)
                # Dedup may reuse a row backed by an earlier body. Pin THIS collection too.
                template = RetentionPin.objects.get(group=validation_group,target_kind='observation')
                RetentionPin.objects.create(group=template.group,owner_id=OWNER,reference=template.reference,
                    pin_class='SOURCE_VALIDATION',reason='This exact collected body',target_kind='body',target_identity=ev.body_id,
                    durable=True,policy_version=template.policy_version,protection_version=template.protection_version)
            selected = select_latest(source.pk,contract.key)
            conflict = selected.status == 'CONFLICT'
            self._protect_current(selected.rows,conflict=conflict)
            self._retire_superseded(affected_rows=(*before.rows, *siblings))
            previous_day = max((r.as_of_date for r in before.rows), default=date.min)
            newest = row.as_of_date > previous_day
            SourceValidationRecord.objects.create(source=source,evidence=ev,access_success=True,parse_success=True,
                new_data_date=row.as_of_date if newest and not conflict else None,validation_status='NOT_VALIDATED')
            changed = not before.rows or any(r.payload_hash != digest or r.as_of_date != row.as_of_date for r in before.rows)
            publication = ('NAV_LATEST_ADVANCED' if newest else
                           'NAV_HISTORICAL_BACKFILL' if row.as_of_date < previous_day and not siblings else
                           'NAV_OLDER_DATE_RETURNED' if row.as_of_date < previous_day else 'NAV_UNCHANGED_RECHECK')
            return changed, publication
        changed, publication = (_commit(publish, data_date=parsed.nav.as_of_date) if _commit is not None
                                else run_short_write(publish))
        result = self.current(code,now=now,calendar=calendar)
        return NAVResult(result.status, result.reason, result.nav, result.rows, result.metadata, changed, publication, ev)
