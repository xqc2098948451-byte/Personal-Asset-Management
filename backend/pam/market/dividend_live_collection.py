"""Bounded daily EID parent-detail collection into protected exact NAV observations."""
from datetime import date, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo
import httpx

from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from .contracts import canonical
from .dividend_live_nav import (DividendEIDRequest, exact_navs,
                                catalog, new_codes, resolve_contract, PARSER)
from .eid_transport import EIDHTTP
from .evidence import archive
from .models import ActiveScope, EvidenceParse, Observation, SourceValidationRecord
from .observations import select_latest
from .registry import register_source


def _save_with_lock_retry(callback):
    # Retry a fully rolled-back database write once. HTTP, parsing and body
    # staging stay outside these callbacks; a committed slot claim is never repeated.
    return run_short_write(callback, idempotent=True, max_attempts=2)


def publish_nav(code, nav, body, response, *, store, manager, write_guard):
    """One source observation per exact share; a changed same-day value stays a conflict."""
    contract = resolve_contract(code)
    if (nav.instrument, nav.share_class, nav.currency) != (code, contract.share_class, 'CNY'):
        raise ValueError('DIVIDEND_NAV_IDENTITY')
    source = _save_with_lock_retry(lambda: (write_guard(), register_source(contract.spec))[1])
    evidence = archive(source, store, body, fetched_at=response.fetched_at,
                       mime_type=response.headers['content-type'],
                       request_path=contract.spec.paths[0], parser_version=PARSER,
                       as_of_date=nav.as_of_date, write_guard=write_guard, _commit=_save_with_lock_retry)
    digest = sha256(canonical(nav.payload()).encode()).hexdigest()

    def save():
        write_guard()
        before = select_latest(source.pk, contract.key)
        siblings = list(Observation.objects.filter(source=source, semantic_key=contract.key,
                                                    as_of_date=nav.as_of_date))
        row = next((value for value in siblings if value.payload_hash == digest), None)
        if row is None:
            row = Observation.objects.create(source=source, evidence=evidence, kind='nav',
                retention_class='B', semantic_key=contract.key, as_of_date=nav.as_of_date,
                calendar_id=contract.spec.calendar_id, source_timezone=contract.spec.timezone,
                payload=nav.payload(), payload_hash=digest,
                nav_revision=max((value.nav_revision for value in siblings), default=-1) + 1)
        EvidenceParse.objects.create(evidence=evidence, observation_identity=row.pk)
        ActiveScope.objects.get_or_create(owner_id='wu013-fund-nav', source=source,
            semantic_key=contract.key, defaults={'reference': f'NAV_SCOPE:{source.pk}:{contract.key}'})
        selection = select_latest(source.pk, contract.key)
        manager._protect_current(selection.rows, conflict=selection.status == 'CONFLICT')
        manager._retire_superseded()
        newest = row.as_of_date > max((value.as_of_date for value in before.rows), default=date.min)
        SourceValidationRecord.objects.create(source=source, evidence=evidence, access_success=True,
            parse_success=True, new_data_date=row.as_of_date if newest and selection.status != 'CONFLICT' else None,
            validation_status='NOT_VALIDATED')
        return row, selection.status

    return _save_with_lock_retry(save)


