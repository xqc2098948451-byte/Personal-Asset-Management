"""CNY expansion through the existing SOURCE01/02/04 jobs and shared budgets."""
from contextlib import ExitStack
from datetime import date, timedelta
from decimal import InvalidOperation
from hashlib import sha256
import json
from time import sleep
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
import httpx

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from pam.jobs import collection_context
from pam.jobs.lease import LeaseUnavailable, ProcessLock
from pam.jobs.scheduler import JobOutcome
from .confirmed_funds import (ConfirmedFundCollectors, catalog, confirmed_nav_codes,
    parse_eid_nav, _detail_nav)
from .contracts import canonical
from .eid_transport import EIDHTTP, EIDRequest, LiveEIDRequest
from .evidence import archive
from .http import PublicResponse
from .fund_live_nav import nav_targets, resolve_live_nav_contract, parse_live_nav, PARSER_VERSION as NAV_PARSER
from .fund_disclosure_store import (VERSION, live_spec, publish_metadata, publish_announcement)
from .fund_announcements import related_title
from .funds import NAV_CONTRACTS
from .models import (FundDisclosure, RawMarketEvidence, Observation, EvidenceParse, ActiveScope, SourceValidationRecord,
    PurchaseConstraintObservation)
from .observations import select_latest
from .registry import register_source

ERRORS = (ValueError, ValidationError, httpx.HTTPError, PermissionError, KeyError, InvalidOperation)


def cny_codes(parent):
    data = catalog()
    return [c for c in data['parents'][parent]['share_codes'] if data['shares'][c]['currency']=='CNY']


def validate_catalog(parent, rows, *, today):
    data = catalog()
    if parent not in data['parents'] or type(rows) is not list or len(rows)>80:
        raise ValueError('Exact bounded official catalog required.')
    ids = set()
    for row in rows:
        if (type(row) is not dict or row.get('fundCode')!=parent
            or str(row.get('fundId'))!=data['parents'][parent]['fund_id']
            or type(row.get('reportName')) is not str or not 0<len(row['reportName'])<2048
            or str(row.get('uploadInfoId')) in ids or not str(row.get('uploadInfoId','')).isdigit()
            or row.get('tableName') not in ('PDF','HTML')
            or date.fromisoformat(row['reportSendDate'])>today):
            raise ValueError('Catalog identity/date/document differs.')
        LiveEIDRequest.document(parent,str(row['uploadInfoId']))
        ids.add(str(row['uploadInfoId']))
    return rows


def validate_live_request_binding(evidence, request, source_id):
    from .fund_disclosure_store import spec_dict
    identifier=evidence.source.identifier
    if identifier.startswith('official-live-nav-'):
        contract=resolve_live_nav_contract(identifier.removeprefix('official-live-nav-'))
        route=contract.metadata['route']
        if (source_id!='SOURCE01' or evidence.source.spec!=spec_dict(contract.spec)
            or evidence.parser_version!=NAV_PARSER
            or (request.kind,request.code)!=('detail',contract.metadata['parent_code'])and route=='DETAIL_HTML'
            or (request.kind,request.code)!=('nav',contract.code)and route=='JSON_QUERY'):
            raise ValueError('Exact CNY NAV request/raw contract differs.')
    else:
        kind={'detail':'METADATA','fc':'CATALOG','document':'ANNOUNCEMENT'}[request.kind]
        if (source_id not in {'METADATA':('SOURCE01','SOURCE02'),'CATALOG':('SOURCE04',),'ANNOUNCEMENT':('SOURCE04',)}[kind]
            or evidence.source.spec!=spec_dict(live_spec(kind,request.code))or evidence.parser_version!=VERSION):
            raise ValueError('Exact current disclosure request/raw contract differs.')
    if evidence.request_path!=request.path:raise ValueError('Live request/raw path differs.')


