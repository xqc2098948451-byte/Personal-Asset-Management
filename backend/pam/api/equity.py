"""Equity run facts and independent accepted fund pool source state."""
import json
from datetime import date
from decimal import Decimal, DecimalException
from pam.accounts.api import _body, endpoint
from pam.authentication.errors import error
from pam.calculation.context import arithmetic
from pam.calculation.fund_overlap import calculate_overlap, CST
from .fund_portfolio_read import manual_owner_hint, owner_portfolio
from pam.core.transactions import read_transaction
from .common import json_response
from hashlib import sha256
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db.models import F, Window
from django.db.models.functions import RowNumber
from django.http import HttpResponse
from django.utils import timezone
from pam.market.adapters.purchase_constraints import load_packaged as accepted_constraints
from pam.market.eid_product_summaries import verified_summaries
from pam.market.fund_product_summary_models import FundProductSummaryResult
from pam.market.models import FundUniverseCurrent, PurchaseConstraintObservation, MarketSource, EvidenceParse
from pam.market.universe_store import validate_persisted_snapshot
from .common import asset_get, page, queryset_page
from .display_snapshot_response import display_get
from .equity_read_cache import pool_version
from .holdings import account_facts, dca_facts
from .metrics import metric, unavailable, decimal_string
from .overview import BUCKETS, assessment_summary


def nav_batch(codes):
    from pam.market.fund_live_nav import resolve_live_nav_contract
    from pam.market.observations import latest_groups

    contracts = {}
    for code in codes:
        try:
            contracts[code] = resolve_live_nav_contract(code)
        except ValueError:
            continue
    sources = {(s.identifier, s.version): s for s in MarketSource.objects.filter(
        identifier__in=[c.spec.identifier for c in contracts.values()])}
    groups = latest_groups(list(sources.values()), [c.key for c in contracts.values()])
    ids = [row.pk for rows in groups.values() for row in rows]
    fetched = {}
    for identity, source, at in EvidenceParse.objects.filter(observation_identity__in=ids
            ).order_by('-evidence__fetched_at', '-id').values_list(
                'observation_identity', 'evidence__source_id', 'evidence__fetched_at'):
        fetched.setdefault((identity, source), at)
    return contracts, sources, groups, fetched


def candidate_nav(ctx, code, share_class, currency, *, active=None, batch=None):
    """Exact accepted source NAV, independently bound to the captured run."""
    from dataclasses import asdict
    from pam.market.observations import select_current
    from pam.market.nav_collection_scope import read_nav_codes, nav_mode
    if active is None:
        active = read_nav_codes(at=timezone.now(), owner_id=ctx.manifest.get('owner_id'))
    result = dict(status='MISSING', nav_collection_mode=nav_mode(code, active),
        reason='ACCEPTED_CANDIDATE_NAV_UNAVAILABLE' if code in active else 'ON_DEMAND_NOT_HELD', value=None,
        unit='NAV_PER_FUND_UNIT', currency=currency, as_of_date=None, fetched_at=None,
        observation_id=None, source_refs=[], used_in_current_run=False)
    contracts, sources, groups, fetched = batch or nav_batch([code])
    contract = contracts.get(code)
    if contract is None:
        return dict(result, status='NOT_AVAILABLE', reason='OUTSIDE_CONFIRMED_CNY_NAV_SCOPE')
    if (share_class, currency) != (contract.share_class, contract.currency):
        return dict(result, status='UNVERIFIED', reason='CANDIDATE_NAV_IDENTITY_MISMATCH')
    source = sources.get((contract.spec.identifier, contract.spec.version))
    if source is None:
        return result
    expected = asdict(contract.spec)
    expected['paths'], expected['mime_types'] = list(expected['paths']), list(expected['mime_types'])
    if source.spec != expected:
        return dict(result, status='UNVERIFIED', reason='CANDIDATE_NAV_SOURCE_UNVERIFIED')
    selection = select_current(groups.get((source.pk, contract.key), ()))
    if selection.status != 'ACCEPTED':
        return dict(result, status=selection.status, reason='CANDIDATE_NAV_CONFLICT' if selection.status == 'CONFLICT' else result['reason'])
    row = max(selection.rows, key=lambda item: (item.created_at, str(item.pk)))
    try:
        row.clean()
    except (ValidationError, ValueError, TypeError, KeyError):
        return dict(result, status='UNVERIFIED', reason='CANDIDATE_NAV_SOURCE_UNVERIFIED')
    return dict(result, status='ACCEPTED', reason=None, value=decimal_string(row.payload['unit_nav']),
        as_of_date=row.as_of_date, fetched_at=fetched.get((row.pk, source.pk), row.evidence.fetched_at),
        observation_id=str(row.pk), source_refs=[str(source.pk)],
        used_in_current_run=str(row.pk) in ctx.manifest['selected_observation_ids'])


