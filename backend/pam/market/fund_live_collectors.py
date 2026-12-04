"""CNY expansion through the existing SOURCE01/02/04 jobs and shared budgets."""
from datetime import date, timedelta
from decimal import InvalidOperation
from hashlib import sha256
import json
from zoneinfo import ZoneInfo

import httpx

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from pam.jobs import collection_context
from pam.jobs.health import JobFailure
from pam.jobs.scheduler import JobOutcome
from . import pipeline
from .confirmed_funds import (ConfirmedFundCollectors, catalog, confirmed_nav_codes,
    parse_eid_nav, _detail_nav)
from .contracts import canonical
from .collection_reports import BudgetUnavailable
from .disclosure_reuse import slot_detail
from .eid_transport import EIDHTTP, EIDRequest, LiveEIDRequest
from .evidence import archive
from .fund_live_nav import nav_targets, resolve_live_nav_contract, parse_live_nav, PARSER_VERSION as NAV_PARSER
from .fund_disclosure_store import (VERSION, live_spec, publish_metadata, publish_announcement)
from .fund_announcements import (
    CURRENT_PARSER_VERSION, DUAL_CHANNEL_PARSER_VERSION, PARSER_VERSION as LEGACY_ANNOUNCEMENT_PARSER,
    SUPPORTED_PARSER_VERSIONS, related_title, t_share_title,
)
from .funds import NAV_CONTRACTS
from .models import (FundDisclosure, RawMarketEvidence, Observation, EvidenceParse, ActiveScope, SourceValidationRecord,
    PurchaseConstraintObservation)
from .observations import select_latest
from .registry import register_source

ITEM_ERRORS = (*pipeline.ITEM_ERRORS, PermissionError, InvalidOperation)
DOCUMENT_REQUEST_LIMIT = 20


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
            or type(row.get('reportSendDate')) is not str
            or date.fromisoformat(row['reportSendDate'])>today):
            raise ValueError('Catalog identity/date/document differs.')
        LiveEIDRequest.document(parent,str(row['uploadInfoId']))
        ids.add(str(row['uploadInfoId']))
    return rows


