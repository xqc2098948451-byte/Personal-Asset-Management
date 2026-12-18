"""Owner-only, read-only comparison. No forecast, recalculation, or ledger updates."""
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
from decimal import Decimal
import json

from django.db.models import Exists, F, OuterRef

from pam.calculation.models import CalculatedMetric, CurrentAssessment
from pam.core.transactions import read_generation, read_transaction
from pam.market.models import Observation
from ..dca_deduction import SHANGHAI
from ..models import CashPositionRevision, DCADeductionRecord, DCAPlanRevision, HoldingRevision
from .contracts import Dividend, Holding, exact_sum, validate_statement_draft
from .parsers.efund_contract import money_market_name, normalize_fund_name


def _current(model, using):
    rows = model.objects.using(using)
    return rows.filter(~Exists(rows.filter(previous_revision_id=OuterRef('pk'))))


def _scaled(n, places=2):
    return format(Decimal(n).scaleb(-places), 'f') if n is not None else None


def _sum(rows, field):
    return format(exact_sum(Decimal(getattr(r, field)) for r in rows), 'f')


def _positions(owner_id, using, names, keys):
    positions = defaultdict(list)
    plans = defaultdict(list)
    current = CurrentAssessment.objects.using(using).filter(
        owner_id=owner_id, assessment__run__owner_id=owner_id
    ).values_list('assessment__run_id', 'assessment__run__input_manifest', 'assessment__run__valuation_date').first()
    metrics, effects = {}, {}
    if current:
        run_id, manifest, valuation_date = current
        effects = json.loads(manifest).get('dca_deduction_effects', {}).get('funds', {})
        metrics = dict(CalculatedMetric.objects.using(using).filter(
            run_id=run_id, metric_key__startswith='fund.', metric_key__endswith='.market_value'
        ).values_list('metric_key', 'value'))

    for row in _current(HoldingRevision, using).filter(
        holding__owner_id=owner_id, holding__archived_at=None, confirmation__owner_id=owner_id
    ).exclude(operation='ARCHIVE').select_related('holding__fund').order_by('holding_id'):
        identity = str(row.holding_id)
        metric_key = f'fund.{row.pk}.market_value'
        units = row.units_scaled
        if metric_key in metrics:
            units += effects.get(identity, {}).get('units_micro', 0)
        positions[row.holding.fund.fund_code].append(dict(
            pam_holding_id=identity, pam_module=row.holding.module, pam_units=_scaled(units, 6),
            pam_market_value=metrics.get(metric_key), pam_as_of=row.as_of_date.isoformat(),
            pam_valuation_date=valuation_date.isoformat() if metric_key in metrics else None))

    for row in _current(DCAPlanRevision, using).filter(
        plan__owner_id=owner_id, confirmation__owner_id=owner_id, active=True,
        plan__holding__archived_at=None
    ).exclude(removed=True).select_related('plan__fund').order_by('plan_id'):
        plans[row.plan.fund.fund_code].append(dict(module=row.plan.module, amount=_scaled(row.amount_minor)))

    # Cash has no fund FK. Only exact labels are hints. Never return a storage label or
    # treat a CNY balance as a number of shares.
    lookup = defaultdict(set)
    for code in keys:
        lookup[code].add(code)
        if code in names:
            lookup[names[code]].add(code)
    for label in _current(CashPositionRevision, using).filter(
        position__owner_id=owner_id, confirmation__owner_id=owner_id
    ).exclude(operation='ARCHIVE').exclude(cash_kind='FIXED_EXPENSE').values_list('storage_label', flat=True):
        keys = lookup.get(normalize_fund_name(label or ''))
        if keys and len(keys) == 1:
            positions[next(iter(keys))].append(dict(pam_holding_id=None, pam_module='cash', pam_units=None,
                                                    pam_market_value=None, pam_as_of=None))
    return positions, plans


def _deductions(owner_id, using, start, end):
    first = date.fromordinal(max(1, start.toordinal() - 7))
    last = date.fromordinal(min(date.max.toordinal(), end.toordinal() + 3))
    records = list(DCADeductionRecord.objects.using(using).filter(
        plan__owner_id=owner_id, cash_position__owner_id=owner_id, plan_revision__plan_id=F('plan_id'),
        deduction_date__range=(first, last), status__in=('CONFIRMED', 'PENDING_NAV')
    ).select_related('plan__fund', 'plan_revision').order_by('deduction_date', 'pk'))
    navs = Observation.objects.using(using).filter(kind='nav').in_bulk(
        {r.confirmation_observation_id for r in records if r.confirmation_observation_id})
    for r in records:
        code = r.plan.fund.fund_code
        observation = navs.get(r.confirmation_observation_id)
        nav = None
        if (observation and observation.as_of_date == r.confirmation_nav_date
                and observation.payload.get('instrument') == code and observation.payload.get('currency') == 'CNY'):
            nav = observation.payload['unit_nav']
        confirmed = r.confirmed_at.astimezone(SHANGHAI).date().isoformat() if r.confirmed_at else None
        yield r, dict(fund_key=code, deduction_id=str(r.pk), deduction_date=r.deduction_date.isoformat(),
                      confirm_date=confirmed, amount=_scaled(r.amount_minor), fee=_scaled(r.fee_minor),
                      shares=_scaled(r.confirmed_units_micro, 6), nav=nav, status=r.status)


