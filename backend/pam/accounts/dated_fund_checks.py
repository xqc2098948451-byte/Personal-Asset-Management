"""Owner-scoped reconciliation of one holding on one business date."""
from datetime import date
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from pam.core.transactions import read_generation
from pam.core.values import utc_now, utc_text
from pam.market.calendar_runtime import snapshot_context
from .errors import ConfirmationError
from .fund_reconciliation import actual_values, compare, predict_check, _captured_navs
from .funds import MONEY, UNITS, digest, scaled
from .models import DatedFundCheck, DCAPlanRevision, FundCalculationCheck


def records_for(holding, day):
    regular = FundCalculationCheck.objects.filter(holding_revision__holding=holding,
        holding_revision__as_of_date=day).select_related('holding_revision__confirmation')
    rows = [(row.holding_revision.confirmation.published_generation, dict(**row.payload,
        id=str(row.pk), checked_at=utc_text(row.created_at), historical_only=False)) for row in regular]
    for row in DatedFundCheck.objects.filter(holding=holding, as_of_date=day):
        rows.append((row.published_generation, dict(**row.payload['check'], id=str(row.pk),
            checked_at=utc_text(row.created_at), historical_only=True)))
    return [record for _, record in sorted(rows, key=lambda pair: pair[0], reverse=True)]


def basis_for(holding, latest, day, nav_date):
    now = utc_now()
    if day > now.astimezone(ZoneInfo('Asia/Shanghai')).date() or nav_date and nav_date > day:
        raise ConfirmationError('INVALID_FUND_CHECK_DATE')
    records = records_for(holding, day)
    existing = next((row for row in records if (row.get('reported') or {}).get('nav_date')
        == (nav_date.isoformat() if nav_date else None)), None)
    baseline = holding.revisions.filter(as_of_date__lt=day).order_by('-as_of_date', '-confirmation__published_generation').first()
    if existing:
        prediction = existing['prediction']
        frozen = existing.get('date_basis', {})
        plan = frozen.get('plan')
        day_nav = frozen.get('day_nav', prediction.get('valuation_nav') if prediction.get('valuation_date') == day.isoformat() else None)
        baseline_id = frozen.get('baseline_revision_id', prediction.get('baseline_revision_id'))
        baseline_day = frozen.get('baseline_date', prediction.get('start'))
    else:
        plan_row = DCAPlanRevision.objects.filter(plan__owner_id=holding.owner_id, plan__fund_id=holding.fund_id,
            plan__module=holding.module, as_of_date__lte=day).order_by('-confirmation__published_generation').first()
        from .confirmation import dca_fact
        plan = dict(**dca_fact(plan_row), revision_id=str(plan_row.pk)) if plan_row and not plan_row.removed else None
        day_nav = _captured_navs(holding.fund.fund_code, day, day, now).get(day.isoformat())
        baseline_id = str(baseline.pk) if baseline else None
        baseline_day = baseline.as_of_date.isoformat() if baseline else None
        with snapshot_context(now):
            prediction = predict_check(holding, baseline, day, nav_date, now, read_generation())
    mode = 'HISTORICAL' if day < latest.as_of_date else 'CURRENT'
    # Historical input must never inherit pending attribution from a later revision.
    source = holding.revisions.filter(as_of_date__lte=day).order_by('-as_of_date', '-confirmation__published_generation').first()
    from .confirmation import holding_fact
    transit = holding_fact(source)['in_transit'] if source else {'kind': 'NONE'}
    if transit['kind'] != 'NONE' and 'REPORTED_PENDING_BASIS_UNRESOLVED' not in prediction['reasons']:
        prediction = dict(prediction, reasons=[*prediction['reasons'], 'REPORTED_PENDING_BASIS_UNRESOLVED'],
            expected=dict.fromkeys(prediction['expected']))
    basis = dict(holding_id=str(holding.pk), as_of_date=day.isoformat(), nav_date=nav_date.isoformat() if nav_date else None,
        latest_revision_id=str(latest.pk), baseline_revision_id=baseline_id, baseline_date=baseline_day,
        day_nav=day_nav, plan=plan, mode=mode, in_transit=transit, prediction=prediction,
        previous_check_id=records[0]['id'] if records else None)
    return dict(**basis, basis_hash=digest(basis), records=records)


def check_candidate(candidate, latest):
    change = candidate['changes'][0]
    nav_date = change['reported']['nav_date']
    basis = basis_for(latest.holding, latest, date.fromisoformat(candidate['as_of']), date.fromisoformat(nav_date) if nav_date else None)
    if candidate['fund_check_basis'] != basis['basis_hash'] or change['in_transit'] != basis['in_transit']:
        raise ConfirmationError('STALE_FUND_CHECK_BASIS', 409)
    manifest = {key: value for key, value in basis.items() if key not in ('records', 'basis_hash', 'prediction')}
    actual = actual_values(SimpleNamespace(units_scaled=scaled(change['units'], UNITS),
        total_cost_minor=scaled(change['total_cost'], MONEY)), change['reported'])
    return dict(mode=basis['mode'], date_basis=manifest, baseline_revision_id=basis['baseline_revision_id'], prediction=basis['prediction'],
        comparison=compare(basis['prediction'], actual), reported=change['reported'], previous_check_id=basis['previous_check_id'])


def receipt(row):
    return dict(id=str(row.pk), module=row.holding.module, period=row.as_of_date.isoformat()[:7],
        as_of_date=row.as_of_date.isoformat(), confirmed_at=utc_text(row.created_at), preview_id=str(row.preview_id),
        content_hash=row.content_hash, published_generation=row.published_generation, historical_only=True)