def notice_failure(exc):
    from .fund_data_status import failure_code

    if str(exc) in ('SOURCE_BUDGET_HOST_BACKOFF', 'EID request rejected or source backoff active.'):
        return 'EID_NOTICE_SOURCE_BACKOFF'
    if str(exc) == 'EID_CATALOGUE_BACKOFF':
        return 'EID_NOTICE_CATALOGUE_BACKOFF'
    if str(exc) == 'INCOMPLETE_CATALOG':
        return 'EID_NOTICE_INCOMPLETE_CATALOG'
    if isinstance(exc, BudgetUnavailable):
        return 'EID_NOTICE_SOURCE_BUDGET'
    return failure_code(exc, 'EID_NOTICE')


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
        document = request.kind == 'document'

        def guard():
            self.scope_checker(context, 'wire')

        def fetch():
            if document and self.document_requested >= DOCUMENT_REQUEST_LIMIT:
                raise ValueError('NEW_DOCUMENT_BATCH_BOUND')
            guard()
            if document:
                self.document_requested += 1
            self.wire_requested += 1
            return self.client.get(request, guard=guard)

        def can_retry():
            return (not getattr(self.client, 'blocked', False)
                    and (not document or self.document_requested < DOCUMENT_REQUEST_LIMIT))

        response = pipeline.retry_transient(fetch, can_retry=can_retry)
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

    def _begin(self, context, source_id, **kwargs):
        self.wire_requested = self.wire_received = self.document_requested = 0
        self.detail_cache = {}
        self._requests = []
        return super()._begin(context, source_id, **kwargs)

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
        if not worker or worker[0] not in ('fund-nav', 'fund-metadata') or not isinstance(self.client, EIDHTTP):
            source, response = self._fetch(context, request)
            return response, self._archive(source, response, request)
        url = request.url.replace('https://', self.client.scheme + '://', 1)
        spec = live_spec('METADATA', request.code)
        source = None

        def fetch():
            nonlocal source
            source, response = self._fetch(context, request)
            return response

        response = slot_detail(self.store, worker[1], url, fetch=fetch, clock=self.clock,
                               guard=lambda: self.scope_checker(context, 'wire'))
        if source is None:
            from pam.jobs.collection_diagnostics import source_result
            source_result(request.code, 'request_binding', 'UNCHANGED', 'SOURCE02_SHARED_PARENT_DETAIL')
            source = run_short_write(lambda: register_source(spec))
            ev = RawMarketEvidence.objects.filter(source=source, fetched_at=response.fetched_at,
                body_id=sha256(response.body).hexdigest(), request_path=request.path,
                parser_version=VERSION, as_of_date__isnull=True).first()
            if ev is not None:
                self._remember_request(ev, request, self.client.scheme)
                return response, ev
        return response, self._archive(source, response, request)

    def _detail(self, context, parent, evidence):
        if parent not in self.detail_cache:
            request=LiveEIDRequest.detail(parent)
            response, ev = self._slot_detail(context, request)
            evidence.append(ev)
            self.detail_cache[parent]=(request,response,ev)
        return self.detail_cache[parent]

    def _publish_nav(self, context, contract, nav, source, ev):
        payload = nav.payload()
        digest = sha256(canonical(payload).encode()).hexdigest()
        def save():
            previous = select_latest(source.pk, contract.key)
            siblings=list(Observation.objects.filter(source=source,semantic_key=contract.key,as_of_date=nav.as_of_date))
            row=next((r for r in siblings if r.payload_hash==digest),None)
            inserted = row is None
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
            previous_day = max((r.as_of_date for r in previous.rows), default=date.min)
            newest = row.as_of_date > previous_day
            status = ('NAV_CONFLICT' if selection.status == 'CONFLICT' else
                      'NAV_LATEST_ADVANCED' if newest else
                      'NAV_HISTORICAL_BACKFILL' if row.as_of_date < previous_day and inserted else
                      'NAV_OLDER_DATE_RETURNED' if row.as_of_date < previous_day else 'NAV_UNCHANGED_RECHECK')
            SourceValidationRecord.objects.create(source=source,evidence=ev,access_success=True,parse_success=True,
                new_data_date=row.as_of_date if newest and selection.status!='CONFLICT'else None,validation_status='NOT_VALIDATED')
            return row, status
        row, status = self._batch(context,'nav:'+contract.code,'SOURCE01',save,day=nav.as_of_date)
        if status == 'NAV_CONFLICT':
            raise ValueError(status)
        return row, status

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

        def manager_error(error):
            pipeline.check_item_failure(error)
            if isinstance(error, httpx.HTTPError):
                raise error

        def refresh_manager(code):
            nonlocal manager_requested
            manager_requested += 1
            return self.manager.refresh(code, now=self.clock(), _on_error=manager_error,
                _commit=lambda operation, data_date=None: self._batch(
                    context, 'nav:' + code, 'SOURCE01', operation, day=data_date))

        def collect_nav(code):
            nonlocal manager_received
            contract = resolve_live_nav_contract(code)
            if code in NAV_CONTRACTS:
                with request_item(code):
                    result = pipeline.retry_transient(lambda: refresh_manager(code))
                if result.reason == 'REFRESH_FAILED' or result.status == 'CONFLICT':
                    raise ValueError('MANAGER_NAV_FAILED')
                manager_received += 1
                capture = result.capture
                if capture is None:
                    raise ValueError('NO_ACTUAL_CAPTURE')
                evidence.append(capture)
                current_refs = [dict(kind='nav', id=str(capture.evidenceparse.observation_identity))]
                refs.extend(current_refs)
                items.append(self._item(code, 'PUBLISHED' if result.publication == 'NAV_LATEST_ADVANCED'
                    else 'UNCHANGED_RECONFIRMED', day=capture.as_of_date, evidence=(capture,),
                    refs=current_refs, reason=result.publication))
                return
            parent = catalog()['shares'][code]['parent_code']
            confirmed = code in confirmed_nav_codes()
            use_detail = not confirmed and contract.metadata['route'] == 'DETAIL_HTML'
            detail_required = confirmed or use_detail
            if detail_required:
                detail_request, detail, detail_ev = self._detail(context, parent, evidence)
            if use_detail:
                request, response = detail_request, detail
                source = run_short_write(lambda: register_source(contract.spec))
                with request_item(code), stage('parse', default_error='VALIDATION'):
                    nav = parse_live_nav(contract, response.body, observed_on=day).nav
            else:
                request = LiveEIDRequest.nav(code, day - timedelta(days=30), day)
                source, response = self._fetch(context, request)
                evidence.append(self._archive(source, response, request))
                with request_item(code), stage('parse', default_error='VALIDATION'):
                    nav = (parse_eid_nav(code, response.body, start=request.start, end=request.end, observed_on=day)
                           if confirmed else parse_live_nav(contract, response.body, observed_on=day).nav)
                    if not request.start <= nav.as_of_date <= request.end:
                        raise ValueError('NAV_OUTSIDE_REQUEST')
            if confirmed:
                _detail_nav(code, detail.body, nav)
            ev = self._archive(source, response, request, day=nav.as_of_date)
            evidence.append(ev)
            row, status = self._publish_nav(context, contract, nav, source, ev)
            current_refs = [dict(kind='nav', id=str(row.pk))]
            refs.extend(current_refs)
            items.append(self._item(code, 'PUBLISHED' if status == 'NAV_LATEST_ADVANCED' else 'UNCHANGED_RECONFIRMED',
                day=nav.as_of_date, evidence=(ev, detail_ev) if detail_required else (ev,), refs=current_refs,
                reason=status))

        def fail_nav(code, _error):
            source_result(code, 'update', 'FAILED', 'EXACT_CNY_NAV_VALIDATION_FAILED')
            items.append(self._item(code, 'FAILED', reason='EXACT_CNY_NAV_VALIDATION_FAILED'))

        pipeline.run_items_isolated(codes, collect_nav, on_error=fail_nav, errors=ITEM_ERRORS)
        return self._finish(context,'SOURCE01',started,items,evidence,refs,
            requested=self.wire_requested+manager_requested,received=self.wire_received+manager_received)

    def universe(self, context):
        started=self._begin(context,'SOURCE02')
        if started is None:return JobOutcome(True)
        self._baseline_universe(context)
        items,evidence,refs=[],[],[]

        def collect_metadata(parent):
            request,response,ev=self._detail(context,parent,evidence)
            before=FundDisclosure.objects.filter(kind='METADATA',parent_code=parent).order_by('-observed_at','-id').first()
            row=publish_metadata(parent,response.body,evidence=ev,owners=self.owners,
                commit=lambda op:self._batch(context,'metadata:'+parent,'SOURCE02',op,count=len(cny_codes(parent))))
            current_refs=[dict(kind='fund_disclosure',id=str(row.pk))];refs.extend(current_refs)
            status='UNCHANGED_RECONFIRMED'if before and before.pk==row.pk else'PUBLISHED'
            items.extend(self._item(c,status,evidence=(ev,),refs=current_refs)for c in cny_codes(parent))

        def fail_metadata(parent, _error):
            items.extend(self._item(c,'FAILED',reason='CURRENT_METADATA_VALIDATION_FAILED')for c in cny_codes(parent))

        pipeline.run_items_isolated(catalog()['parents'], collect_metadata, on_error=fail_metadata, errors=ITEM_ERRORS)
        return self._finish(context,'SOURCE02',started,items,evidence,refs,requested=self.wire_requested,received=self.wire_received)

    def monitor_constraints(self, context, *, group=None):
        from .purchase_monitor_collection import run_monitor

        run_monitor(self, context, group=group, begin=lambda: self._begin(context, 'SOURCE04'))
        return JobOutcome(True)

    def constraints(self, context, *, group=None):
        from .announcement_checks import due_parents, record_parent

        now = self.clock()
        roots = catalog()['parents']
        if group is not None:
            pending = due_parents(group, now)
            roots = {parent: target for parent, target in roots.items() if parent in pending}
            if not roots:
                return JobOutcome(True)
        try:
            started = self._begin(context, 'SOURCE04', raise_budget=group is not None)
        except BudgetUnavailable as exc:
            day = now.astimezone(ZoneInfo('Asia/Shanghai')).date()
            failed = []
            for parent in roots:
                items = [self._item(c, 'FAILED', reason=notice_failure(exc)) for c in cny_codes(parent)]
                record_parent(context, parent, items, {}, (), day, self.clock())
                failed.extend(items)
            return self._finish(context, 'SOURCE04', now, failed, [], [], requested=0, received=0)
        if started is None:
            return JobOutcome(True)
        upstream=self._baseline_universe(context)
        current=self.constraint_store.current()
        if current is None:
            from .adapters.purchase_constraints import load_packaged
            self.constraint_store.publish(load_packaged(),upstream=upstream,reader=self.reader,created_at=self.clock(),
                _commit=lambda op:self._batch(context,'archived-constraints','SOURCE04',op,count=79,status='ARCHIVED_ACCEPTED'))
            current=self.constraint_store.current()
        baseline={r.share_code:r for r in PurchaseConstraintObservation.objects.filter(snapshot_version=current.snapshot_version)}
        items,evidence,refs=[],[],[];today=started.astimezone(ZoneInfo('Asia/Shanghai')).date()
        from pam.jobs import weekly_fund_policy as weekly
        weekly_checks = group is not None or weekly.active_at(started)

        def collect_parent(work):
            parent, target, parent_refs, disclosures = work
            captured = []
            failure_reasons, changed_codes = {}, set()
            rows=[];catalog_pages={};total=None
            for offset in range(0,80,20):
                req=LiveEIDRequest.fc(parent,date.fromisoformat(catalog()['archived_checkpoint']),today,offset)
                source,response=self._fetch(context,req);ev=self._archive(source,response,req)
                evidence.append(ev);captured.append(ev)
                page=json.loads(response.body)
                if (type(page) is not dict or type(page.get('aaData')) is not list or type(page.get('iTotalRecords'))is not int
                    or page['iTotalRecords']!=page.get('iTotalDisplayRecords')or not 0<=page['iTotalRecords']<=80
                    or len(page['aaData'])>20 or total is not None and total!=page['iTotalRecords']):
                    raise ValueError('INCOMPLETE_CATALOG')
                validate_catalog(parent, page['aaData'], today=today)
                total=page['iTotalRecords'];rows.extend(page['aaData'])
                for notice in page['aaData']:catalog_pages[str(notice['uploadInfoId'])]=ev
                if len(rows)>=total:break
                if len(page['aaData'])!=20:raise ValueError('INCOMPLETE_CATALOG')
            if len(rows)!=total:raise ValueError('INCOMPLETE_CATALOG')
            validate_catalog(parent,rows,today=today)
            for notice in rows:
                doc=str(notice['uploadInfoId'])
                catalog_hash = sha256(canonical(notice).encode()).hexdigest()
                if target['known_fc'].get(doc) == catalog_hash or not related_title(notice['reportName']):continue
                parser_version = (CURRENT_PARSER_VERSION if group is not None or t_share_title(notice['reportName'])
                                  else DUAL_CHANNEL_PARSER_VERSION)
                try:
                    revisions=FundDisclosure.objects.filter(kind='ANNOUNCEMENT',parent_code=parent,document_id=doc,
                        payload__parser_version__in=SUPPORTED_PARSER_VERSIONS).order_by('-observed_at','-id')
                    saved = revisions.filter(payload__catalog_row_sha256=catalog_hash).first()
                    if saved is None or (saved.payload['parse_status'] == 'PENDING'
                            and (group is not None or saved.payload['parser_version'] != parser_version)):
                        request=LiveEIDRequest.document(parent,doc)
                        source,response=self._fetch(context,request)
                        body_ev=self._archive(source,response,request);evidence.append(body_ev);captured.append(body_ev)
                        saved=publish_announcement(parent,response.body,notice,evidence=body_ev,catalog_evidence=catalog_pages[doc],owners=self.owners,
                            parser_version=parser_version,
                            commit=lambda op,d=doc:self._batch(context,'announcement:'+d,'SOURCE04',op))
                        changed_codes.update(e['share_code']for e in saved.payload['events'])
                    saved.clean();disclosures.append(saved);parent_refs.append(dict(kind='fund_disclosure',id=str(saved.pk)))
                    if saved.payload['parse_status'] == 'PENDING':
                        failure_reasons.update((e['share_code'], 'RELATED_NOTICE_PARSE_PENDING')
                                               for e in saved.payload['events'])
                    if weekly_checks and (any(event['supersedes'] for event in saved.payload['events'])
                            or group is not None and saved.payload['parse_status'] == 'PARSED'):
                        # The old unresolved rule still applies before the new rule's effective date.
                        prior = revisions.filter(source_id=saved.source_id, source_date=saved.source_date,
                            observed_at__lt=saved.observed_at,
                            payload__parser_version__in=SUPPORTED_PARSER_VERSIONS
                            if group is not None else (LEGACY_ANNOUNCEMENT_PARSER,), payload__parse_status='PENDING').first()
                        if prior is not None:
                            prior.clean()
                            disclosures.append(prior)
                            parent_refs.append(dict(kind='fund_disclosure', id=str(prior.pk)))
                except (*ITEM_ERRORS, JobFailure) as exc:
                    if group is None:
                        raise
                    pipeline.check_item_failure(exc)
                    # Without a validated document body, its exact impact
                    # is unknown. Keep this fund's successful publications.
                    failure_reasons.update(dict.fromkeys(cny_codes(parent), notice_failure(exc)))
            parent_items = [
                self._item(code, 'FAILED' if code in failure_reasons else
                    'PUBLISHED' if code in changed_codes else 'UNCHANGED_RECONFIRMED',
                    evidence=captured, refs=parent_refs,
                    reason=failure_reasons.get(code, 'ORIGINAL_FACT_DATES_RETAINED'))
                for code in cny_codes(parent)
            ]
            refs.extend(parent_refs)
            return parent_items

        def save_parent(work, parent_items):
            parent, _, _, disclosures = work
            items.extend(parent_items)
            if weekly_checks:
                record_parent(context, parent, parent_items, baseline, disclosures, today, self.clock())

        def fail_parent(work, error):
            parent, _, parent_refs, _ = work
            save_parent(work, [
                self._item(code, 'FAILED', refs=parent_refs, reason=notice_failure(error))
                for code in cny_codes(parent)
            ])

        work = (
            (parent, target, [dict(kind='constraint', id=str(baseline[code].pk))
                              for code in cny_codes(parent)], [])
            for parent, target in roots.items()
        )
        pipeline.run_items_isolated(
            work, collect_parent, on_error=fail_parent, on_success=save_parent, errors=ITEM_ERRORS,
        )
        if group is not None:
            return self._finish(context, 'SOURCE04', started, items, evidence, refs,
                                requested=self.wire_requested, received=self.wire_received, partial_ok=True)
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
