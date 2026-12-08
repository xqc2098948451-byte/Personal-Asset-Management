/** Synthetic wire fixture only; real API/SQLite evidence lives in Playwright. */
import { calculateEntry } from './entry'
import { money, type ChangeSummary, type ManualCandidate, type ManualContext, type PreviewCandidate } from './types'
const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value, (key, text) => key === 'value' && typeof text === 'string'
  ? text.replace(/^0+(?=\d)/, '').replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '') : text)) as T
export function fixturePreview(candidate: PreviewCandidate, context: ManualContext) {
  const raw = copy(candidate), rows = context.cash_positions ?? context.holdings ?? []
  const c: ManualCandidate = { ...raw, changes: raw.changes.map(change => {
    if ('total_cost' in change || !('reported' in change)) return change
    const fund = { ...change, total_cost: money() }
    const cost = calculateEntry(fund, { kind: 'FUND_REPORTED_VALUE', reportedValue: change.reported.market_value.value,
      reportedProfit: change.reported.unrealized_pl.value }).totalCost
    if (cost === null) throw new Error('Invalid synthetic fund report')
    return { ...fund, total_cost: money(cost) }
  }) }
  const fields = c.module === 'cash' ? ['amount', 'currency', 'intended_asset', 'cash_kind', 'storage_label', 'planned_use', 'module'] : c.module === 'bond'
    ? ['quantity', 'total_cost', 'bond_code', 'bank_code', 'module', 'archived', 'purchase_lots'] : ['units', 'total_cost', 'in_transit', 'conflict_status', 'fund_code', 'bucket', 'module', 'archived']
  const pick = (value: Record<string, unknown>) => Object.fromEntries(fields.filter(key => Object.hasOwn(value, key)).map(key => [key, value[key]]))
  const idKey = c.module === 'cash' ? 'position_id' : 'holding_id'
  const holdings: ChangeSummary[string] = c.changes.map(change => {
    const id = (change as unknown as Record<string, string>)[idKey], previous = rows.find(row => row[idKey] === id)
    const next = change.operation === 'ARCHIVE' ? { ...previous, archived: true } : { ...previous, ...change,
      module: c.module, archived: false, conflict_status: 'CLEAR' }
    const archiveCash = c.module === 'cash' && change.operation === 'ARCHIVE'
    return { ...(idKey === 'position_id' ? { position_id: id } : { holding_id: id }), operation: change.operation, old: previous ? { ...pick(previous), ...(archiveCash ? { archived: false } : {}) } : null,
      new: { ...pick(next), ...(archiveCash ? { archived: true } : {}) } }
  })
  for (const carried of c.carry_forward) {
    const id = (carried as unknown as Record<string, string>)[idKey], previous = rows.find(row => row[idKey] === id)!
    holdings.push({ ...(idKey === 'position_id' ? { position_id: id } : { holding_id: id }), operation: 'REVISE', old: pick(previous), new: pick(previous), carry_forward: true })
  }
  const plan = (value: Record<string, unknown>) => Object.fromEntries(['amount', 'frequency', 'active', 'effective_date', 'purchase_terms'].filter(key => Object.hasOwn(value, key)).map(key => [key, value[key]]))
  const plans: ChangeSummary[string] = c.dca_changes.map(change => {
    const existing = [...(context.dca_plans ?? []), ...(context.removed_dca_plans ?? [])]
      .find(row => change.plan_id ? row.plan_id === change.plan_id : row.holding_id === change.holding_id)
    return { ...(change.plan_id ? { plan_id: change.plan_id, fund_code: change.operation === 'CREATE' ? change.fund_code : existing?.fund_code }
      : { holding_id: change.holding_id }), operation: change.operation,
      old: existing ? { ...plan(existing), ...(existing.removed ? { removed: true } : {}) } : null,
      new: change.operation === 'REMOVE' && existing ? { ...plan(existing), active: false, removed: true } : plan({ ...existing, ...change }) }
  })
  for (const carried of c.carry_forward) if ('include_dca' in carried && carried.include_dca) {
    const old = plan(context.dca_plans!.find(row => row.holding_id === carried.holding_id)!)
    plans.push({ holding_id: carried.holding_id, operation: 'REVISE', old, new: old, carry_forward: true })
  }
  for (const change of c.changes) if (change.operation === 'ARCHIVE' && 'holding_id' in change) {
    const old = context.dca_plans?.find(row => row.holding_id === change.holding_id)
    if (old) plans.push({ holding_id: change.holding_id, operation: 'REVISE', old: plan(old), new: { ...plan(old), active: false } })
  }
  const summary: ChangeSummary = c.module === 'cash' ? { cash_positions: holdings } : { holdings, dca_plans: plans }
  return copy({ candidate: c, change_summary: summary })
}