def _compare(tx, pam):
    fields = dict(amount=tx.amount, fee=tx.fee, shares=tx.confirmed_shares,
                  nav=tx.unit_nav, confirm_date=tx.confirmation_date)
    changed, missing = [], []
    for key, value in fields.items():
        if pam[key] is None or value is None:
            missing.append(key)
        elif (value != pam[key] if key == 'confirm_date' else Decimal(value) != Decimal(pam[key])):
            changed.append(key)
    return changed, missing


def _transactions(trades, records, start, end, labels):
    by_day = defaultdict(set)
    by_confirmation = defaultdict(set)
    for j, (record, pam) in enumerate(records):
        by_day[pam['fund_key'], record.deduction_date.toordinal()].add(j)
        by_confirmation[pam['fund_key'], pam['confirm_date']].add(j)

    # Process explicit DCA purchases first, then compare dates and economic fields.
    choices = defaultdict(list)
    for i, tx in enumerate(trades):
        if tx.tx_type not in ('PURCHASE', 'DCA_PURCHASE') or tx.confirm_status != 'CONFIRMED':
            continue
        key = tx.normalized_fund_key
        day = date.fromisoformat(tx.confirmation_date).toordinal()
        candidates = set(by_confirmation.get((key, tx.confirmation_date), ()))
        for offset in range(8):
            candidates.update(by_day.get((key, day - offset), ()))
        for j in sorted(candidates):
            record, pam = records[j]
            terms = record.plan_revision.purchase_terms or {}
            if terms.get('channel') == 'MANAGER_OWN_DIRECT' and tx.sales_agency not in (
                    'AGENCY_EFUND_DIRECT', 'AGENCY_EFUND'):
                continue
            if terms.get('channel') == 'OTHER' and terms.get('channel_name') != labels.get(tx.sales_agency):
                continue
            changed, missing = _compare(tx, pam)
            rank = (tx.tx_type != 'DCA_PURCHASE', 'confirm_date' in changed or 'confirm_date' in missing,
                    len(changed), len(missing))
            choices[rank].append((i, j, changed, missing))

    used, ambiguous, matches = set(), set(), {}
    for rank in sorted(choices):
        # Freeze both sides of this rank before consuming any candidate.
        by_trade = defaultdict(list)
        by_record = defaultdict(list)
        for i, j, changed, missing in choices[rank]:
            if i not in matches and j not in used and j not in ambiguous:
                by_trade[i].append((j, changed, missing))
                by_record[j].append(i)
        for i, candidates in by_trade.items():
            j, changed, missing = candidates[0]
            if len(candidates) > 1 or len(by_record[j]) > 1:
                ambiguous.update(candidate[0] for candidate in candidates)
                matches[i] = dict(status='AMBIGUOUS', pam=None, differences=[], unavailable=[])
                continue
            used.add(j)
            status = 'DIFFERENCE' if changed else 'AMBIGUOUS' if missing else 'MATCHED'
            matches[i] = dict(status=status, pam=records[j][1], differences=changed, unavailable=missing)
        used.update(j for j, competitors in by_record.items() if len(competitors) > 1)

    result = []
    for i, tx in enumerate(trades):
        if tx.tx_type in ('DIVIDEND_REINVEST', 'CASH_DIVIDEND'):
            continue
        match = matches.get(i, dict(status='STATEMENT_ONLY', pam=None, differences=[], unavailable=[]))
        result.append(dict(fund_key=tx.normalized_fund_key, sales_agency=tx.sales_agency,
                           statement=asdict(tx), **match))
    for j, (_, pam) in enumerate(records):
        day = date.fromisoformat(pam['confirm_date'] or pam['deduction_date'])
        if j not in used and start <= day <= end:
            result.append(dict(fund_key=pam['fund_key'], sales_agency=None, statement=None, pam=pam,
                               status='AMBIGUOUS' if j in ambiguous else 'PAM_ONLY', differences=[], unavailable=[]))
    return result


