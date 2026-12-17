import { pagination, readEnvelope } from '../read/contracts'
import { day, dictionary, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'
import { readMinor, showMinor } from '../finance/contracts'
import { maskMoney } from '../theme/privacy'

export const filters = { all: '全部流水', external: '外部收支', investment: '投资交易', debt: '负债还款', calibration: '余额校对', dca: '定投与模拟' }
export const checkNames: Record<string, string> = {
  financial_state: '财务设置', cash_confirmation: '现金确认', bond_confirmation: '债券确认', liabilities: '负债本金',
  salary: '工资依据', dca_budget: '定投预算', expense_budget: '支出预算', ledger: '现金总账',
  checkpoint: '账本检查点', actual_revisions: '实际修订', cash_bridge: '余额衔接',
}
const minor = nullable(readMinor)
const event = shape({
  id: text, kind: text, as_of_date: day, amount_minor: readMinor, label: text, simulation_id: nullable(text),
  actual_revision_id: nullable(text), plan_id: nullable(text), plan_revision_id: nullable(text), generation: integer,
  category: oneOf('external', 'investment', 'debt', 'calibration', 'dca'), classification_basis: oneOf('LABEL', 'KIND'),
  balance_before_minor: minor, balance_after_minor: minor, delta_minor: minor,
})
const reconciliation = shape({
  state: text, reason: nullable(text), events: list(event),
  cash_bridge: nullable(shape({ ledger_balance_minor: minor, bound_deduction_net_minor: readMinor,
    balance_check_absorbed_minor: readMinor, available_minor: minor })),
  cash_budget: nullable(shape({ remaining_fixed_minor: minor })),
  dca_budget: nullable(shape({ remaining_minor: minor })),
  checks: dictionary(shape({ status: oneOf('PASS', 'FAIL', 'UNKNOWN', 'NOT_APPLICABLE'), reason: nullable(text) })),
  in_transit: shape({
    simulated_investments: nullable(list(event)),
    bound_dca_deductions: nullable(list(shape({ identity: text, fund_code: nullable(text), pending_minor: readMinor }))),
    holding_pending_inputs: nullable(list(shape({ holding_id: text, fund_code: nullable(text), pending_kind: text,
      pending_amount_minor: minor }))),
  }),
})

export function readReconciliation(raw: unknown) {
  const value = readEnvelope(raw, 'asset-read-v1', reconciliation)
  const page = pagination(record(raw).pagination)
  if (!page.limit || value.data.events.length !== Math.min(page.limit, Math.max(0, page.count - page.offset))) invalid()
  return { ...value, page }
}

export function cashAmount(value?: number | string | null) {
  return value == null ? '待核验' : maskMoney(showMinor(value))
}

export function transitGroups(input: ReturnType<typeof reconciliation>['in_transit']) {
  return [
    { title: '模拟投资', items: input.simulated_investments?.map(e => ({ label: e.label || e.as_of_date, amount: e.amount_minor })) },
    { title: '绑定定投扣款', items: input.bound_dca_deductions?.map(e => ({ label: e.fund_code || e.identity, amount: e.pending_minor })) },
    { title: '持仓在途输入', items: input.holding_pending_inputs?.map(e => ({ label: (e.fund_code || e.holding_id) + ' · ' + e.pending_kind, amount: e.pending_amount_minor })) },
  ]
}
