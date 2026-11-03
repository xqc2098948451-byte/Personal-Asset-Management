"""Exact settled fund summaries from one captured module, never partial sums."""
from decimal import Decimal

from .context import (InputDate, Reason, MAX_REFERENCES, canonical_json,
    evaluate_decimal, make_metric)
from .valuation import FundValuation, FundValuationInput


POLICY = 'fund-summary-v1'
ZERO = Decimal(0)


def summarize_funds(context, module, holdings, confirmation):
    """Keep account-only cost/units available independently of market readiness.

    A missing valuation remains a member: it cannot turn a known subset into a
    module total. P/L uses the existing settled valuation and eligibility rules;
    return divides total P/L by total cost, never averages fund returns.
    """
    if module not in ('equity', 'gold'):
        raise ValueError('Fund summary module required.')
    if confirmation is not None and (not isinstance(confirmation, InputDate)
            or confirmation.kind != 'account_confirmation'
            or confirmation.reference.entity_type != 'account_confirmation'
            or confirmation.reference.version != 1):
        raise ValueError('Exact account confirmation identity/date required.')
    if not isinstance(holdings, tuple) or len(holdings) > MAX_REFERENCES:
        raise ValueError('Bounded immutable fund vector required.')
    for item, valuation in holdings:
        if not isinstance(item, FundValuationInput) or item.asset_class != module:
            raise ValueError('Matching fund module required.')
        if valuation is not None and (not isinstance(valuation, FundValuation)
                or valuation.inputs != item or valuation.market_value.context != context):
            raise ValueError('Fund valuation must belong to the captured inputs/context.')
    holdings = tuple(sorted(holdings, key=lambda row: canonical_json(row[0].holding_revision_ref)))
    dates = tuple(InputDate('account', item.holding_revision_ref, item.account_as_of_date)
        for item, _ in holdings)
    refs = tuple(item.holding_revision_ref for item, _ in holdings)
    reason = None if confirmation is not None else Reason.HISTORY_INCOMPLETE
    if len(set(refs)) != len(refs):
        reason = reason or Reason.DUPLICATE_COMPONENT
    if confirmation is not None:
        dates += (confirmation,)
        refs += (confirmation.reference,)

    def metric(name, values, unit, problem, dependencies, input_dates=dates, provenance=refs):
        value = None
        if problem is None:
            value, problem = evaluate_decimal(lambda: sum(values, ZERO))
        return make_metric(context, value, unit, input_dates, provenance,
            inputs={'policy': POLICY, 'module': module, 'metric': name,
                'confirmation': confirmation, 'dependencies': dependencies}, reason=problem)

    account_inputs = tuple({'revision': item.holding_revision_ref,
        'as_of_date': item.account_as_of_date, 'units': item.settled_units}
        for item, _ in holdings)
    units = metric('units', (item.settled_units for item, _ in holdings), 'fund_units', reason, account_inputs)
    cost_reason = reason
    for item, _ in holdings:
        cost_reason = cost_reason or (Reason.COST_MISSING if item.confirmed_total_cost is None else
            Reason.UNIT_MISMATCH if item.cost_currency != 'CNY' else
            Reason.COST_BASIS_UNRESOLVED if item.in_transit is not None
                and item.in_transit.included_in_total_cost != 'NO' else None)
    cost_inputs = tuple({'revision': item.holding_revision_ref, 'as_of_date': item.account_as_of_date,
        'cost': item.confirmed_total_cost, 'currency': item.cost_currency,
        'pending_cost_inclusion': item.in_transit.included_in_total_cost if item.in_transit else None}
        for item, _ in holdings)
    cost = metric('total_cost', (item.confirmed_total_cost for item, _ in holdings),
        'CNY', cost_reason, cost_inputs)

    profit_reason = reason
    profit_dates, profit_refs, profit_inputs, profit_values = dates, refs, [], []
    for item, valuation in holdings:
        if valuation is None:
            profit_reason = profit_reason or Reason.NUMERIC_RANGE
            profit_inputs.append({'revision': item.holding_revision_ref, 'valuation': None})
            continue
        profit = valuation.unrealized_pl
        profit_reason = profit_reason or profit.not_evaluated_reason or valuation.aggregate_reason
        profit_dates += profit.input_dates
        profit_refs += profit.provenance
        if item.in_transit is not None and item.in_transit.accounting_owner_ref is not None:
            profit_refs += (item.in_transit.accounting_owner_ref,)
        profit_inputs.append({'revision': item.holding_revision_ref,
            'profit': profit.input_hash, 'aggregate_reason': valuation.aggregate_reason})
        profit_values.append(profit.value)
    profit = metric('unrealized_pl', profit_values, 'CNY', profit_reason,
        tuple(profit_inputs), profit_dates, profit_refs)
    return_reason = profit.not_evaluated_reason or cost.not_evaluated_reason
    returned = None
    if return_reason is None:
        if cost.value == ZERO:
            return_reason = Reason.COST_ZERO
        else:
            returned, return_reason = evaluate_decimal(lambda: profit.value / cost.value)
    returned = make_metric(context, returned, 'fraction', (*profit.input_dates, *cost.input_dates),
        (*profit.provenance, *cost.provenance), inputs={'policy': POLICY, 'module': module,
            'metric': 'unrealized_return', 'profit': profit.input_hash, 'cost': cost.input_hash},
        reason=return_reason)
    result = {'total_cost': cost, 'unrealized_pl': profit, 'unrealized_return': returned}
    if module == 'gold':
        result['units'] = units
    return result