def _dividends(trades, dividends):
    result = []
    for row in (*trades, *dividends):
        if isinstance(row, Dividend):
            mode = row.mode
        elif row.tx_type in ('DIVIDEND_REINVEST', 'CASH_DIVIDEND'):
            mode = 'REINVEST' if row.tx_type == 'DIVIDEND_REINVEST' else 'CASH'
        else:
            continue
        result.append(dict(fund_key=row.normalized_fund_key, sales_agency=row.sales_agency,
            mode=mode, confirm_date=row.confirmation_date, confirm_status=row.confirm_status,
            shares=row.confirmed_shares, amount=row.amount,
            already_reflected_note='MAY_ALREADY_BE_INCLUDED_IN_UNITS' if mode == 'REINVEST' else None))
    return result


def _holdings(draft, positions, plans, names, labels):
    balances, groups = defaultdict(list), defaultdict(list)
    for r in draft.holdings_snapshot:
        balances[r.normalized_fund_key].append(r)
    for r in (*draft.holdings_snapshot, *draft.transactions, *draft.dividends):
        groups[r.normalized_fund_key, r.sales_agency].append(r)
    agency_groups, comparison = [], []
    for (key, agency), rows in sorted(groups.items()):
        candidates = positions.get(key, [])
        single = candidates[0] if len(candidates) == 1 else {}
        snapshot = [r for r in rows if isinstance(r, Holding)]
        agency_groups.append(dict(fund_key=key, fund_name=names.get(key), sales_agency=agency,
            agency_label=labels.get(agency), pam_holding_id=single.get('pam_holding_id'),
            pam_module=single.get('pam_module'), shares=_sum(snapshot, 'shares') if snapshot else None,
            market_value=_sum(snapshot, 'market_value') if snapshot else None,
            holdings=[asdict(r) for r in snapshot], dca_plans=plans.get(key, [])))
    for key in sorted(balances.keys() | positions.keys()):
        rows, candidates = balances.get(key), positions.get(key, [])
        single = candidates[0] if len(candidates) == 1 else {}
        units = _sum(rows, 'shares') if rows else None
        value = _sum(rows, 'market_value') if rows else None
        if not candidates:
            status = 'STATEMENT_ONLY'
        elif not rows:
            status = 'PAM_ONLY'
        elif single.get('pam_units') is None:
            status = 'AMBIGUOUS'
        elif (Decimal(single['pam_units']) != Decimal(units) or
              single['pam_market_value'] is not None and Decimal(single['pam_market_value']) != Decimal(value)):
            status = 'DIFFERENCE'
        else:
            status = 'MATCHED' if single['pam_market_value'] is not None else 'AMBIGUOUS'
        comparison.append(dict(fund_key=key, fund_name=names.get(key), status=status,
            statement_units=units, statement_market_value=value, pam_units=single.get('pam_units'),
            pam_market_value=single.get('pam_market_value'), pam_as_of=single.get('pam_as_of'),
            pam_valuation_date=single.get('pam_valuation_date'),
            pam_module=single.get('pam_module'), holding_id=single.get('pam_holding_id'),
            cost_basis_flag='COST_BASIS_NOT_IN_STATEMENT' if rows else None))
    return agency_groups, comparison


def reconcile(draft, *, owner_id, using='default', agency_labels=None, fund_names=None):
    draft = validate_statement_draft(draft)
    names, labels = fund_names or {}, agency_labels or {}
    # Parsers classify once. Repeating cross-table cancellation would lose same-table duplicates.
    trades, dividends = draft.transactions, draft.dividends
    keys = {row.normalized_fund_key for row in (*draft.holdings_snapshot, *trades, *dividends)}
    start, end = date.fromisoformat(draft.period_start), date.fromisoformat(draft.period_end)
    with read_transaction(using=using):
        generation = read_generation(using=using)
        positions, plans = _positions(owner_id, using, names, keys)
        records = list(_deductions(owner_id, using, start, end))
    groups, comparison = _holdings(draft, positions, plans, names, labels)
    tx = _transactions(trades, records, start, end, labels)
    divs = _dividends(trades, dividends)
    counts = Counter(item['status'] for item in tx)
    summary = dict(matched=counts['MATCHED'], differences=counts['DIFFERENCE'], pam_only=counts['PAM_ONLY'],
                   statement_only=counts['STATEMENT_ONLY'], ambiguous=counts['AMBIGUOUS'],
                   custody_pairs=len({r.pair_id for r in trades if r.pair_id}), dividends=len(divs),
                   money_market_count=sum(money_market_name(names.get(r.normalized_fund_key, '')) for r in trades))
    return dict(data_generation=generation, summary=summary, agency_groups=groups, tx_diffs=tx,
                dividend_diffs=divs, holding_comparison=comparison)
