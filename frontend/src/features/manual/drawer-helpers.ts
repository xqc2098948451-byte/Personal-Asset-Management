import { bondBankCode, bondBanks } from '../../api/bond-banks'
import { centsText } from './bond-lots'
import { copy, dcaIdentity, facts, identity } from './types'
import type { CashKind, ChangeSummary, Fact, FundingSource, ManualCandidate, ManualContext, ManualModule } from './types'

export const cashNames = { EMERGENCY: '现金余额（旧记录）', INVESTMENT: '现金余额', PENDING_ALLOCATION: '待分配现金（旧记录）', FIXED_EXPENSE: '固定支出' }

export function buildFundingOptions(draft?: ManualCandidate, context?: ManualContext | null) {
  const options = context?.funding_options
  if (!draft || !context || draft.module === 'cash' || !draft.changes.length || !options) return []
  const choices: { label: string; source: FundingSource }[] = []
  if (options.baseline_date && draft.as_of <= options.baseline_date) {
    choices.push({ label: `补录期初持仓（现金基线 ${options.baseline_date}）`, source: { kind: 'HISTORICAL' } })
  }
  if (options.anchor?.as_of === draft.as_of) {
    choices.push({ label: `与 ${options.anchor.as_of} 余额校对对账`, source: { kind: 'HISTORICAL', anchor_id: options.anchor.id } })
  }
  const change = draft.changes[0]
  if (draft.changes.length === 1 && change && 'holding_id' in change) {
    const code = 'fund_code' in change ? change.fund_code : context.holdings?.find(row => row.holding_id === change.holding_id)?.fund_code
    for (const row of options.pending) if (row.code === code && row.date <= draft.as_of) {
      choices.push({ label: `待结算定投资金 · ${row.date} · ${centsText(BigInt(row.amount_minor))} 元`,
        source: { kind: 'PENDING_INVESTMENT', simulation_id: row.id } })
    }
    for (const row of options.reserves) if (row.code === code && row.date <= draft.as_of) {
      choices.push({ label: `已扣款定投 · ${row.date} · ${centsText(BigInt(row.amount_minor))} 元`,
        source: { kind: 'DCA_RESERVE', deduction_id: row.id } })
    }
  }
  return choices
}

export function fundingKey(source: unknown) { return source ? JSON.stringify(source) : '' }

export function bondShortName(row: Fact, names?: ReadonlyMap<string, string>) {
  if (typeof row.bond_code !== 'string') return undefined
  return names?.get(row.bond_code)?.trim()
    || (typeof row.bond_name === 'string' ? row.bond_name.trim() : undefined)
}

export function resolveRowId(row: Fact) { return row.holding_id ?? row.position_id ?? '' }

export function resolveRowTitle(row: Fact, module: ManualModule, showBank = true,
  names?: ReadonlyMap<string, string>, quotes?: readonly { instrument_code: string; name: string }[]) {
  if (module === 'bond' && typeof row.bond_code === 'string') {
    const code = row.bond_code
    const name = bondShortName(row, names) || quotes?.find(quote => quote.instrument_code === code)?.name.trim()
    const label = name && name !== code ? `${name} ${code}` : code
    return showBank ? `${label} · ${bondBanks[bondBankCode(row.bank_code)]}` : label
  }
  return String(row.fund_code ?? row.bond_code ?? row.storage_label ?? cashNames[row.cash_kind as CashKind] ?? resolveRowId(row))
}

export function buildLabels(current: Fact[], rowTitle: (row: Fact) => string,
  draft?: ManualCandidate, context?: ManualContext | null): Record<string, string> {
  const result = Object.fromEntries(current.map(row => [resolveRowId(row), rowTitle(row)]))
  for (const change of draft?.changes ?? []) if (change.operation === 'CREATE') {
    result[identity(change)] = 'fund_code' in change ? change.fund_code || '新增基金' : 'bond_code' in change
      ? change.bond_code || '新增债券' : 'cash_kind' in change && change.cash_kind ? cashNames[change.cash_kind] : '新增事实'
  }
  for (const plan of context?.dca_plans ?? []) result[plan.plan_id] = plan.fund_code
  for (const plan of draft?.dca_changes ?? []) if (plan.plan_id && plan.operation === 'CREATE') result[plan.plan_id] = plan.fund_code || '新增基金'
  return result
}

export function formatFactAmount(value: unknown) {
  const row = value as { value?: string; unit?: string } | null
  return row?.value ? `${row.value} ${row.unit === 'CNY' ? '元' : '份'}` : '未提供'
}

export function factBalance(row: Fact) { return row.units ?? row.amount ?? (row.quantity as { face_amount?: unknown } | undefined)?.face_amount }

export function economicFields(row: Fact, module: ManualModule): Record<string, unknown> {
  const keys = module === 'cash' ? ['amount', 'intended_asset', 'currency', 'cash_kind', 'storage_label', 'planned_use']
    : module === 'bond' ? ['quantity', 'total_cost', 'purchase_lots', 'bank_code'] : ['units', 'total_cost', 'in_transit']
  return Object.fromEntries(keys.map(key => [key, row[key] === undefined ? null : copy(row[key])]))
}

export function buildConflictSummary(module: ManualModule, draft: ManualCandidate | undefined, baseline: Fact[],
  context?: ManualContext | null, latestContext?: ManualContext | null): ChangeSummary {
  if (!latestContext || !draft) return {}
  const latest = facts(latestContext)
  function previous(id: string) {
    const old = latest.find(row => resolveRowId(row) === id)
    return old ? { ...economicFields(old, module), as_of_date: old.as_of_date, archived: old.archived ?? false } : null
  }
  const changes = draft.changes.map(change => {
    const id = identity(change)
    return { holding_id: id, operation: change.operation, old: previous(id),
      new: { ...change, as_of_date: draft.as_of } as Record<string, unknown> }
  })
  for (const carry of draft.carry_forward) {
    const id = identity(carry), row = baseline.find(item => resolveRowId(item) === id)
    changes.push({ holding_id: id, operation: 'REVISE', old: previous(id),
      new: row ? { ...economicFields(row, module), as_of_date: draft.as_of } : {} })
  }
  const dca = draft.dca_changes.map(plan => ({ holding_id: plan.holding_id, plan_id: plan.plan_id, operation: plan.operation,
    old: latestContext.dca_plans?.find(row => (plan.plan_id ? row.plan_id : row.holding_id) === dcaIdentity(plan)) ?? null,
    new: { ...plan } as Record<string, unknown> }))
  for (const carry of draft.carry_forward) {
    if (!('include_dca' in carry) || !carry.include_dca) continue
    const plan = context?.dca_plans?.find(row => row.holding_id === carry.holding_id)
    dca.push({ holding_id: carry.holding_id, plan_id: undefined, operation: 'REVISE',
      old: latestContext.dca_plans?.find(row => row.holding_id === carry.holding_id) ?? null,
      new: plan ? copy(plan) : {} })
  }
  return { [module === 'cash' ? 'cash_positions' : 'holdings']: changes, dca_plans: dca }
}