def run_collection(*, slot, codes, store, owners, guard, write_guard, transport=None, selected_codes=None, work="legacy"):
    from .dividend_live_scope import slot_parents
    from .adapters.fund_nav import FundNAVAdapter
    from .fund_return_models import FundReturnAttempt, FundReturnResult
    from .fund_return_store import archive_evidence
    from .dividend_data_store import publish_revision, profile_from_detail

    require_utc(slot)
    if tuple(codes) != new_codes():
        raise ValueError('DIVIDEND_NAV_JOB_CODES')
    if not callable(guard) or not callable(write_guard):
        raise ValueError('DIVIDEND_NAV_GUARD')
    reader = transport or EIDHTTP(scheme='http')
    manager = FundNAVAdapter(store, owners, validation_mode='NORMAL_V2')
    today = slot.astimezone(ZoneInfo('Asia/Shanghai')).date()
    totals = dict(attempted=0, accepted=0, failed=0, skipped_overlap=0, newest=None)
    def check_window():
        if not slot <= utc_now() < slot + timedelta(minutes=15):
            raise ValueError('DIVIDEND_NAV_WINDOW_EXPIRED')

    def check():
        guard()
        check_window()

    def business_writing():
        # The job's wire guard owns an outermost short transaction and reads
        # private config files. Only pure time and DB fencing belong in save().
        check_window()
        write_guard()

    if work not in ('legacy','nav','metadata') or work == 'nav' and selected_codes is None:
        raise ValueError('DIVIDEND_COLLECTION_WORK')
    prefix = 'dividend-metadata/' if work == 'metadata' else 'dividend-nav/'
    parents = slot_parents(slot)
    # Fair progress after a partial previous window; never discard spent attempts.
    last = {}
    for attempt in FundReturnAttempt.objects.filter(request_key__startswith=prefix).order_by('slot_at'):
        last[attempt.request_key.rsplit('/', 1)[-1]] = attempt.slot_at
    parents = sorted(parents, key=lambda p: (last.get(p, slot - timedelta(days=36500)), p))
    if work == 'nav':
        from .nav_collection_scope import nav_parents
        selected = nav_parents(parents, catalog()['shares'], set(codes) & selected_codes)
        parents = list(selected)
        totals.update(targets=sum(map(len, selected.values())), profiles=0)
    elif work == 'metadata':
        selected = {parent: set() for parent in parents}
        totals.update(targets=0, profiles=0)
    elif selected_codes is not None:
        from .nav_collection_scope import parent_checks, parent_nav_plan
        checks = parent_checks('dividend-nav/', slot, parent_index=1)
        selected = parent_nav_plan(parents, catalog()['shares'], set(codes) & selected_codes, checks, slot)
        parents = sorted(selected, key=lambda parent: (not selected[parent], last.get(parent, slot - timedelta(days=36500)), parent))
        totals.update(targets=sum(map(len, selected.values())), profiles=sum(not wanted for wanted in selected.values()))
    for parent in parents:
        wanted = set(codes) if work == 'legacy' and selected_codes is None else selected[parent]
        check()
        request = DividendEIDRequest('detail', parent)
        key = prefix + parent
        def claim():
            business_writing()
            if FundReturnAttempt.objects.filter(request_key=key, slot_at=slot).exists():
                return None
            return FundReturnAttempt.objects.create(request_key=key, slot_at=slot, claimed_at=utc_now())
        attempt = _save_with_lock_retry(claim)
        if attempt is None:
            continue
        evidence, failure = None, None
        try:
            if work in ('nav','metadata'):
                from .fund_return_models import FundReturnEvidence
                from .http import PublicResponse
                evidence = FundReturnEvidence.objects.filter(request_url__in=(request.url,
                    request.url.replace('https://','http://',1)),captured_at__gte=slot,captured_at__lte=utc_now(),
                    body__availability='PRESENT').order_by('-captured_at','-id').first()
            if evidence is not None:
                evidence.clean()
                response = PublicResponse(store.read(evidence.body_id),{'content-type':'text/html'},
                                          evidence.request_url,evidence.captured_at)
            else:
                totals['attempted'] += 1
                response = reader.get(request, guard=check)
                if response.url not in (request.url, request.url.replace('https://', 'http://', 1)):
                    raise ValueError('DIVIDEND_NAV_RESPONSE_URL')
                require_utc(response.fetched_at)
                if response.fetched_at.astimezone(ZoneInfo('Asia/Shanghai')).date() != today:
                    raise ValueError('DIVIDEND_NAV_RESPONSE_DAY')
                if not attempt.claimed_at <= response.fetched_at <= utc_now():
                    raise ValueError('DIVIDEND_NAV_RESPONSE_TIME')
                evidence = archive_evidence(body=response.body, url=response.url,
                    captured_at=response.fetched_at, store=store, write_guard=write_guard,
                    _commit=_save_with_lock_retry)
            if work != 'nav':
                payload = profile_from_detail(parent, response.body, observed_on=today)
                check()
                publish_revision('PROFILE', parent, payload, evidence, observed_at=utc_now(),
                                 write_guard=business_writing, _commit=_save_with_lock_retry)
                if work == 'metadata':
                    totals['profiles'] += 1
            if work=='nav':
                from .nav_collection_scope import parse_selected_navs
                navs = parse_selected_navs(exact_navs,parent,response.body,today,wanted)
            else:
                navs = exact_navs(parent, response.body, observed_on=today, nav_codes=wanted) if wanted else {}
            if work=='legacy' and selected_codes is not None and not wanted <= navs.keys():
                raise ValueError('DIVIDEND_NAV_ACTIVE_SHARE_MISSING')
            if work == 'legacy' and selected_codes is None and not navs:
                raise ValueError('DIVIDEND_NAV_PARENT_EMPTY')
            for code, nav in navs.items():
                if code not in wanted:
                    if code not in codes:
                        totals['skipped_overlap'] += 1
                    continue
                check()
                from pam.jobs.collection_diagnostics import record, request_item, stage
                with request_item(code), stage('persist'):
                    row, status = publish_nav(code, nav, response.body, response, store=store,
                                              manager=manager, write_guard=business_writing)
                    if status == 'ACCEPTED':
                        record('persist', 'OK', count=1, business_date=row.as_of_date)
                if status != 'ACCEPTED':
                    if work != 'nav':raise ValueError('DIVIDEND_NAV_CONFLICT')
                    failure = 'DIVIDEND_NAV_CONFLICT'
                    continue
                totals['accepted'] += 1
                if totals['newest'] is None or row.as_of_date > totals['newest']:
                    totals['newest'] = row.as_of_date
            if work=='nav' and (failure or not wanted <= navs.keys()):
                raise ValueError(failure or 'DIVIDEND_NAV_ACTIVE_SHARE_MISSING')
        except (ValueError, TypeError, KeyError, ValidationError, httpx.HTTPError) as exc:
            failure = str(exc)
            totals['failed'] += 1
        reason = ('FUND_RETURN_DIVIDEND_NAV_CONFLICT' if failure and 'CONFLICT' in failure
                      else 'FUND_RETURN_DIVIDEND_PARSE_FAILED' if evidence and failure
                      else 'FUND_RETURN_DIVIDEND_FETCH_FAILED' if failure
                      else 'FUND_RETURN_DIVIDEND_METADATA_CHECKED' if work == 'metadata'
                      else 'FUND_RETURN_DIVIDEND_NAV_ACCEPTED')
        def finish():
            write_guard()
            FundReturnResult.objects.create(attempt=attempt, status='FAILED' if failure else 'SUCCEEDED',
                reason=reason, evidence=evidence, completed_at=utc_now())
        _save_with_lock_retry(finish)
        from pam.jobs.collection_diagnostics import source_result
        source_result(parent, 'update', 'FAILED' if failure else 'OK', reason)
        if getattr(reader, 'blocked', False):
            break
    return totals
