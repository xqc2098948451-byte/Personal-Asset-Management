"""Bounded, fenced gold collection; scheduling is owned by the existing jobs layer."""
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import re
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.collection_context import COMMIT_RESERVE, SlotRequests
from pam.jobs.collection_diagnostics import record_failure
from . import gold_scope
from .gold_catalog import catalog, COMBINED_FEE_SHARES, COMBINED_FEE_VERSION, COMBINED_FEE_V2, COMBINED_FEE_VERSIONS
from .gold_nav import GoldEIDRequest, exact_navs, resolve_contract, PARSER
from .gold_store import profile_from_detail, publish_revision, latest_revision, fee_check_timestamp
from .eid_fee_document import (
    advisory_fee_scope, catalog_page as fee_catalog_page, fee_payload, publication_date, validate_fee_document,
)
from .eid_product_summaries import comprehensive_fee
from .eid_transport import EIDHTTP
from .disclosure_reuse import (archive_shared_fee, archived_fee_pdf, cache_root, capture_slot_detail,
                               fee_document_lock, fee_text)
from .fund_return_parsers import compact
from .collector_engine import CapturePolicy, CollectorEngine, SOURCE_ERRORS as ERRORS

SHANGHAI = ZoneInfo('Asia/Shanghai')
CAPTURE = CapturePolicy('GOLD_RESPONSE_BINDING')
BENCHMARK_CAPTURE = CapturePolicy('GOLD_BENCHMARK_BINDING')