class LiveFundCollectors(ConfirmedFundCollectors):
    def _fetch(self, context, request, identifier=None):
        self.scope_checker(context,'wire'); self.wire_requested += 1
        response = self.client.get(request,guard=lambda:self.scope_checker(context,'wire'))
        now=self.clock();require_utc(response.fetched_at)
        if (response.url not in (request.url,request.url.replace('https://','http://',1))
            or not self._batch_started<=response.fetched_at<=now):
            raise ValueError('Exact live request/capture differs.')
        self.wire_received += 1
        if request.kind=='nav':
            spec=resolve_live_nav_contract(request.code).spec
        else:
            kind={'detail':'METADATA','fc':'CATALOG','document':'ANNOUNCEMENT'}[request.kind]
            spec=live_spec(kind,request.code)
        return run_short_write(lambda:register_source(spec)),response

    def _begin(self, context, source_id):
        self.wire_requested=self.wire_received=0;self.detail_cache={}
        return super()._begin(context,source_id)

    def _archive(self, source, response, request, *, day=None):
        if source.identifier.startswith('eid-nav-'):
            parser='EID_EXACT_NAV_V1'
        elif source.identifier.startswith('official-live-nav-'):
            parser=NAV_PARSER
        else:parser=VERSION
        ev=archive(source,self.store,response.body,fetched_at=response.fetched_at,
            mime_type=response.headers['content-type'],request_path=request.path,parser_version=parser,as_of_date=day)
        self._remember_request(ev, request, response.url.partition(':')[0])
        return ev

    def _remember_request(self, ev, request, scheme):
        self._requests.append(dict(evidence_id=str(ev.pk),request_sha256=request.digest,kind=request.kind,
            code=request.code,start=request.start.isoformat()if request.start else None,
            end=request.end.isoformat()if request.end else None,offset=request.offset,scheme=scheme))

    def _slot_detail(self, context, request):
        worker = collection_context.current()
        with ExitStack() as stack:
            if worker and worker[0] in ('fund-nav', 'fund-metadata') and isinstance(self.client, EIDHTTP) and self.client.scheme == 'http':
                path = self.store.root.parent / f'eid-detail-{request.code}.lock'
                if path.is_symlink():
                    raise ValueError('EID_DETAIL_LOCK_PATH')
                while True:
                    collection_context.check()
                    try:
                        stack.enter_context(ProcessLock(path))
                        break
                    except LeaseUnavailable:
                        sleep(0.05)
                self.scope_checker(context, 'wire')
                spec = live_spec('METADATA', request.code)
                ev = RawMarketEvidence.objects.filter(source__identifier=spec.identifier, source__version=spec.version,
                    request_path=request.path, parser_version=VERSION, as_of_date__isnull=True,
                    body__availability='PRESENT', fetched_at__gte=worker[1], fetched_at__lte=self.clock()
                    ).select_related('source', 'body').order_by('-fetched_at', '-pk').first()
                if ev:
                    try:
                        ev.clean()
                        validate_live_request_binding(ev, request, 'SOURCE01')
                        body = self.store.read(ev.body_id)
                    except (ValueError, ValidationError):
                        pass
                    else:
                        scheme = self.client.scheme
                        self._remember_request(ev, request, scheme)
                        return PublicResponse(body, {'content-type': ev.mime_type},
                            request.url.replace('https://', scheme + '://', 1), ev.fetched_at), ev
            source, response = self._fetch(context, request)
            return response, self._archive(source, response, request)

    def _detail(self, context, parent, evidence):
        if parent not in self.detail_cache:
            request=LiveEIDRequest.detail(parent)
            response, ev = self._slot_detail(context, request)
            evidence.append(ev)
            self.detail_cache[parent]=(request,response,ev)
        return self.detail_cache[parent]

    def _publish_nav(self, context, contract, nav, source, ev):
        before=select_latest(source.pk,contract.key)
        payload = nav.payload()
        digest = sha256(canonical(payload).encode()).hexdigest()
        def save():
            previous = select_latest(source.pk, contract.key)
            siblings=list(Observation.objects.filter(source=source,semantic_key=contract.key,as_of_date=nav.as_of_date))
            row=next((r for r in siblings if r.payload_hash==digest),None)
            if row is None:
                row=Observation.objects.create(source=source,evidence=ev,kind='nav',retention_class='B',
                    semantic_key=contract.key,as_of_date=nav.as_of_date,calendar_id=contract.spec.calendar_id,
                    source_timezone='Asia/Shanghai',payload=payload,payload_hash=digest,
                    nav_revision=max((r.nav_revision for r in siblings),default=-1)+1)
            EvidenceParse.objects.create(evidence=ev,observation_identity=row.pk)
            ActiveScope.objects.get_or_create(owner_id='wu013-fund-nav',source=source,semantic_key=contract.key,
                defaults={'reference':f'NAV_SCOPE:{source.pk}:{contract.key}'})
            selection=select_latest(source.pk,contract.key)
            self.manager._protect_current(selection.rows,conflict=selection.status=='CONFLICT')
            self.manager._retire_superseded(affected_rows=(*previous.rows, *siblings))
            newest=row.as_of_date>max((r.as_of_date for r in previous.rows),default=date.min)
            SourceValidationRecord.objects.create(source=source,evidence=ev,access_success=True,parse_success=True,
                new_data_date=row.as_of_date if newest and selection.status!='CONFLICT'else None,validation_status='NOT_VALIDATED')
            return row
        row=self._batch(context,'nav:'+contract.code,'SOURCE01',save,day=nav.as_of_date)
        if select_latest(source.pk,contract.key).status=='CONFLICT':raise ValueError('NAV_CONFLICT')
        return row,not before.rows or any(r.payload_hash!=row.payload_hash or r.as_of_date!=row.as_of_date for r in before.rows)

    def nav(self, context):
        from pam.jobs.collection_diagnostics import request_item, source_result, stage
        codes=context.config.get('codes')
        if type(codes)is not list or tuple(sorted(codes))!=tuple(c.code for c in nav_targets()):
            raise ValueError('Exact58 CNY codes required before any wire request.')
        worker = collection_context.current()
        if worker and worker[0] == 'fund-nav':
            from .collection_reports import make_collection_report
            from .nav_collection_scope import active_nav_codes
            self.scope_checker(context, 'callback')
            from pam.jobs import weekly_fund_policy as weekly
            if weekly.active_at(worker[1]):
                from .nav_collection_scope import scheduled_nav_codes
                active = scheduled_nav_codes(context,owner_ids=self.collection_owner_ids, slot=worker[1])
            else:
                active = active_nav_codes()
            codes = [code for code in codes if code in active]
            if not codes:
                if self.reporter is not None:
                    self.reporter(context, make_collection_report(context, 'SOURCE01', 'SKIPPED',
                        attempted_at=self.clock(), reason='NO_ACTIVE_NAV_TARGETS'))
                return JobOutcome(True)
        started = self._begin(context, 'SOURCE01')
        if started is None:
            return JobOutcome(True)
        from .http import PublicHTTP
        from .registry import SourceRegistry
        self.manager.client=PublicHTTP(SourceRegistry(tuple(c.spec for c in NAV_CONTRACTS.values())),
            max_attempts=1,request_guard=lambda:self.scope_checker(context,'wire'))
        items,evidence,refs=[],[],[];manager_requested=manager_received=0
        day=started.astimezone(ZoneInfo('Asia/Shanghai')).date()
        for code in codes:
            contract=resolve_live_nav_contract(code)
            try:
                if code in NAV_CONTRACTS:
                    manager_requested+=1
                    with request_item(code):
                        result=self.manager.refresh(code,now=self.clock(),_commit=lambda operation,data_date=None,c=code:
                            self._batch(context,'nav:'+c,'SOURCE01',operation,day=data_date))
                    if result.reason=='REFRESH_FAILED'or result.status=='CONFLICT':raise ValueError('MANAGER_NAV_FAILED')
                    manager_received+=1
                    evs=list(RawMarketEvidence.objects.filter(evidenceparse__observation_identity__in=[r.pk for r in result.rows],fetched_at__gte=started))
                    if not evs:raise ValueError('NO_ACTUAL_CAPTURE')
                    evidence.extend(evs);current_refs=[dict(kind='nav',id=str(r.pk))for r in result.rows];refs.extend(current_refs)
                    items.append(self._item(code,'PUBLISHED'if result.changed else'UNCHANGED_RECONFIRMED',
                        day=result.nav.as_of_date,evidence=evs,refs=current_refs));continue
                parent=catalog()['shares'][code]['parent_code']
                confirmed = code in confirmed_nav_codes()
                use_detail = not confirmed and contract.metadata['route'] == 'DETAIL_HTML'
                detail_required = confirmed or use_detail
                if detail_required:
                    detail_request, detail, detail_ev = self._detail(context, parent, evidence)
                if use_detail:
                    request,response=detail_request,detail
                    source=run_short_write(lambda:register_source(contract.spec))
                    with request_item(code), stage('parse', default_error='VALIDATION'):
                        nav=parse_live_nav(contract,response.body,observed_on=day).nav
                else:
                    request=LiveEIDRequest.nav(code,day-timedelta(days=30),day)
                    source,response=self._fetch(context,request)
                    raw=self._archive(source,response,request);evidence.append(raw)
                    with request_item(code), stage('parse', default_error='VALIDATION'):
                        nav=(parse_eid_nav(code,response.body,start=request.start,end=request.end,observed_on=day)
                             if code in confirmed_nav_codes()else parse_live_nav(contract,response.body,observed_on=day).nav)
                        if not request.start<=nav.as_of_date<=request.end:raise ValueError('NAV_OUTSIDE_REQUEST')
                if confirmed:_detail_nav(code,detail.body,nav)
                ev=self._archive(source,response,request,day=nav.as_of_date);evidence.append(ev)
                row,changed=self._publish_nav(context,contract,nav,source,ev)
                current_refs=[dict(kind='nav',id=str(row.pk))];refs.extend(current_refs)
                items.append(self._item(code,'PUBLISHED'if changed else'UNCHANGED_RECONFIRMED',day=nav.as_of_date,
                    evidence=(ev, detail_ev) if detail_required else (ev,),refs=current_refs))
            except ERRORS:
                source_result(code, 'update', 'FAILED', 'EXACT_CNY_NAV_VALIDATION_FAILED')
                items.append(self._item(code,'FAILED',reason='EXACT_CNY_NAV_VALIDATION_FAILED'))
        return self._finish(context,'SOURCE01',started,items,evidence,refs,
            requested=self.wire_requested+manager_requested,received=self.wire_received+manager_received)

    def universe(self, context):
        started=self._begin(context,'SOURCE02')
        if started is None:return JobOutcome(True)
        self._baseline_universe(context)
        items,evidence,refs=[],[],[]
        for parent in catalog()['parents']:
            try:
                request,response,ev=self._detail(context,parent,evidence)
                before=FundDisclosure.objects.filter(kind='METADATA',parent_code=parent).order_by('-observed_at','-id').first()
                row=publish_metadata(parent,response.body,evidence=ev,owners=self.owners,
                    commit=lambda op,p=parent:self._batch(context,'metadata:'+p,'SOURCE02',op,count=len(cny_codes(p))))
                current_refs=[dict(kind='fund_disclosure',id=str(row.pk))];refs.extend(current_refs)
                status='UNCHANGED_RECONFIRMED'if before and before.pk==row.pk else'PUBLISHED'
                items.extend(self._item(c,status,evidence=(ev,),refs=current_refs)for c in cny_codes(parent))
            except ERRORS:
                items.extend(self._item(c,'FAILED',reason='CURRENT_METADATA_VALIDATION_FAILED')for c in cny_codes(parent))
        return self._finish(context,'SOURCE02',started,items,evidence,refs,requested=self.wire_requested,received=self.wire_received)

    def constraints(self, context):
        started=self._begin(context,'SOURCE04')
        if started is None:return JobOutcome(True)
        upstream=self._baseline_universe(context)
        current=self.constraint_store.current()
        if current is None:
            from .adapters.purchase_constraints import load_packaged
            self.constraint_store.publish(load_packaged(),upstream=upstream,reader=self.reader,created_at=self.clock(),
                _commit=lambda op:self._batch(context,'archived-constraints','SOURCE04',op,count=79,status='ARCHIVED_ACCEPTED'))
            current=self.constraint_store.current()
        baseline={r.share_code:r for r in PurchaseConstraintObservation.objects.filter(snapshot_version=current.snapshot_version)}
        items,evidence,refs=[],[],[];today=started.astimezone(ZoneInfo('Asia/Shanghai')).date();downloads=0
        for parent,target in catalog()['parents'].items():
            captured=[];parent_refs=[dict(kind='constraint',id=str(baseline[c].pk))for c in cny_codes(parent)]
            pending_codes=set();changed_codes=set()
            first_item=len(items);disclosures=[]
            try:
                rows=[];catalog_pages={};total=None
                for offset in range(0,80,20):
                    req=LiveEIDRequest.fc(parent,date.fromisoformat(catalog()['archived_checkpoint']),today,offset)
                    source,response=self._fetch(context,req);ev=self._archive(source,response,req)
                    evidence.append(ev);captured.append(ev)
                    page=json.loads(response.body)
                    if (type(page.get('aaData'))is not list or type(page.get('iTotalRecords'))is not int
                        or page['iTotalRecords']!=page.get('iTotalDisplayRecords')or not 0<=page['iTotalRecords']<=80
                        or len(page['aaData'])>20 or total is not None and total!=page['iTotalRecords']):
                        raise ValueError('INCOMPLETE_CATALOG')
                    total=page['iTotalRecords'];rows.extend(page['aaData'])
                    for notice in page['aaData']:catalog_pages[str(notice['uploadInfoId'])]=ev
                    if len(rows)>=total:break
                    if len(page['aaData'])!=20:raise ValueError('INCOMPLETE_CATALOG')
                if len(rows)!=total:raise ValueError('INCOMPLETE_CATALOG')
                validate_catalog(parent,rows,today=today)
                for notice in rows:
                    doc=str(notice['uploadInfoId'])
                    known=target['known_fc'].get(doc)
                    if known==sha256(canonical(notice).encode()).hexdigest()or not related_title(notice['reportName']):continue
                    saved=FundDisclosure.objects.filter(kind='ANNOUNCEMENT',parent_code=parent,document_id=doc,
                        payload__parser_version='EID_PURCHASE_BODY_CNY_V3',
                        payload__catalog_row_sha256=sha256(canonical(notice).encode()).hexdigest()).order_by('-observed_at','-id').first()
                    if saved is None:
                        if downloads>=20:raise ValueError('NEW_DOCUMENT_BATCH_BOUND')
                        downloads+=1;request=LiveEIDRequest.document(parent,doc)
                        source,response=self._fetch(context,request)
                        body_ev=self._archive(source,response,request);evidence.append(body_ev);captured.append(body_ev)
                        saved=publish_announcement(parent,response.body,notice,evidence=body_ev,catalog_evidence=catalog_pages[doc],owners=self.owners,
                            commit=lambda op,d=doc:self._batch(context,'announcement:'+d,'SOURCE04',op))
                        changed_codes.update(e['share_code']for e in saved.payload['events'])
                    saved.clean();disclosures.append(saved);parent_refs.append(dict(kind='fund_disclosure',id=str(saved.pk)))
                    if saved.payload['parse_status']=='PENDING':pending_codes.update(e['share_code']for e in saved.payload['events'])
                refs.extend(parent_refs)
                items.extend(self._item(c,'FAILED'if c in pending_codes else'PUBLISHED'if c in changed_codes else'UNCHANGED_RECONFIRMED',
                    evidence=captured,refs=parent_refs,reason='RELATED_NOTICE_PARSE_PENDING'if c in pending_codes else
                    'ORIGINAL_FACT_DATES_RETAINED')for c in cny_codes(parent))
            except ERRORS as exc:
                from .fund_data_status import failure_code
                items.extend(self._item(c,'FAILED',refs=parent_refs,reason=failure_code(exc,'EID_NOTICE'))for c in cny_codes(parent))
            from pam.jobs import weekly_fund_policy as weekly
            if weekly.active_at(started):
                from .announcement_checks import record_parent
                record_parent(context,parent,items[first_item:],baseline,disclosures,today,self.clock())
        from pam.jobs.market_refresh import MarketJobFailure
        from .purchase_monitor_collection import run_monitor
        try:
            outcome = self._finish(context,'SOURCE04',started,items,evidence,refs,
                                   requested=self.wire_requested,received=self.wire_received)
        except MarketJobFailure:
            run_monitor(self, context)
            raise
        run_monitor(self, context)
        return outcome