@asset_get(daily_scope='equity')
def equity(ctx, query):
    holdings = account_facts(ctx, 'equity')
    summary = assessment_summary(ctx)
    return dict(market_value=metric(ctx, 'allocation.equity'),
        total_cost=metric(ctx, 'equity.total_cost'), unrealized_pl=metric(ctx, 'equity.unrealized_pl'),
        unrealized_return=metric(ctx, 'equity.unrealized_return', 'fraction'),
        current_weight=metric(ctx, 'weight.equity', 'fraction'),
        bucket_weights={k: metric(ctx, 'weight.' + k, 'fraction') for k in BUCKETS},
        target_ranges={k: ctx.target('equity.' + k) for k in BUCKETS},
        target_range=ctx.target('allocation.equity'),
        deviations=[d for d in summary['rebalance_assessment']['deviations'] if d['scope'] in ('equity', *BUCKETS)],
        holdings=holdings, dca_plans=dca_facts(ctx, 'equity'),
        pending_allocation=[r for r in account_facts(ctx, 'cash') if r['classification'] == 'PENDING_ALLOCATION'],
        execution_constraints=summary['rebalance_assessment']['execution_constraints'],
        nav=[dict(holding_id=h['holding_id'], **h['nav']) for h in holdings],
        index_data=unavailable('INDEX_DISPLAY_OUTPUT_NOT_PERSISTED_IN_RUN'),
        **summary), None


def pool_fee_rates(codes, at):
    """Apply the product-summary endpoint's stored/packaged publication order in bulk."""
    if not codes:
        return {}
    packaged = {}
    for row in verified_summaries():
        code = row['code']
        if code in codes and (code not in packaged or row['publication_date'] >= packaged[code]['publication_date']):
            packaged[code] = row
    latest = FundProductSummaryResult.objects.filter(attempt__code__in=codes,
        status='SUCCEEDED', completed_at__lte=at).annotate(rank=Window(
            expression=RowNumber(), partition_by=F('attempt__code'),
            order_by=[F('snapshot__payload__publication_date').desc(), F('completed_at').desc(), F('id').desc()]
        )).filter(rank=1).values_list('attempt__code', 'snapshot__payload')
    for code, row in latest:
        if code not in packaged or row['publication_date'] >= packaged[code]['publication_date']:
            packaged[code] = row
    return {code: row.get('comprehensive_rate') for code, row in packaged.items()}