def _combined_fee(code, text, *, shares, pair, parser_version):
    label = '基金运作综合费率(年化)'
    # The extracted PDF can put a page number on its own line after the rate.
    text = re.sub(r'(?m)^[ \t]*[0-9]{1,3}[ \t]*(?:\r?\n[ \t]*)*\f', '\f', text)
    section = compact(text).partition('基金运作综合费用测算')[2]
    section = re.split(r'四[、.]', section, maxsplit=1)[0]
    table = re.split(r'注[:：]', section, maxsplit=1)[0]
    if label not in table:
        return None
    result = dict(comprehensive_rate=None, comprehensive_rate_reason='EID_COMPREHENSIVE_VALUE_AMBIGUOUS')
    if parser_version == COMBINED_FEE_V2 and pair == COMBINED_FEE_SHARES['320013']:
        # Only a single, fully labelled sibling T table can be excluded.
        prefix = compact(shares['320013']['share_name']).removesuffix('A') + 'T:' + label
        advisory = re.search(re.escape(prefix) + r'([0-9]+(?:\.[0-9]+)?)%(?![-~至—0-9])', table)
        if advisory and table.count(prefix) == 1 and Decimal(advisory[1]) <= 100:
            table = table[:advisory.start()] + '|' + table[advisory.end():]
    rates = {}
    for share in pair:
        prefix = compact(shares[share]['share_name']) + ':' + label
        match = re.search(re.escape(prefix) + r'([0-9]+(?:\.[0-9]+)?)%(?![-~至—0-9])', table)
        if table.count(prefix) != 1 or match is None or Decimal(match[1]) > 100:
            return result
        rates[share] = match[1]
    if table.count(label) != len(pair) or table.count('%') != len(pair):
        return result
    if re.search(r'暂无[^。]{0,30}综合费率测算|暂未[^。]{0,40}综合费率测算', section):
        return dict(result, comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_MEASURED')
    return dict(comprehensive_rate=rates[code], comprehensive_rate_reason=None)


def parse_fee(code, text, *, row, body_sha256, legacy_combined_rate=False, parser_version=None):
    if parser_version is not None and (legacy_combined_rate or parser_version not in COMBINED_FEE_VERSIONS):
        raise ValueError('GOLD_FEE_PARSER_VERSION')
    parser_version = parser_version or COMBINED_FEE_V2
    shares = catalog()['shares']
    identities = summary_identities(text)
    if (code, 'CNY') not in identities:
        raise ValueError('GOLD_FEE_EXACT_CURRENCY')
    source = validate_fee_document(code, row, body_sha256, shares=shares, prefix='GOLD_FEE')
    publication = publication_date(text)
    if date.fromisoformat(row['reportSendDate']).isoformat() != publication:
        raise ValueError('GOLD_FEE_PUBLICATION_DATE')
    pair = COMBINED_FEE_SHARES.get(shares[code]['parent_code'], ())
    combined = None
    if not legacy_combined_rate and code in pair and set(identities) == {(share, 'CNY') for share in pair}:
        combined = _combined_fee(code, text, shares=shares, pair=pair, parser_version=parser_version)
    comprehensive = combined if combined is not None else comprehensive_fee(text, code=code, shares=shares)
    payload = fee_payload(text, identities=identities, row=row, source=source, body_sha256=body_sha256,
                          publication=publication, comprehensive=comprehensive)
    if combined is not None:
        payload['comprehensive_parser_version'] = parser_version
    return payload


def _reparse_combined_fees(run, current_fees, extract_pdf):
    from pam.jobs.collection_diagnostics import source_result

    texts = {}
    for code, fee in current_fees.items():
        if fee is None or (fee.payload.get('comprehensive_parser_version'), fee.payload['reason']) not in (
                (None, 'EID_COMPREHENSIVE_NOT_DISCLOSED'),
                (COMBINED_FEE_VERSION, 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS')):
            continue
        evidence = fee.evidence
        if evidence.body.availability != 'PRESENT':
            continue
        try:
            run.check()
            if evidence.body_id not in texts:
                texts[evidence.body_id] = fee_text(cache_root(run.store), run.store.read(evidence.body_id),
                                                  extract=extract_pdf, guard=run.check)
            payload = parse_fee(code, texts[evidence.body_id], row=fee.payload['catalog_row'],
                                body_sha256=evidence.body_id)
            if 'comprehensive_parser_version' not in payload or payload['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS':
                continue
            current_fees[code] = run.publish_revision('FEE', code, payload, evidence)
        except (OSError, *ERRORS) as exc:
            record_failure('update', exc, item=code)
            source_result(code, 'update', 'FAILED', 'FUND_RETURN_GOLD_FEE_ARCHIVE_REPARSE_FAILED')
            run.totals['failed'] += 1
        else:
            source_result(code, 'update', 'OK', 'FUND_RETURN_GOLD_FEE_ARCHIVE_REPARSED',
                          business_date=date.fromisoformat(payload['publication_date']))
            run.totals['published'] += 1


def summary_identities(text):
    from .eid_product_summaries import summary_identities as parse
    scope = catalog()['shares']
    identities = parse(text, shares=scope)
    header = compact(text).split('二、', 1)[0]
    suffixed = re.findall(r'基金代码([ACDEFI])([0-9]{6})(?![0-9])', header)
    if suffixed:
        for share_class, code in suffixed:
            if code in scope and scope[code]['share_class'] != share_class:
                raise ValueError('GOLD_SUMMARY_EXACT_CLASS')
    elif len(identities) == 1 and identities[0][1] == 'CNY':
        code = identities[0][0]
        if code not in scope:
            raise ValueError('GOLD_SUMMARY_CODE_SCOPE')
        title = header.split('本概要', 1)[0]
        classes = set(re.findall(r'([ACDEFI])(?:类份额|\((?:人民币|美元|港币)份额\)|基金产品资料概要)', title))
        # Domestic summaries can put the share class inside the fund-name parentheses.
        # A Latin word ending in I (such as QDII) supplies no class identity.
        classes.update(re.findall(r'(?<![A-Za-z0-9])([ACDEFI])\)基金产品资料概要', title))
        expected = scope[code]['share_class']
        if (expected == 'BASE' and classes or expected != 'BASE' and classes != {expected}):
            raise ValueError('GOLD_SUMMARY_EXACT_CLASS')
    return identities


class _Run:
    def __init__(self, lane, *, slot, store, guard, write_guard, transport=None):
        require_utc(slot)
        if not callable(guard) or not callable(write_guard):
            raise ValueError('GOLD_COLLECTOR_GUARD')
        from .gold_initial import current
        from pam.jobs.collection_schedule import deadline, staggered_lane_slot

        self.initial=current()
        schedule_lane = 'gold-' + {'fee': 'fees', 'report': 'returns'}.get(lane, lane)
        staggered = self.initial is None and staggered_lane_slot(schedule_lane, slot)
        if self.initial:
            self.parents = self.initial.activity.parents
        elif staggered:
            self.parents = gold_scope.slot_parents(slot, lane=schedule_lane)
        else:
            self.parents = gold_scope.slot_parents(slot)
        self.lane, self.slot, self.store = lane, slot, store
        self.guard, self.write_guard = guard, write_guard
        self.reader = transport or EIDHTTP(scheme='http')
        self.detail_responses = {}
        self.today = slot.astimezone(SHANGHAI).date()
        local = slot.astimezone(SHANGHAI)
        self.until = min(slot + timedelta(seconds=900 if lane in ('nav','metadata') else 3000),
                         local.replace(hour=22, minute=50).astimezone(slot.tzinfo))
        if self.initial:
            if slot!=self.initial.activity.start:raise ValueError('GOLD_INITIAL_SLOT')
            self.until=self.initial.activity.deadline
        elif staggered:
            self.until = deadline(schedule_lane, slot, slot + timedelta(days=1))
        self.totals = dict(attempted=0, accepted=0, published=0, failed=0, cached=0, unchanged=0, identity_pending=0)
        self.requests = SlotRequests(gold_scope.expected_manifest()['max_requests_per_slot'], self.totals,
                                     on_send=self.initial.request if self.initial else None)
        self.engine = CollectorEngine(CAPTURE, store=store, slot=slot, clock=utc_now,
                                      claim_guard=self.business_writing, write_guard=self.writing)
        self.check()

    def check(self):
        self.guard()
        gold_scope.recheck_config()
        gold_scope.require_live_setting()
        self.check_window()

    def check_window(self):
        if not self.slot <= utc_now() < self.until - timedelta(seconds=COMMIT_RESERVE):
            raise ValueError('GOLD_WINDOW_EXPIRED')

    def writing(self):
        self.write_guard()
        gold_scope.require_live_setting()

    def business_writing(self):
        # The wire guard starts its own fenced transaction. Recheck only
        # time and database authority after acquiring the writer lock.
        self.check_window()
        self.writing()
        if self.initial:
            from .gold_initial import require_live_setting
            require_live_setting(self.initial.activity)

    def publish_revision(self, kind, key, payload, evidence):
        self.check()
        return publish_revision(kind, key, payload, evidence, observed_at=utc_now(),
                                write_guard=self.business_writing)

    def ordered(self):
        from .fund_return_models import FundReturnAttempt
        last = {}
        for key, at in FundReturnAttempt.objects.filter(request_key__startswith='gold-' + self.lane + '/').values_list('request_key', 'slot_at'):
            parent = key.split('/')[2]
            last[parent] = max(last.get(parent, at), at)
        return sorted(self.parents, key=lambda p: (last.get(p, self.slot - timedelta(days=36500)), p))

    def claim(self, key):
        self.check()
        window = None
        if key.startswith('gold-fee/opportunity/'):
            # Initial and scheduled slots compete for the same local parent/day.
            day_start = self.slot.astimezone(SHANGHAI).replace(
                hour=0, minute=0, second=0, microsecond=0).astimezone(self.slot.tzinfo)
            window = (day_start, day_start + timedelta(days=1))
        return self.engine.claim(key, window=window)

    def finish(self, attempt, evidence, status, reason, *, retry_at=None):
        from pam.jobs.collection_diagnostics import source_result
        if status == 'FAILED' and reason in ('FEE_PARSE_FAILED', 'REPORT_PARSE_FAILED', 'REPORT_INCOMPLETE'):
            retry_at = retry_at or utc_now() + timedelta(hours=1)
        self.engine.finish(attempt, evidence, status=status, reason='FUND_RETURN_GOLD_' + reason,
                           retry_at=retry_at)
        parts = attempt.request_key.split('/')
        source_result(parts[2] if len(parts) > 2 else None, 'update',
                      'OK' if status == 'SUCCEEDED' else status, 'FUND_RETURN_GOLD_' + reason)
        if status == 'FAILED':
            self.totals['failed'] += 1
        elif status == 'UNCHANGED':
            self.totals['unchanged'] += 1

    def get(self, request, *, cached=False):
        if self.lane == 'fee' and request.kind == 'document' and not self.initial:
            from .fund_announcements import extract_pdf
            with fee_document_lock(self.store, request.url, self.check):
                def readable(body):
                    try:
                        fee_text(cache_root(self.store), body, extract=extract_pdf, guard=self.check)
                    except (UnicodeError, ValueError):
                        self.check()
                        return False
                    return True

                shared = archived_fee_pdf(self.store, request.url, at=utc_now(), readable=readable)
                return self.capture(request, cached=cached, shared=shared)
        return self.capture(request, cached=cached)

    def capture(self, request, *, cached, shared=None):
        from .fund_return_models import FundReturnEvidence, FundReturnResult
        self.check()
        request.__post_init__()
        url = request.url.replace('https://', 'http://', 1)
        if shared is None and self.requests.used >= self.requests.limit:
            return None
        key = 'gold-' + self.lane + '/' + request.kind + '/' + request.code + '/' + sha256(url.encode()).hexdigest()
        if FundReturnResult.objects.filter(attempt__request_key=key, retry_at__gt=utc_now()).exists():
            return None
        attempt = self.claim(key)
        if attempt is None:
            return None
        evidence = None
        try:
            if shared is not None:
                evidence, body = archive_shared_fee(self.store, url, shared, write_guard=self.writing)
                if self.initial:
                    self.initial.cached(body)
                self.totals['cached'] += 1
                from pam.jobs.collection_diagnostics import source_result
                source_result(request.code, 'request_binding', 'UNCHANGED', 'FUND_RETURN_GOLD_SHARED_PDF')
                return attempt, evidence, True
            if request.kind in ('detail', 'report') and not self.initial and isinstance(self.reader, EIDHTTP):
                def fetch():
                    with self.requests.request():
                        return self.reader.get(request, guard=self.check)

                response, sent = capture_slot_detail(self.store, self.slot, url, fetch=fetch,
                                                     guard=self.check, clock=utc_now)
                reused = not sent
                evidence = self.engine.archive_capture(response, url=url)
                if self.lane == 'nav':
                    self.detail_responses[request.code] = response
                if reused:
                    self.totals['cached'] += 1
                    from pam.jobs.collection_diagnostics import source_result
                    source_result(request.code, 'request_binding', 'UNCHANGED', 'FUND_RETURN_GOLD_SHARED_DETAIL')
                return attempt, evidence, reused
            saved = FundReturnEvidence.objects.filter(request_url=url, body__availability='PRESENT').select_related('body')
            if cached:
                # PRESENT proves archival, not successful parsing. Failed HTTP
                # 200 originals remain evidence, but cannot poison this URL.
                valid_reasons = ('FUND_RETURN_GOLD_FEE_PARSED', 'FUND_RETURN_GOLD_FEE_ADVISORY_SHARE_OUT_OF_SCOPE'
                                 ) if self.lane == 'fee' else ('FUND_RETURN_GOLD_REPORT_PARSED',)
                validated = FundReturnResult.objects.filter(attempt__request_key=key,
                    status__in=('SUCCEEDED', 'UNCHANGED'), reason__in=valid_reasons)
                saved = saved.filter(pk__in=validated.values_list('evidence_id', flat=True))
            else:
                saved = saved.filter(captured_at__gte=self.slot, captured_at__lte=utc_now()) if request.kind in ('detail', 'report') else saved.none()
            versions = list(saved.order_by('-captured_at', '-id')[:2])
            if cached and len({v.body_id for v in versions}) > 1:
                raise ValueError('GOLD_IMMUTABLE_DOCUMENT_CONFLICT')
            if versions:
                evidence = versions[0]
                evidence.clean()
                body=self.store.read(evidence.body_id)
                if self.initial:self.initial.cached(body)
                self.totals['cached'] += 1
                return attempt, evidence, True
            before_bytes=self.initial.bytes if self.initial else None
            with self.requests.request():
                response = self.reader.get(request, guard=self.check)
            if self.initial:self.initial.response(response.body,before_bytes)
            evidence = self.engine.capture(response, url=url, earliest=attempt.claimed_at)
            self.check()
            return attempt, evidence, False
        except ERRORS as exc:
            record_failure('receive', exc, item=request.code)
            self.finish(attempt, evidence, 'FAILED', 'FETCH_FAILED',
                        retry_at=utc_now() + timedelta(hours=1) if cached else None)
            return None


def publish_nav(code, nav, body, response, *, store, manager, write_guard):
    """Reuse original NAV archival/conflict semantics; 000307 never enters this writer."""
    from .adapters.fund_nav import publish_detail_nav
    from .gold_store import currency_verified

    if code == '000307':
        raise ValueError('GOLD_EXISTING_NAV_REUSED')

    def require_currency():
        published_at = utc_now()
        if not currency_verified(code, at=published_at):
            raise ValueError('GOLD_CURRENCY_EVIDENCE_REQUIRED')
        return published_at

    require_currency()
    return publish_detail_nav(code, nav, body, response, contract=resolve_contract(code),
        parser_version=PARSER, store=store, manager=manager, write_guard=write_guard,
        identity_error='GOLD_NAV_IDENTITY', commit=run_short_write, before_publish=require_currency)


def run_nav(*, slot, store, owners, guard, write_guard, transport=None, selected_codes=None, work='legacy'):
    from .adapters.fund_nav import FundNAVAdapter
    from .http import PublicResponse
    from .models import Observation
    from .contracts import canonical
    if work not in ('legacy','nav','metadata') or work == 'nav' and selected_codes is None:
        raise ValueError('GOLD_COLLECTION_WORK')
    run = _Run('metadata' if work == 'metadata' else 'nav', slot=slot, store=store, guard=guard, write_guard=write_guard, transport=transport)
    manager = FundNAVAdapter(store, owners, validation_mode='NORMAL_V2')
    parents = run.ordered()
    scoped = work != 'metadata' and selected_codes is not None
    if scoped:
        from .nav_collection_scope import parent_nav_plan
        selected = parent_nav_plan(parents, catalog()['shares'], selected_codes - {'000307'})
        parents = list(selected)
        run.totals.update(targets=sum(map(len, selected.values())), profiles=0)
    elif work == 'metadata':
        run.totals.update(targets=0, profiles=0)
    for index, parent in enumerate(parents):
        if getattr(run.reader, 'blocked', False):
            from pam.jobs.collection_diagnostics import source_result

            if work != 'metadata':
                remaining_parents = set(parents[index:])
                remaining = ({code for p in remaining_parents for code in selected[p]} if scoped else {
                    code for code, share in catalog()['shares'].items() if share['parent_code'] in remaining_parents
                })
                if run.initial:
                    remaining &= set(run.initial.activity.codes)
                remaining.discard('000307')
                for code in sorted(remaining):
                    source_result(code, 'update', 'SKIPPED', 'FUND_RETURN_GOLD_NAV_UNATTEMPTED_HOST_BLOCK')
                run.totals['unattempted'] = len(remaining)
            run.totals['host_deferred'] = True
            break
        wanted = selected[parent] if scoped else None
        item = run.get(GoldEIDRequest('detail', parent))
        if item:
            attempt, evidence, cached = item
            response = run.detail_responses.pop(parent, None)
            try:
                body = store.read(evidence.body_id)
                changed = False
                if work != 'nav':
                    profile = profile_from_detail(parent, body, observed_on=run.today)
                    previous = latest_revision('PROFILE', parent, utc_now())
                    changed = previous is None or previous.payload != profile
                    run.publish_revision('PROFILE', parent, profile, evidence)
                if work == 'metadata':
                    run.finish(attempt, evidence, 'SUCCEEDED' if changed else 'UNCHANGED', 'METADATA_CHECKED')
                    run.totals['profiles'] += 1
                    continue
                if work=='nav':
                    from .nav_collection_scope import parse_selected_navs
                    navs = parse_selected_navs(exact_navs,parent,body,run.today,wanted)
                else:
                    navs = exact_navs(parent, body, observed_on=run.today, nav_codes=wanted) if wanted is None or wanted else {}
                if wanted is not None:
                    if work!='nav' and not wanted <= navs.keys():
                        raise ValueError('GOLD_NAV_ACTIVE_SHARE_MISSING')
                    navs = {code: nav for code, nav in navs.items() if code in wanted}
                if wanted is None and not navs:
                    raise ValueError('GOLD_NAV_PARENT_EMPTY')
                if response is None:
                    response = PublicResponse(body, {'content-type': 'text/html'}, evidence.request_url, evidence.captured_at)
                conflict = False
                for code, nav in navs.items():
                    if run.initial and code not in run.initial.activity.codes:continue
                    if code == '000307':
                        continue
                    from .gold_store import currency_verified
                    if not currency_verified(code, at=utc_now()):
                        from pam.jobs.collection_diagnostics import source_result
                        source_result(code, 'validate', 'FAILED', 'FUND_RETURN_GOLD_CURRENCY_IDENTITY_PENDING')
                        run.totals['identity_pending'] += 1
                        continue
                    contract = resolve_contract(code)
                    if not Observation.objects.filter(source__identifier=contract.spec.identifier,
                            source__version=contract.spec.version, semantic_key=contract.key, as_of_date=nav.as_of_date,
                            payload_hash=sha256(canonical(nav.payload()).encode()).hexdigest()).exists():
                        changed = True
                    run.check()
                    row, status = publish_nav(code, nav, body, response, store=store, manager=manager, write_guard=run.business_writing)
                    if status != 'ACCEPTED':
                        if work!='nav':raise ValueError('GOLD_NAV_CONFLICT')
                        conflict=True
                        continue
                    from pam.jobs.collection_diagnostics import source_result
                    source_result(code, 'persist', 'OK', 'FUND_RETURN_GOLD_NAV_PARSED', business_date=row.as_of_date)
                    run.totals['accepted'] += 1
                if work=='nav' and (conflict or not wanted <= navs.keys()):
                    raise ValueError('GOLD_NAV_ACTIVE_SHARE_MISSING_OR_CONFLICT')
                unchanged = not changed
                pending = any(code != '000307' and not currency_verified(code, at=utc_now()) for code in navs)
                run.finish(attempt, evidence, 'FAILED' if pending else 'UNCHANGED' if unchanged else 'SUCCEEDED',
                           'CURRENCY_IDENTITY_PENDING' if pending else 'NAV_PARSED')
            except ERRORS:
                run.finish(attempt, evidence, 'FAILED', 'NAV_PARSE_FAILED')
    return run.totals


def run_fees(*, slot, store, guard, write_guard, transport=None):
    from pam.jobs import weekly_fund_policy as weekly
    from .collection_reports import assert_eid_host_available, BudgetUnavailable
    from .fund_return_models import FundReturnAttempt, FundReturnResult
    from .fund_announcements import extract_pdf
    from .gold_store import identity_from_summary
    run = _Run('fee', slot=slot, store=store, guard=guard, write_guard=write_guard, transport=transport)
    scope = catalog()
    day_start = slot.astimezone(SHANGHAI).replace(hour=0,minute=0,second=0,microsecond=0).astimezone(slot.tzinfo)
    for parent in run.ordered():
        codes = [c for c, s in scope['shares'].items() if s['parent_code'] == parent]
        if run.initial:codes=[c for c in codes if c in run.initial.activity.codes]
        good = {c: latest_revision('FEE', c, utc_now()) for c in codes}
        if not run.initial and parent in COMBINED_FEE_SHARES:
            _reparse_combined_fees(run, good, extract_pdf)
        # One daily parent opportunity conservatively covers every exact share;
        # a successful unchanged check is a month success without a new revision.
        if FundReturnAttempt.objects.filter(request_key='gold-fee/opportunity/' + parent,
                slot_at__gte=day_start, slot_at__lt=day_start + timedelta(days=1)).exists():
            continue
        month_start = slot.astimezone(SHANGHAI).replace(day=1, hour=0,minute=0,second=0,microsecond=0).astimezone(slot.tzinfo)
        from .dividend_data_store import verified_fee
        completed = all(good[c] is not None and verified_fee(good[c].payload) and (
            fee_check_timestamp(good[c]) >= month_start or FundReturnResult.objects.filter(
            attempt__request_key__startswith='gold-fee/document/' + parent + '/',
            completed_at__gte=month_start, status__in=('SUCCEEDED', 'UNCHANGED'), evidence=good[c].evidence,
            reason='FUND_RETURN_GOLD_FEE_PARSED').exists()) for c in codes)
        from .fee_monthly_policy import version_signal
        known={row.evidence.request_url:row.payload['publication_date']for row in good.values()if row}
        signal=version_signal(parent,at=utc_now(),store=store,known_urls=known,known_versions=known,
                              publication_floor=month_start.astimezone(SHANGHAI).date().isoformat(),
                              detail_fund_id=scope['parents'][parent].get('eid_fund_id'))
        signal_key='gold-fee/version/'+parent+'/'+signal['changed'] if signal['changed'] else None
        changed=signal_key is not None and not FundReturnAttempt.objects.filter(request_key=signal_key).exists()
        last_attempt=FundReturnAttempt.objects.filter(request_key='gold-fee/opportunity/'+parent,
            claimed_at__lte=utc_now()).order_by('-slot_at','-claimed_at','-id').first()
        last=FundReturnResult.objects.filter(attempt=last_attempt).first() if last_attempt else None
        if last_attempt and (last is None or last.status=='FAILED' and any(
                row is None or fee_check_timestamp(row)<=last.completed_at for row in good.values())):
            completed=False
        if completed and not changed:
            continue
        from pam.jobs.collection_context import current
        if current() is not None and not run.initial and not changed:
            from .fee_monthly_policy import regular_fee_slot
            if not regular_fee_slot(slot, 'gold-fees'):continue
        if weekly.weekend_active_at(slot) and not run.initial:
            try:
                assert_eid_host_available(utc_now())
            except BudgetUnavailable as exc:
                record_failure('budget', exc, item=parent)
                run.totals['host_deferred'] = True
                break
        opportunity = run.claim('gold-fee/opportunity/' + parent)
        if opportunity is None:
            continue
        if changed:
            signal_attempt=run.claim(signal_key)
            if signal_attempt:run.finish(signal_attempt,None,'UNCHANGED','FEE_VERSION_CLAIMED')
        ok = True
        try:
            rows = []
            for offset in range(0, 400, 20):
                item = run.get(GoldEIDRequest('summary', parent, run.today - timedelta(days=366), run.today, offset))
                if item is None:
                    ok = False
                    break
                attempt, evidence, cached = item
                try:
                    total, page = fee_catalog_page(parent, store.read(evidence.body_id), checked_on=run.today)
                    rows.extend(page)
                    run.finish(attempt, evidence, 'SUCCEEDED', 'FEE_CATALOG_PARSED')
                except ERRORS:
                    run.finish(attempt, evidence, 'FAILED', 'FEE_CATALOG_INVALID')
                    ok = False
                    break
                if offset + 20 >= total:
                    break
            pending = set(codes)
            for entry in sorted(rows, key=lambda r: (r['reportSendDate'], r['uploadInfoId']), reverse=True):
                if not pending or getattr(run.reader, 'blocked', False):
                    break
                item = run.get(GoldEIDRequest('document', parent, offset=entry['uploadInfoId']), cached=True)
                if item is None:
                    ok = False
                    continue
                attempt, evidence, cached = item
                try:
                    if cached:
                        from .gold_data_models import GoldFundDataRevision
                        # SQLite JSON scalar extraction decodes "161116" as an int;
                        # read the object so six-digit share identities stay strings.
                        identities = {p['code'] for p in GoldFundDataRevision.objects.filter(kind='PROFILE', evidence=evidence,
                            payload__profile_type='SHARE_IDENTITY').values_list('payload', flat=True)}
                        saved = list(GoldFundDataRevision.objects.filter(kind='FEE', evidence=evidence,
                            payload__publication_date=entry['reportSendDate']).select_related('evidence__body'))
                        if identities and identities <= {fee.key for fee in saved if verified_fee(fee.payload)}:
                            for fee in saved:
                                fee.clean()
                            pending -= identities
                            run.finish(attempt, evidence, 'UNCHANGED', 'FEE_PARSED')
                            continue
                    if run.initial:run.initial.pdf()
                    text = fee_text(cache_root(store), store.read(evidence.body_id), extract=extract_pdf, guard=run.check)
                    advisory = advisory_fee_scope(text, row=entry, shares=scope['shares'])
                    identities = summary_identities(text) if advisory is None else advisory[0]
                    if advisory is not None and not identities:
                        run.finish(attempt, evidence, 'UNCHANGED', 'FEE_ADVISORY_SHARE_OUT_OF_SCOPE')
                        continue
                    matching = pending & {c for c, currency in identities if currency == 'CNY'}
                    if not matching:
                        # A same-family USD summary is successfully excluded, never published.
                        run.finish(attempt, evidence, 'UNCHANGED', 'FEE_OTHER_CURRENCY')
                        continue
                    failed = set()
                    for code in sorted(matching):
                        try:
                            identity = identity_from_summary(code, text, row=entry)
                            run.publish_revision('PROFILE', 'share:' + code, identity, evidence)
                            payload = parse_fee(code, text, row=entry, body_sha256=evidence.body_id)
                            run.publish_revision('FEE', code, payload, evidence)
                            run.totals['published'] += 1
                        except ERRORS:
                            failed.add(code)
                            receipt = run.claim('gold-fee/share/' + parent + '/' + code)
                            if receipt:
                                run.finish(receipt, evidence, 'FAILED', 'FEE_PARSE_FAILED')
                    pending -= matching
                    if failed:
                        ok = False
                        run.finish(attempt, evidence, 'FAILED', 'FEE_PARSE_FAILED')
                        continue
                    run.finish(attempt, evidence, 'UNCHANGED' if cached else 'SUCCEEDED', 'FEE_PARSED')
                except ERRORS as exc:
                    record_failure('parse', exc, item=parent)
                    run.finish(attempt, evidence, 'FAILED', 'FEE_PARSE_FAILED')
                    ok = False
            ok = ok and not pending
        except ERRORS:
            ok = False
        run.finish(opportunity, None, 'SUCCEEDED' if ok else 'FAILED', 'FEE_CHECKED' if ok else 'FEE_INCOMPLETE')
        if getattr(run.reader, 'blocked', False):
            break
    return run.totals


def run_returns(*, slot, store, guard, write_guard, transport=None):
    from pam.jobs.report_collection_schedule import report_check_due, report_gap_slot
    from pam.jobs.weekly_fund_policy import staggered_active_at
    from .fund_return_collection import target_periods
    from .fund_return_contracts import period_bounds
    from .fund_return_parsers import extract_report_pdf
    from .gold_data_models import GoldFundDataRevision
    from .gold_returns import is_historical_report_exclusion, parse_report, parse_report_catalogue
    from .gold_store import identity_from_report, verified_summary_for_report
    from .fund_return_models import FundReturnResult
    run = _Run('report', slot=slot, store=store, guard=guard, write_guard=write_guard, transport=transport)
    periods = target_periods(slot)
    from .formal_collection_window import is_supplemental_slot
    if staggered_active_at(slot) and not run.initial and not is_supplemental_slot('gold-returns', slot):
        periods = tuple(period for period in periods if report_check_due(
            slot, report_kind=period_bounds(period)['kind'], period_complete=False, lane='gold-returns'))
    latest = {}
    if report_gap_slot(slot) and not run.initial:
        for key, payload in GoldFundDataRevision.objects.filter(
                kind='RETURN', payload__period__in=periods, observed_at__lte=slot
        ).order_by('-payload__publication_date', '-observed_at', '-id').values_list('key', 'payload'):
            latest.setdefault(key, payload)
    shares = catalog()['shares']
    summary_texts = {}
    for parent in run.ordered():
        expected = {code for code, row in shares.items() if row['parent_code'] == parent}
        due_periods = tuple(period for period in periods if not all(
            latest.get(code + ':' + period, {}).get('status') == 'AVAILABLE'
            or latest.get(code + ':' + period, {}).get('reason') == 'REPORT_PERIOD_NOT_COVERED'
            or (code == '027784' and period == '2025Y'
                and latest.get(code + ':' + period, {}).get('reason') == 'FULL_PERIOD_RETURN_MISSING')
            for code in expected))
        if not due_periods:
            continue
        item = run.get(GoldEIDRequest('report', parent))
        if item:
            attempt, evidence, cached = item
            catalog_ok = False
            try:
                reports = parse_report_catalogue(parent, store.read(evidence.body_id), run.today, allowed_parents=run.parents)
                run.finish(attempt, evidence, 'UNCHANGED' if cached else 'SUCCEEDED', 'REPORT_CATALOG_PARSED')
                catalog_ok = True
            except ERRORS:
                run.finish(attempt, evidence, 'FAILED', 'REPORT_CATALOG_INVALID')
                reports = []
            for period in due_periods:
                versions = [r for r in reports if r['period'] == period]
                if not versions:
                    # Only this successful, period-specific absence may say not disclosed.
                    if not catalog_ok:
                        continue
                    period_check = run.claim('gold-report/period/' + parent + '/' + period + '/none')
                    if period_check:
                        run.finish(period_check, evidence, 'SUCCEEDED', 'REPORT_NOT_DISCLOSED')
                    continue
                selected = max(versions, key=lambda r: (r['publication_date'], int(r['instance_id'])))
                # The durable claim itself records discovery even if the process
                # stops before a document/terminal can be produced.
                period_check = run.claim('gold-report/period/' + parent + '/' + period + '/' + selected['instance_id'])
                if period_check is None:
                    continue
                request = GoldEIDRequest('document', parent, offset=int(selected['instance_id']))
                item = run.get(request, cached=True)
                if item is None:
                    url = request.url.replace('https://', 'http://', 1)
                    key = 'gold-report/document/' + parent + '/' + sha256(url.encode()).hexdigest()
                    failed = FundReturnResult.objects.filter(attempt__request_key=key,
                        attempt__slot_at=slot, status='FAILED').exists()
                    run.finish(period_check, evidence, 'FAILED' if failed else 'UNCHANGED',
                               'REPORT_READ_FAILED' if failed else 'REPORT_DOCUMENT_PENDING')
                    continue
                parsing, report, cached = item
                try:
                    if cached:
                        saved = list(GoldFundDataRevision.objects.filter(kind='RETURN', evidence=report,
                            payload__period=period, payload__publication_date=selected['publication_date']).select_related('evidence__body'))
                        if {r.payload['share_code'] for r in saved} == expected:
                            for r in saved:
                                r.clean()
                            ok = any(r.payload['status'] == 'AVAILABLE' for r in saved)
                            run.finish(parsing, report, 'UNCHANGED' if ok else 'FAILED',
                                       'REPORT_PARSED' if ok else 'REPORT_INCOMPLETE')
                            run.finish(period_check, report, 'UNCHANGED' if ok else 'FAILED',
                                       'REPORT_PARSED' if ok else 'REPORT_INCOMPLETE')
                            continue
                    if run.initial:run.initial.pdf()
                    text = extract_report_pdf(store.read(report.body_id))
                    payloads = parse_report(parent, period, text,
                                            publication_date=selected['publication_date'])
                    identity_failed = False
                    if run.initial:payloads=[p for p in payloads if p['share_code'] in run.initial.activity.codes]
                    for payload in payloads:
                        if is_historical_report_exclusion(payload, text):
                            run.publish_revision('RETURN', payload['share_code'] + ':' + period, payload, report)
                            run.totals['published'] += 1
                            continue
                        identity = identity_from_report(payload, text)
                        if identity is None and verified_summary_for_report(
                                payload, text, store.read, at=utc_now(), texts=summary_texts) is None:
                            identity_failed = True
                            run.totals['identity_pending'] += 1
                            continue
                        if identity is not None:
                            run.publish_revision('PROFILE', 'share:' + payload['share_code'], identity, report)
                        run.publish_revision('RETURN', payload['share_code'] + ':' + period, payload, report)
                        run.totals['published'] += 1
                    ok = not identity_failed and any(p['status'] == 'AVAILABLE' for p in payloads)
                    run.finish(parsing, report, ('UNCHANGED' if cached else 'SUCCEEDED') if ok else 'FAILED',
                               'REPORT_PARSED' if ok else 'REPORT_INCOMPLETE')
                    run.finish(period_check, report, ('UNCHANGED' if cached else 'SUCCEEDED') if ok else 'FAILED',
                               'REPORT_SHARE_IDENTITY_UNVERIFIED' if identity_failed else
                               'REPORT_PARSED' if ok else 'REPORT_INCOMPLETE')
                except ERRORS as exc:
                    record_failure('parse', exc, item=parent)
                    run.finish(parsing, report, 'FAILED', 'REPORT_PARSE_FAILED')
                    run.finish(period_check, report, 'FAILED', 'REPORT_PARSE_UNVERIFIED')
        if getattr(run.reader, 'blocked', False):
            break
    _run_benchmarks(run)
    return run.totals


def _run_benchmarks(run):
    from .gold_data_models import GoldFundDataRevision
    from .gold_returns import parse_history_endpoint, benchmark_payload
    from .fund_return_collection import public_fetch
    from .fund_return_models import FundReturnEvidence, FundReturnResult
    engine = CollectorEngine(BENCHMARK_CAPTURE, store=run.store, clock=utc_now, write_guard=run.writing)
    periods = {}
    for p in GoldFundDataRevision.objects.filter(kind='RETURN', payload__status='AVAILABLE',
            observed_at__lte=utc_now()).values_list('payload__period', flat=True):
        kind = 'annual' if p.endswith('Y') else 'quarter'
        periods[kind] = max(periods.get(kind, p), p)
    from .gold_store import benchmark_requests
    deferred = set(FundReturnResult.objects.filter(attempt__request_key__startswith='gold-benchmark/',
        retry_at__gt=utc_now()).values_list('attempt__request_key', flat=True))
    requests = SlotRequests(gold_scope.expected_manifest()['max_benchmark_requests_per_slot'], run.totals,
                            on_send=(lambda: run.initial.request(benchmark=True)) if run.initial else None)
    for period in periods.values():
        if latest_revision('BENCHMARK', 'Au99.99:' + period, utc_now()):
            continue
        endpoints = []
        for target, before, url, key in benchmark_requests(period):
            if key in deferred:
                break
            attempt = run.claim(key)
            if attempt is None:
                break
            ev = None
            try:
                validated = FundReturnResult.objects.filter(attempt__request_key=key,
                    status__in=('SUCCEEDED', 'UNCHANGED'), reason='FUND_RETURN_GOLD_BENCHMARK_PARSED')
                ev = FundReturnEvidence.objects.filter(request_url=url, body__availability='PRESENT',
                    pk__in=validated.values_list('evidence_id', flat=True)).select_related('body').order_by('-captured_at', '-id').first()
                cached = ev is not None
                if ev is None:
                    if run.initial and run.initial.benchmark_requests>=run.initial.activity.benchmark_requests:
                        run.finish(attempt,None,'UNCHANGED','BENCHMARK_BUDGET_PENDING')
                        return
                    if requests.used >= requests.limit:
                        raise ValueError('GOLD_BENCHMARK_BUDGET')
                    def check():
                        run.check()
                    check.deadline = run.until
                    before_bytes=run.initial.bytes if run.initial else None
                    with requests.request():
                        response = public_fetch(url, check)
                    if run.initial:run.initial.response(response.body,before_bytes)
                    ev = engine.capture(response, url=url, earliest=attempt.claimed_at)
                body=run.store.read(ev.body_id)
                if cached and run.initial:run.initial.cached(body)
                endpoint = parse_history_endpoint(body, target=target, before=before, captured_at=ev.captured_at)
                endpoints.append((endpoint, ev))
                run.finish(attempt, ev, 'UNCHANGED' if cached else 'SUCCEEDED', 'BENCHMARK_PARSED')
            except ERRORS as exc:
                retry_at = utc_now() + timedelta(hours=1)
                run.finish(attempt, ev, 'FAILED', 'BENCHMARK_FAILED',
                           retry_at=max(retry_at, getattr(exc, 'retry_at', None) or retry_at))
                if ev is None:  # Preserve host backoff on a transport refusal.
                    return
                break
        if len(endpoints) == 2:
            (first, base), (last, final) = endpoints
            payload = benchmark_payload(period, base_date=first['date'], base_value=first['value'],
                                        end_date=last['date'], end_value=last['value'])
            payload['base_evidence_id'] = str(base.pk)
            run.publish_revision('BENCHMARK', 'Au99.99:' + period, payload, final)
