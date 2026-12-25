"""Read public disclosures against a single owner's captured valuation."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import json

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db.models import F, Window
from django.db.models.functions import RowNumber

from pam.calculation.fund_overlap import CST, Review, calculate_overlap
from pam.calculation.fund_portfolio_projection import aggregate_positions, project_details
from pam.calculation.models import ValuationRun
from pam.calculation.portfolio_scenarios import equity_positions
from pam.history.provenance import eligible_publication
from pam.market.fund_portfolio_scope import held_equity_share_codes
from pam.market.models import FundPortfolioDisclosure, FundPortfolioResult, FundShareParentEvidence
from .common import AssetReadError, CurrentAssetReadContext


def _historical(owner, day, now):
    runs = ValuationRun.objects.filter(owner_id=owner, valuation_date=day,
        created_at__lte=now, valuation_at__lte=now).select_related(
            'strategy_version', 'capture', 'assessment').order_by('-valuation_at', '-created_at', '-pk')
    for run in runs:
        run.capture.clean()
        manifest = json.loads(run.capture.manifest)
        if run.capture.manifest != run.input_manifest or any(
                a['entity'].get('owner_id', owner) != owner for a in manifest['accounts']):
            raise Review('INVALID_VALUATION')
        # Verify against the immutable capture, never today's account revisions.
        verified = eligible_publication(run, owner_id=owner, end=day, captured_at=now,
            strategy=dict(id=str(run.strategy_version_id), content_hash=run.strategy_version.content_hash),
            confirmations=manifest['confirmations'], accounts=manifest['accounts'])
        if verified:
            return manifest, {m.metric_key: dict(state=m.state, unit=m.unit, value=m.value)
                              for m in verified[2]}, str(run.pk)
    raise Review('HISTORICAL_VALUATION_UNAVAILABLE')


def manual_owner_hint(owner, day, now):
    """Preserve the legacy no-funds response without mixing dates."""
    try:
        if day < now.astimezone(CST).date():
            manifest, _, _ = _historical(owner, day, now)
        else:
            ctx = CurrentAssetReadContext.load(owner)
            manifest, day = ctx.manifest, ctx.valuation_date
        return dict(owner_fund_codes=sorted(set(equity_positions(manifest).values())), owner_valuation_date=day)
    except AssetReadError as exc:
        return dict(owner_lookup_reason=exc.code)
    except Review as exc:
        return dict(owner_lookup_reason=str(exc))


def _active(manifest):
    effects = manifest.get('dca_deduction_effects', {}).get('funds', {})
    for account in manifest['accounts']:
        ref, entity, data = account['reference'], account['entity'], account['data']
        if (ref['entity_type'] != 'holding_revision' or entity['module'] != 'equity'
                or entity.get('archived_at') or data.get('operation') == 'ARCHIVE'
                or entity.get('currency', data.get('currency', 'CNY')) != 'CNY'):
            continue
        units = data['units_scaled'] + effects.get(entity['id'], {}).get('units_micro', 0)
        if units > 0:
            yield dict(share_code=entity['fund_code'], holding_id=entity['id'], ref_id=ref['id'],
                       is_proxy=False)
    for identity, fund in effects.items():
        if (fund['module'] == 'equity' and not fund['manual_holding'] and fund['confirmed_ref']
                and fund['units_micro'] > 0 and fund.get('currency', 'CNY') == 'CNY'):
            yield dict(share_code=fund['fund_code'], holding_id=identity,
                       ref_id=fund['confirmed_ref']['id'], is_proxy=False)


def _amount(metrics, position):
    metric = metrics.get('fund.' + position['ref_id'] + '.market_value')
    if metric and metric['state'] == 'EVALUATED' and metric['unit'] == 'CNY' and metric['value'] is not None:
        value = Decimal(metric['value'])
        if value.is_finite() and value >= 0:
            return value * 100
    return None


def _stored(codes, day):
    parents = defaultdict(set)
    bindings = FundShareParentEvidence.objects.filter(share_code__in=codes, report_end_date__lte=day)
    for share, parent in bindings.values_list('share_code', 'parent_code').distinct():
        parents[share].add(parent)
    roots = set(codes).union(*parents.values())
    rows = FundPortfolioDisclosure.objects.filter(published_at__lte=day, report_end_date__lte=day).values(
        'id', 'parent_code', 'report_type', 'report_end_date', 'published_at', 'observed_at',
        'document_id', 'payload', 'payload_hash', 'target_etf_code')
    disclosures = defaultdict(list)
    for row in rows.filter(parent_code__in=roots):
        disclosures[row['parent_code']].append(row)
    targets = {r['target_etf_code'] for items in disclosures.values() for r in items if r['target_etf_code']}
    for row in rows.filter(parent_code__in=targets - roots):
        disclosures[row['parent_code']].append(row)
    return disclosures, parents


def _pending(details, valued, now):
    pending = []
    requests = {}
    for detail in details:
        code = detail['share_code']
        missing = detail['disclosure'] is None
        target = detail['coverage_kind'] == 'TARGET_UNAVAILABLE'
        if code in valued and not missing and not target:
            continue
        row = dict(share_code=code, parent_code=detail['parent_code'], target_etf_code=detail['target_etf_code'],
                   valuation_pending=code not in valued, collection_pending=missing or target,
                   coverage_kind=detail['coverage_kind'])
        pending.append(row)
        if missing or target:
            if target:
                root = detail['disclosure']
                key = f"{detail['target_etf_code']}/{root['report_type']}/{root['report_end_date']:%Y%m%d}"
            else:
                key = code + '/LATEST'
            requests.setdefault(key, []).append(row)
    if requests and now:
        results = FundPortfolioResult.objects.filter(
            attempt__request_key__in=requests, completed_at__lte=now).annotate(
                latest=Window(RowNumber(), partition_by=F('attempt__request_key'),
                              order_by=['-completed_at', '-pk'])).filter(latest=1)
        for key, status, reason in results.values_list('attempt__request_key', 'status', 'reason'):
            for row in requests[key]:
                row.update(last_collection_status=status, last_collection_reason=reason or None)
    return pending


def owner_portfolio(owner, requested, now):
    today = now.astimezone(CST).date()
    historical = requested is not None and requested < today
    day = requested or today
    data = dict(calculate_overlap([], [], day), mode='AUTO', funds=[], pending_holdings=[],
                owner_fund_codes=[], owner_valuation_date=None, run_id=None, disclosures=[],
                index_groups=[], index_pairs=[], ungrouped_funds=[])
    try:
        if historical:
            manifest, metrics, run_id = _historical(owner, day, now)
        else:
            try:
                ctx = CurrentAssetReadContext.load(owner)
                manifest, metrics, run_id = ctx.manifest, ctx.metrics, ctx.run_id
                day = date.fromisoformat(ctx.valuation_date)
                if day > today:
                    raise Review('INVALID_VALUATION_DATE')
            except AssetReadError as exc:
                data['owner_lookup_reason'] = exc.code
                manifest, metrics, run_id = dict(accounts=[]), {}, None
        positions = list(_active(manifest))
        for position in positions:
            position['market_value_minor'] = _amount(metrics, position)
        codes = {p['share_code'] for p in positions}
        valued = {p['share_code'] for p in positions if p['market_value_minor'] is not None}
        held = set(codes)
        if not historical:
            held.update(held_equity_share_codes(owner_ids=(owner,), at=now))
        stored, parents = _stored(held, day)
        details = project_details(sorted(held), stored, day, parents)
        summaries = [{k: v for k, v in detail.items() if k != 'holdings'} for detail in details.values()]
        data.update(owner_fund_codes=sorted(codes), owner_valuation_date=day if run_id else None,
                    run_id=run_id, disclosures=summaries,
                    pending_holdings=_pending(summaries, valued, None if historical else now))
        if valued != codes:
            raise Review('MARKET_VALUE_UNAVAILABLE')
        if positions:
            data.pop('reason')
            data.update(aggregate_positions(positions, details))
    except Review as exc:
        data.update(status='MANUAL_REVIEW_REQUIRED', reason=str(exc))
    except (ValidationError, ObjectDoesNotExist, KeyError, TypeError, ValueError, ArithmeticError):
        data.update(status='MANUAL_REVIEW_REQUIRED', reason='INVALID_PORTFOLIO_INPUT')
    return data