@display_get(asset_get, selectors=('bucket',), paginated=True, cache_version=pool_version)
def fund_pool(ctx, query):
    pointer = FundUniverseCurrent.objects.select_related('publication__snapshot').filter(pk=1).first()
    snapshot = pointer.publication.snapshot if pointer else None
    data = dict(members=[], coverage=dict(state='NOT_EVALUATED', complete=False,
        reason='ACCEPTED_UNIVERSE_UNAVAILABLE'), snapshot_version=None, manifest_hash=None,
        official_dates=[], evaluated_at=None, evaluated_at_reason='EVALUATION_TIMESTAMP_NOT_PERSISTED',
        source_snapshot_created_at=None, valuation_input_binding='NOT_CAPTURED_AS_UNIVERSE')
    if snapshot is None:
        return data, page([], query)[1]
    data.update(snapshot_version=snapshot.snapshot_version, manifest_hash=snapshot.manifest_hash,
        source_snapshot_id=str(snapshot.pk), official_dates=snapshot.official_dates,
        publication_version_date=snapshot.publication_version_date,
        assessment_cutoff=snapshot.assessment_cutoff, source_snapshot_created_at=snapshot.created_at)
    try:
        # Reuse WU014's accepted completeness check; no source or physical file read.
        validate_persisted_snapshot(snapshot, require_present=False)
    except (ValidationError, ValueError, KeyError, TypeError):
        data['coverage'] = dict(state='NOT_EVALUATED', complete=False,
            reason='ACCEPTED_UNIVERSE_COVERAGE_UNVERIFIED')
        return data, page([], query)[1]
    data['coverage'] = dict(state=snapshot.coverage_state, complete=snapshot.coverage_state == 'COMPLETE',
        evidence=snapshot.coverage, scope='ACCEPTED_OFFICIAL_SNAPSHOT')
    # WU016 has append-only versioned observations rather than a current pointer.
    # Its publication contract orders complete batches by created_at/version.
    latest = PurchaseConstraintObservation.objects.filter(upstream_snapshot=snapshot,
        validation_status='ACCEPTED').order_by('-created_at', 'snapshot_version').first()
    constraints = list(PurchaseConstraintObservation.objects.filter(snapshot_version=latest.snapshot_version,
        upstream_snapshot=snapshot).order_by('share_code')) if latest else []
    by_code = {r.share_code: r for r in constraints}
    constraints_complete = False
    if latest:
        try:
            accepted = accepted_constraints(snapshot_version=latest.snapshot_version)
            constraints_complete = (accepted.upstream_manifest_hash == snapshot.manifest_hash
                and accepted.upstream_snapshot_version == snapshot.snapshot_version
                and all(r.manifest_hash == accepted.manifest_hash for r in constraints)
                and tuple(r.payload for r in constraints) == tuple(f.payload() for f in accepted.facts))
        except (ValueError, TypeError, KeyError):
            pass
    data['constraint_source'] = dict(snapshot_version=latest.snapshot_version if latest else None,
        manifest_hash=latest.manifest_hash if latest else None,
        coverage='COMPLETE' if constraints_complete else 'PARTIAL_OR_UNAVAILABLE',
        coverage_basis='ACCEPTED_WU016_PAYLOAD_MANIFEST' if constraints_complete else None)
    from pam.market.fund_disclosure_store import (
        VERSION, current_events, current_metadata, has_pending_announcements, disclosure_index, select_current_channels,
    )
    from pam.market.contracts import canonical
    metadata = current_metadata()
    for parent in list(metadata):
        try: metadata[parent].clean()
        except (ValidationError, ValueError, KeyError, TypeError): metadata.pop(parent)
    at = timezone.now()
    disclosures = current_events(at=at)
    for disclosure in disclosures: disclosure.clean()
    disclosure_map = {str(r.pk):r for r in disclosures}
    today = at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    indexed = disclosure_index(disclosures, today)
    if disclosures:
        data['constraint_source'] = dict(snapshot_version=VERSION,
            manifest_hash=sha256(canonical([latest.manifest_hash if latest else None,
                [(str(r.pk),r.payload_hash) for r in disclosures]]).encode()).hexdigest(),
            coverage='PARTIAL_OR_UNAVAILABLE' if has_pending_announcements(disclosures, on_date=today) else 'COMPLETE',
            coverage_basis='IMMUTABLE_V1_AND_CURRENT_NOTICE_RECORDS')
    data['display_scope'] = 'CNY_ONLY'
    from pam.market.fund_data_status import latest_catalog_checks
    catalogue_checks=latest_catalog_checks()
    members = snapshot.members.filter(currency='CNY').order_by('share_code')
    if 'bucket' in query:
        members = members.filter(target_index=query['bucket'].upper())
    members, pagination = queryset_page(members, query)
    batch = nav_batch(member.share_code for member in members)
    from pam.market.nav_collection_scope import read_nav_codes
    owner = ctx.manifest.get('owner_id')
    active = read_nav_codes(at=at, owner_id=owner) if owner is not None else set()
    rates = pool_fee_rates({member.share_code for member in members}, at)
    rows = []
    for member in members:
        bucket = {'SP500': 'sp500', 'NASDAQ100': 'nasdaq100'}[member.target_index]
        groups = {f['group']: f for f in member.payload['fields']}
        direct = groups['DIRECT_SALES_ELIGIBILITY']
        direct_value = json.loads(direct['value_json'])
        fact = by_code.get(member.share_code)
        used = bool(fact and ctx.used('purchase_constraint', fact.pk))
        row = dict(share_code=member.share_code, parent_code=member.parent_code,
            share_class=member.share_class, currency=member.currency, target_index=bucket,
            comprehensive_rate=rates.get(member.share_code),
            manager_name=member.payload['manager_name'], business_state=member.business_state,
            direct_sales_eligibility=direct_value['direct_sales_eligibility'],
            direct_sales_evidence_basis=member.direct_sales_evidence_basis,
            availability_evidence_basis=member.availability_evidence_basis,
            policy_id=member.policy_id, policy_version=member.policy_version,
            policy_effective_date=member.policy_effective_date,
            official_source_claim=direct['official_source_claim'],
            provenance_category=member.direct_sales_evidence_basis,
            source_member_id=str(member.pk), source_snapshot_id=str(snapshot.pk),
            purchase_status=fact.status if fact else None, limit_text=fact.limit_text if fact else None,
            limit_unit=fact.limit_unit if fact else None, effective_date=fact.effective_date if fact else None,
            source_date=fact.source_date if fact else None, checked_at=fact.checked_at if fact else None,
            fetched_at=fact.fetched_at if fact else None,
            constraint_revision=fact.revision if fact else None,
            constraint_observation_id=str(fact.pk) if fact else None,
            channel=fact.channel if fact else None,scope=fact.constraint_scope if fact else None,
            threshold_inclusive=fact.payload.get('threshold_inclusive') if fact else None,
            aggregation_codes=fact.payload.get('aggregation_codes') if fact else None,
            purchase_status_reason=None if fact else 'ACCEPTED_PURCHASE_CONSTRAINT_UNAVAILABLE',
            candidate_nav=candidate_nav(ctx, member.share_code, member.share_class, member.currency, active=active, batch=batch),
            used_in_current_run=False,
            valuation_input_binding=dict(universe_member='NOT_CAPTURED_AS_UNIVERSE',
                purchase_constraint_used_in_current_run=used,
                purchase_constraint_identity=str(fact.pk) if used else None))
        rows.append(row)
        current_metadata_row = metadata.get(member.parent_code)
        share_metadata = current_metadata_row.payload['shares'].get(member.share_code) if current_metadata_row else None
        row.update(share_name=share_metadata['share_name'] if share_metadata else None,
            catalog_check=catalogue_checks.get(member.share_code),
            manager_name=current_metadata_row.payload.get('manager_name') if current_metadata_row else row['manager_name'],
            fund_name=current_metadata_row.payload['fund_name'] if current_metadata_row else None,
            metadata_identity=str(current_metadata_row.pk) if current_metadata_row else None,
            metadata_observed_at=current_metadata_row.observed_at.isoformat() if current_metadata_row else None)
        channels = select_current_channels(member.share_code, on_date=today, baseline=fact, indexed=indexed)
        row['channels'] = {}
        for name, value in channels.items():
            rule = value or {'status': 'UNKNOWN', 'reason': 'NO_KNOWN_EFFECTIVE_CONSTRAINT'}
            item = {key: rule.get(key) for key in ('status', 'limit_unit', 'channel', 'scope',
                'threshold_inclusive', 'aggregation_codes', 'effective_date', 'source_date', 'reason', 'notes')}
            item['limit_text'] = rule.get('limit')
            if not item['channel']:
                item['channel'] = 'OTHER' if name == 'agent' else 'MANAGER_OWN_DIRECT'
            if rule.get('input_kind') == 'fund_disclosure' and rule['status'] == 'UNKNOWN':
                item['reason'] = disclosure_map[rule['disclosure_identity']].payload['reason']
            row['channels'][name] = item
        selected = channels['direct']
        if selected and selected.get('parser_version') == 'SOURCE04_REVIEWED_V2':
            row.update(purchase_status=selected['status'], constraint_revision=selected['revision'],
                       **{key: row['channels']['direct'][key] for key in (
                           'channel', 'scope', 'limit_text', 'limit_unit', 'threshold_inclusive', 'aggregation_codes')})
        if selected and selected.get('input_kind')=='fund_disclosure':
            origin=disclosure_map[selected['disclosure_identity']]
            row.update(purchase_status=selected['status'],limit_text=selected['limit'],limit_unit=selected['limit_unit'],
                effective_date=selected['effective_date'],source_date=selected['source_date'],
                checked_at=origin.observed_at,fetched_at=origin.evidence.fetched_at,
                constraint_revision=selected['revision'],constraint_observation_id=str(origin.pk),
                channel=selected['channel'],scope=selected['scope'],threshold_inclusive=selected['threshold_inclusive'],
                aggregation_codes=selected['aggregation_codes'],
                purchase_status_reason=origin.payload['reason'] if selected['status']=='UNKNOWN' else None)
            live_used=ctx.used('fund_disclosure',origin.pk)
            row['valuation_input_binding'].update(purchase_constraint_used_in_current_run=live_used,
                purchase_constraint_identity=str(origin.pk) if live_used else None)
            if row['business_state']!='INELIGIBLE':
                row.update(business_state='CURRENTLY_AVAILABLE' if selected['status'] in ('OPEN','LIMITED') else
                    'TEMPORARY_CURRENT_EXCLUSION' if selected['status']=='SUSPENDED' else 'UNRESOLVED',
                    availability_evidence_basis='OFFICIAL_CURRENT_POSITIVE' if selected['status'] in ('OPEN','LIMITED') else
                    'OFFICIAL_CURRENT_SUSPENSION' if selected['status']=='SUSPENDED' else 'CURRENT_NOTICE_UNRESOLVED')
        elif selected and selected['status']=='UNKNOWN' and selected.get('reason')=='CONFLICTING_DISCLOSURES':
            row.update(purchase_status='UNKNOWN',limit_text=None,limit_unit=None,
                purchase_status_reason='CONFLICTING_DISCLOSURES',constraint_observation_id=None,
                constraint_revision=None,channel=None,scope=None,threshold_inclusive=None,aggregation_codes=None,
                effective_date=None,source_date=None,checked_at=None,fetched_at=None)
            row['valuation_input_binding'].update(purchase_constraint_used_in_current_run=False,purchase_constraint_identity=None)
            if row['business_state']!='INELIGIBLE':
                row.update(business_state='UNRESOLVED',availability_evidence_basis='CURRENT_NOTICE_UNRESOLVED')
    data['members'] = rows
    return data, pagination


