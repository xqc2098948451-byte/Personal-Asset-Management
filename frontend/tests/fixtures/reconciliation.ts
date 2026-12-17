import { wire } from './read'

export const date = '2027-05-15'
export const code = '250420'
const payment = { id: 'loan', name: '测试分期', date, overdue: false, amount_minor: 30000,
  available_before_minor: 20000, shortfall_minor: 10000, same_day_total_minor: 30000, same_day_count: 1 }
const forecast = { state: 'READY', reason: null, outstanding_principal_minor: 30000, payments: [payment] }
export const coverage = { ...wire.assets.cash, data: { net_assets: wire.assets.overview.data.personal_total, forecast } }
const step = { date, opening_minor: 23000, fixed_reserve_minor: 2000, dca_reserve_minor: 1000,
  payment_minor: 30000, payments: [payment], intraday_after_payment_minor: -10000, shortfall_minor: 10000,
  salary_minor: 123456, bonds: [{ code, gross_minor: 9900, settled_minor: 1000, net_minor: 8900 }],
  net_bond_minor: 8900, closing_minor: 122356 }
export const timeline = { ...coverage, data: { forecast, timeline: { state: 'READY', reason: null,
  include_cash: true, include_bonds: true, first_unknown_month: null, steps: [
    { ...step, date: '2027-05-01', opening_minor: 23000, fixed_reserve_minor: 0, dca_reserve_minor: 0,
      payment_minor: 0, payments: [], intraday_after_payment_minor: 23000, shortfall_minor: 0,
      salary_minor: 0, bonds: [], net_bond_minor: 0, closing_minor: 23000 }, step,
  ] } } }

const event = { id: 'pending', kind: 'SIMULATED_INVESTMENT', as_of_date: date, amount_minor: 12345,
  label: '模拟申购', simulation_id: null, actual_revision_id: null, plan_id: null, plan_revision_id: null,
  generation: 1, category: 'dca', classification_basis: 'KIND', balance_before_minor: 40000, balance_after_minor: 27655, delta_minor: -12345 }
const events = Array.from({ length: 20 }, (_, i) => ({ ...event, id: String(i), kind: 'INCOME', category: 'external',
  label: '测试收入' + i, amount_minor: 2000, balance_before_minor: i * 2000, balance_after_minor: (i + 1) * 2000, delta_minor: 2000 }))
events.push(event)

export function reconciliation(filter = 'all', offset = 0, limit = 20) {
  const rows = events.filter(e => filter === 'all' || e.category === filter)
  return { ...wire.assets.cash, pagination: { count: rows.length, limit, offset }, data: {
    state: 'READY', reason: null, cash_bridge: { ledger_balance_minor: 27655, bound_deduction_net_minor: 1000,
      balance_check_absorbed_minor: 0, available_minor: 26655 }, cash_budget: { remaining_fixed_minor: 1000 },
    dca_budget: { remaining_minor: 2000 }, events: rows.slice(offset, offset + limit),
    checks: { ledger: { status: 'PASS', reason: null }, salary: { status: 'UNKNOWN', reason: 'SALARY_INPUTS_UNSET' } },
    in_transit: { simulated_investments: [event], bound_dca_deductions: [{ identity: 'bound', fund_code: 'A001', pending_minor: 1000 }],
      holding_pending_inputs: [{ holding_id: 'holding', fund_code: 'B002', pending_kind: 'BUY', pending_amount_minor: '9007199254740993' }] },
  } }
}

export const reads = {
  '/api/v1/finance/coverage/': coverage, '/api/v1/finance/coverage/timeline/': timeline,
  '/api/v1/bonds/cashflows/': { ...wire.assets.cashflows, pagination: { count: 1, limit: 50, offset: 0 },
    data: { ...wire.assets.cashflows.data, cashflows: [{ date, instrument_code: code, received: false,
      date_basis: 'CONTRACTUAL_DATE_ESTIMATE', amount: { ...wire.assets.bonds.data.market_value,
        value: '99.00', state: 'EVALUATED', not_evaluated_reason: null } }] } },
}
