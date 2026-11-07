"""Bounded daily EID parent-detail collection into protected exact NAV observations."""
from datetime import date
from hashlib import sha256
from zoneinfo import ZoneInfo
import httpx

from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from .contracts import canonical
from .dividend_live_nav import (DividendEIDRequest, exact_navs,
                                new_codes, resolve_contract, PARSER)
from .eid_transport import EIDHTTP
from .evidence import archive
from .models import ActiveScope, EvidenceParse, Observation, SourceValidationRecord
from .observations import select_latest
from .registry import register_source


def publish_nav(code, nav, body, response, *, store, manager, write_guard):
    """One source observation per exact share; a changed same-day value stays a conflict."""
    contract = resolve_contract(code)
    if (nav.instrument, nav.share_class, nav.currency) != (code, contract.share_class, 'CNY'):
        raise ValueError('DIVIDEND_NAV_IDENTITY')
    source = run_short_write(lambda: (write_guard(), register_source(contract.spec))[1])
    evidence = archive(source, store, body, fetched_at=response.fetched_at,
                       mime_type=response.headers['content-type'],
                       request_path=contract.spec.paths[0], parser_version=PARSER,
                       as_of_date=nav.as_of_date)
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

    return run_short_write(save)


def run_collection(*, slot, codes, store, owners, guard, write_guard, transport=None):
    from .dividend_live_scope import slot_parents
    from .adapters.fund_nav import FundNAVAdapter

    require_utc(slot)
    if tuple(codes) != new_codes():
        raise ValueError('DIVIDEND_NAV_JOB_CODES')
    if not callable(guard) or not callable(write_guard):
        raise ValueError('DIVIDEND_NAV_GUARD')
    reader = transport or EIDHTTP(scheme='http')
    manager = FundNAVAdapter(store, owners, validation_mode='NORMAL_V2')
    today = slot.astimezone(ZoneInfo('Asia/Shanghai')).date()
    totals = dict(attempted=0, accepted=0, failed=0, skipped_overlap=0, newest=None)
    for parent in slot_parents(slot):
        guard()
        request = DividendEIDRequest('detail', parent)
        totals['attempted'] += 1
        try:
            response = reader.get(request, guard=guard)
            if response.url not in (request.url, request.url.replace('https://', 'http://', 1)):
                raise ValueError('DIVIDEND_NAV_RESPONSE_URL')
            require_utc(response.fetched_at)
            if response.fetched_at.astimezone(ZoneInfo('Asia/Shanghai')).date() != today:
                raise ValueError('DIVIDEND_NAV_RESPONSE_DAY')
            navs = exact_navs(parent, response.body, observed_on=today)
            if not navs:
                raise ValueError('DIVIDEND_NAV_PARENT_EMPTY')
            for code, nav in navs.items():
                if code not in codes:
                    totals['skipped_overlap'] += 1
                    continue
                row, status = publish_nav(code, nav, response.body, response, store=store,
                                          manager=manager, write_guard=write_guard)
                if status != 'ACCEPTED':
                    raise ValueError('DIVIDEND_NAV_CONFLICT')
                totals['accepted'] += 1
                if totals['newest'] is None or row.as_of_date > totals['newest']:
                    totals['newest'] = row.as_of_date
        except (ValueError, TypeError, KeyError, ValidationError, httpx.HTTPError):
            totals['failed'] += 1
            if getattr(reader, 'blocked', False):
                break
    return totals