@endpoint('POST')
def overlap(request):
    if hasattr(request, 'session'):
        request.session.modified = False
    # Keep the common size, field, duplicate-key and nonfinite checks, then
    # read numeric NAV fractions directly from their original decimal tokens.
    _body(request, set(), optional=('valuation_date', 'funds', 'direct_holdings'), max_bytes=512000)
    try:
        body = json.loads(request.body, parse_float=Decimal)
    except DecimalException:
        return error(request, 'INVALID_DISCLOSURE', 'Invalid decimal.', 400)
    funds = body.get('funds', [])
    direct = body.get('direct_holdings', [])
    if request.GET or not isinstance(funds, list) or not isinstance(direct, list):
        return error(request, 'INVALID_DISCLOSURE', 'Expected holding lists.', 400)
    try:
        now = timezone.now()
        today = now.astimezone(CST).date()
        day = date.fromisoformat(body['valuation_date']) if 'valuation_date' in body else today
        if day > today:
            raise ValueError
    except (TypeError, ValueError):
        return error(request, 'INVALID_VALUATION_DATE', 'Invalid valuation date.', 400)
    with read_transaction(), arithmetic():
        if 'funds' in body or 'direct_holdings' in body:
            data = dict(calculate_overlap(funds, direct, day), mode='MANUAL')
            if not funds:
                data.update(manual_owner_hint(request.user.pk, day, now))
        else:
            data = owner_portfolio(request.user.pk, day if 'valuation_date' in body else None, now)
            day = data['owner_valuation_date'] or day
        return json_response(request, dict(data=data, valuation_date=day))


@endpoint('GET')
def portfolio_disclosures(request):
    from .display_snapshot_response import etag_matches
    from .display_snapshots import digest

    session = getattr(request, 'session', None)
    changed = session is None or getattr(request, 'pam_session_changed', session.modified)
    if session is not None and not changed:
        session.modified = False
    now = timezone.now()
    try:
        if set(request.GET) - {'valuation_date'} or len(request.GET.getlist('valuation_date')) > 1:
            raise ValueError
        day = date.fromisoformat(request.GET['valuation_date']) if request.GET else None
        if day and day > now.astimezone(CST).date():
            raise ValueError
    except ValueError:
        return error(request, 'INVALID_VALUATION_DATE', 'Invalid valuation date.', 400)
    with read_transaction(), arithmetic():
        data = owner_portfolio(request.user.pk, day, now)
        body = dict(data=data, valuation_date=data['owner_valuation_date'] or day or now.astimezone(CST).date())
    if (changed or not session.session_key or not data.get('run_id') or data.get('reason')
            or data.get('owner_lookup_reason') or data.get('status') == 'MANUAL_REVIEW_REQUIRED'):
        return json_response(request, body)
    token = digest([request.user.pk, session.session_key, request.path, request.GET.dict(), body])
    etag = f'W/"{token}"'
    headers = {'ETag': etag, 'Cache-Control': 'private, no-cache, must-revalidate', 'Vary': 'Cookie'}
    validator = request.headers.get('If-None-Match', '')
    # A wildcard does not establish that the client has this session's representation.
    if etag_matches(validator, etag):
        return HttpResponse(status=304, headers=headers)
    return json_response(request, body, headers=headers)
