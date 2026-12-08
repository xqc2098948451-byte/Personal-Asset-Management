import { ApiError } from '../../api/client'
import { bondBankCode, isBondBankCode } from '../../api/bond-banks'
import { decodePurchaseTerms } from '../fund-fees/contracts'
import { isBusinessDate, isBusinessPeriod, isUtcText } from './protocol-time'
import { dcaIdentity, facts, identity } from './types'
import type { ConfirmationPreview, ManualCandidate, ManualContext, ManualModule } from './types'

type Row = Record<string, unknown>
const buckets = ['sp500', 'nasdaq100', 'china_low_vol_dividend']
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
function check(condition: unknown): asserts condition { if (!condition) throw new ApiError(0, 'INVALID_RESPONSE') }
function row(value: unknown): Row { check(value && typeof value === 'object' && !Array.isArray(value)); return value as Row }
function keys(value: Row, expected: string[]) { check(Object.keys(value).length === expected.length && expected.every(key => Object.hasOwn(value, key))) }
function date(value: unknown) {
  check(isBusinessDate(value))
}

/** Decimal spelling only: no floating-point account amounts or financial calculations. */
function decimalText(value: unknown, signed = false): string {
  check(typeof value === 'string' && value.length <= 256)
  const match = /^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(value)
  check(match && (match[2] || match[3]))
  const whole = match[2]!, fraction = match[3] ?? '', digits = whole + fraction
  if (!/[1-9]/.test(digits)) return '0'
  check(signed || match[1] !== '-')
  const exponent = Number(match[4] ?? '0') // A bounded exponent is metadata, never an account amount.
  check(Number.isSafeInteger(exponent) && Math.abs(exponent) <= 256)
  const place = whole.length + exponent
  const integer = (place <= 0 ? '0' : digits.slice(0, place).padEnd(place, '0')).replace(/^0+(?=\d)/, '')
  const tail = (place < 0 ? '0'.repeat(-place) + digits : digits.slice(place)).replace(/0+$/, '')
  return (match[1] === '-' ? '-' : '') + (tail ? `${integer}.${tail}` : integer)
}
function exact(value: unknown, unit: string, scale: number, signed = false) {
  const v = row(value); keys(v, ['value', 'unit', 'scale'])
  check(v.unit === unit && v.scale === scale && typeof v.value === 'string')
  const canonical = decimalText(v.value, signed)
  check(canonical === v.value)
  const [whole, fraction = ''] = canonical.replace(/^-/, '').split('.')
  check(fraction.length <= scale && whole!.length + scale <= 25)
  check(BigInt(whole! + fraction.padEnd(scale, '0')) <= 9223372036854775807n)
}
function intended(value: unknown) {
  if (value === null) return
  const v = row(value); keys(v, ['asset_class', 'equity_bucket'])
  check(['equity', 'bond', 'gold'].includes(String(v.asset_class)))
  check(v.asset_class === 'equity' ? buckets.includes(String(v.equity_bucket)) : v.equity_bucket === null)
}
function transit(value: unknown) {
  const v = row(value)
  if (v.kind === 'NONE') { keys(v, ['kind']); return }
  keys(v, ['kind', 'value', 'included_in_total_cost', 'included_in_cash', 'attribution'])
  check(['AMOUNT', 'UNITS'].includes(String(v.kind)))
  exact(v.value, v.kind === 'AMOUNT' ? 'CNY' : 'fund_units', v.kind === 'AMOUNT' ? 2 : 6)
  check([v.included_in_total_cost, v.included_in_cash].every(flag => ['YES', 'NO', 'UNKNOWN'].includes(String(flag))))
  check(['HOLDING', 'CASH', 'UNKNOWN', 'CONFLICT'].includes(String(v.attribution)))
}
function quantity(value: unknown) {
  const v = row(value)
  check(['DIRECT_FACE_AMOUNT', 'UNITS_CONVERSION'].includes(String(v.basis)))
  keys(v, v.basis === 'DIRECT_FACE_AMOUNT' ? ['basis', 'face_amount'] : ['basis', 'face_amount', 'original_units', 'face_value_per_unit', 'unit_source'])
  exact(v.face_amount, 'CNY', 2)
  if (v.basis === 'UNITS_CONVERSION') {
    exact(v.original_units, 'bond_units', 6); exact(v.face_value_per_unit, 'CNY', 2)
    const source = row(v.unit_source); keys(source, ['kind']); check(source.kind === 'USER_MANUAL')
  }
}
function purchaseLots(v: Row, asOf?: string) {
  if (!Object.hasOwn(v, 'purchase_lots') || v.purchase_lots === null) return
  check(Array.isArray(v.purchase_lots) && v.purchase_lots.length >= 1 && v.purchase_lots.length <= 128)
  let face = 0n, cost = 0n
  const minor = (value: unknown) => { const [whole, fraction = ''] = String(row(value).value).split('.'); return BigInt(whole! + fraction.padEnd(2, '0')) }
  for (const value of v.purchase_lots) {
    const lot = row(value); keys(lot, ['settlement_date', 'face_amount', 'total_cost'])
    if (lot.settlement_date !== null) { date(lot.settlement_date); check(!asOf || String(lot.settlement_date) <= asOf) }
    exact(lot.face_amount, 'CNY', 2); exact(lot.total_cost, 'CNY', 2)
    face += minor(lot.face_amount); cost += minor(lot.total_cost)
  }
  check(face === minor(row(v.quantity).face_amount) && cost === minor(v.total_cost))
}
function economic(v: Row, module: ManualModule) {
  if (module === 'cash') { exact(v.amount, 'CNY', 2); check(v.currency === 'CNY'); intended(v.intended_asset) }
  else { exact(v.total_cost, 'CNY', 2); if (module === 'bond') { quantity(v.quantity); purchaseLots(v) } else { exact(v.units, 'fund_units', 6); transit(v.in_transit) } }
}
function plan(v: Row) {
  exact(v.amount, 'CNY', 2); check(typeof v.active === 'boolean'); date(v.effective_date)
  const f = row(v.frequency); keys(f, ['schema_version', 'kind'])
  check(f.schema_version === 1 && ['DAILY', 'WORKDAY', 'WEEKLY', 'MONTHLY'].includes(String(f.kind)))
  if (Object.hasOwn(v, 'purchase_terms') && v.purchase_terms !== null) decodePurchaseTerms(v.purchase_terms)
}
function normalize(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(normalize)
  if (!value || typeof value !== 'object') return value
  const v = value as Row
  if (Object.hasOwn(v, 'value') && Object.hasOwn(v, 'unit') && Object.hasOwn(v, 'scale')) return Object.fromEntries(Object.keys(v).sort().map(key => [key, key === 'value' ? decimalText(v.value, true) : v[key]]))
  return Object.fromEntries(Object.keys(v).sort().map(key => [key, normalize(v[key])]))
}
function equal(a: unknown, b: unknown) { return JSON.stringify(normalize(a)) === JSON.stringify(normalize(b)) }
function candidate(value: ManualCandidate) {
  const v = row(value); keys(v, ['schema_version', 'module', 'period', 'as_of', 'changes', 'carry_forward', 'dca_changes',
    ...(value.fund_check_basis === undefined ? [] : ['fund_check_basis']),
    ...(value.funding_source === undefined ? [] : ['funding_source'])])
  if (value.funding_source) {
    const source = value.funding_source
    const field = source.kind === 'PENDING_INVESTMENT' ? 'simulation_id' : source.kind === 'DCA_RESERVE' ? 'deduction_id'
      : source.kind === 'HISTORICAL' && source.anchor_id ? 'anchor_id' : null
    check(value.module !== 'cash' && ['HISTORICAL', 'PENDING_INVESTMENT', 'DCA_RESERVE'].includes(source.kind))
    keys(row(source), field ? ['kind', field] : ['kind'])
    if (field) check(uuid.test(String(row(source)[field])))
  }
  if (value.fund_check_basis !== undefined) check(/^[0-9a-f]{64}$/.test(value.fund_check_basis) && value.period === value.as_of.slice(0, 7))
  check(v.schema_version === 1 && ['equity', 'gold', 'bond', 'cash'].includes(value.module)); date(v.as_of)
  check(isBusinessPeriod(value.period))
  check([value.changes, value.carry_forward, value.dca_changes].every(items => Array.isArray(items) && items.length <= 100))
  const idField = value.module === 'cash' ? 'position_id' : 'holding_id'
  for (const change of value.changes) {
    const c = row(change); check(typeof c[idField] === 'string' && uuid.test(c[idField] as string))
    check(['CREATE', 'REVISE', 'ARCHIVE'].includes(String(c.operation)))
    if (c.operation === 'ARCHIVE') { keys(c, ['operation', idField]); continue }
    const fields = value.module === 'cash' ? ['amount', 'currency', 'intended_asset'] : value.module === 'bond' ? ['quantity', 'total_cost'] : ['units', 'total_cost', 'in_transit']
    keys(c, ['operation', idField, ...fields, ...(c.operation === 'CREATE' ? value.module === 'cash' ? ['cash_kind'] : value.module === 'bond' ? ['bond_code'] : ['fund_code', 'bucket'] : []),
      ...(value.module === 'cash' && c.operation === 'REVISE' && Object.hasOwn(c, 'cash_kind') ? ['cash_kind'] : []),
      ...(value.module === 'cash' && Object.hasOwn(c, 'storage_label') ? ['storage_label'] : []),
      ...(value.module === 'cash' && Object.hasOwn(c, 'planned_use') ? ['planned_use'] : []),
      ...(value.module === 'bond' && Object.hasOwn(c, 'bank_code') ? ['bank_code'] : []),
      ...(value.module === 'bond' && Object.hasOwn(c, 'purchase_lots') ? ['purchase_lots'] : []),
      ...(['equity', 'gold'].includes(value.module) && Object.hasOwn(c, 'reported') ? ['reported'] : [])])
    economic(c, value.module)
    if (value.module === 'bond') {
      if (Object.hasOwn(c, 'bank_code')) check(isBondBankCode(c.bank_code))
      purchaseLots(c, value.as_of)
    }
    if (c.reported) {
      const report = row(c.reported); keys(report, ['market_value', 'unrealized_pl', 'nav_date'])
      exact(report.market_value, 'CNY', 2); exact(report.unrealized_pl, 'CNY', 2, true)
      if (report.nav_date !== null) date(report.nav_date)
    }
    if (value.module === 'cash') {
      if (Object.hasOwn(c, 'cash_kind')) check(['EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION', 'FIXED_EXPENSE'].includes(String(c.cash_kind)))
      if (Object.hasOwn(c, 'storage_label')) check(c.storage_label === null || typeof c.storage_label === 'string' && c.storage_label.length <= 160)
      if (Object.hasOwn(c, 'planned_use')) check(c.planned_use === null || typeof c.planned_use === 'string' && c.planned_use.length <= 160)
      if (c.cash_kind && c.cash_kind !== 'PENDING_ALLOCATION') check(c.intended_asset === null)
    }
    if (c.operation === 'CREATE') {
      if (value.module === 'cash') { check(['EMERGENCY', 'INVESTMENT', 'FIXED_EXPENSE'].includes(String(c.cash_kind))); check(c.intended_asset === null) }
      else {
        check(typeof c[value.module === 'bond' ? 'bond_code' : 'fund_code'] === 'string' && /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(String(c[value.module === 'bond' ? 'bond_code' : 'fund_code'])))
        if (value.module !== 'bond') check(value.module === 'equity' ? buckets.includes(String(c.bucket)) : c.bucket === null)
      }
    }
  }
  for (const item of value.carry_forward) {
    const c = row(item); keys(c, value.module === 'cash' ? ['position_id', 'confirmation_id'] : ['holding_id', 'confirmation_id', 'include_dca'])
    check(uuid.test(String(c[idField])) && uuid.test(String(c.confirmation_id)))
    if (value.module !== 'cash') check(typeof c.include_dca === 'boolean' && (value.module !== 'bond' || !c.include_dca))
  }
  check(['equity', 'gold'].includes(value.module) || !value.dca_changes.length)
  for (const item of value.dca_changes) {
    const c = row(item), independent = Object.hasOwn(c, 'plan_id')
    if (c.operation === 'REMOVE') { keys(c, ['operation', 'plan_id']); check(uuid.test(String(c.plan_id))); continue }
    keys(c, [...(independent ? c.operation === 'CREATE'
      ? ['operation', 'plan_id', 'fund_code', 'amount', 'frequency', 'active', 'effective_date']
      : ['operation', 'plan_id', 'amount', 'frequency', 'active', 'effective_date']
      : ['operation', 'holding_id', 'amount', 'frequency', 'active', 'effective_date']), ...(Object.hasOwn(c, 'purchase_terms') ? ['purchase_terms'] : [])])
    if (Object.hasOwn(c, 'purchase_terms')) check(c.purchase_terms !== null)
    check(['CREATE', 'REVISE'].includes(String(c.operation)) && uuid.test(String(independent ? c.plan_id : c.holding_id)))
    if (independent && c.operation === 'CREATE') check(typeof c.fund_code === 'string' && /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(c.fund_code))
    plan(c)
  }
}
function intent(value: ManualCandidate) {
  return { ...value, changes: [...value.changes].sort((a, b) => identity(a).localeCompare(identity(b))),
    carry_forward: [...value.carry_forward].sort((a, b) => identity(a).localeCompare(identity(b))),
    dca_changes: [...value.dca_changes].sort((a, b) => dcaIdentity(a).localeCompare(dcaIdentity(b))) }
}
function factFields(module: ManualModule, archive = false) {
  return module === 'cash' ? ['amount', 'currency', 'intended_asset', 'cash_kind', 'storage_label', 'planned_use', 'module', ...(archive ? ['archived'] : [])] : module === 'bond'
    ? ['quantity', 'total_cost', 'bond_code', 'bank_code', 'module', 'archived', 'purchase_lots'] : ['units', 'total_cost', 'in_transit', 'conflict_status', 'fund_code', 'bucket', 'module', 'archived']
}
function pick(v: Row, fields: string[]): Row { return Object.fromEntries(fields.filter(key => Object.hasOwn(v, key)).map(key => [key, v[key]])) }
function compareFacts(actual: Row, expected: Row, module: ManualModule) {
  if (module !== 'bond') return equal(actual, expected)
  return equal({ ...actual, bank_code: bondBankCode(actual.bank_code) },
    { ...expected, bank_code: bondBankCode(expected.bank_code) })
}
function completeFact(v: Row, module: ManualModule, archive = false) {
  keys(v, factFields(module, archive).filter(key => !['storage_label', 'planned_use', 'purchase_lots', 'bank_code'].includes(key) || Object.hasOwn(v, key))); economic(v, module); check(v.module === module)
  if (module === 'bond' && Object.hasOwn(v, 'bank_code')) check(isBondBankCode(v.bank_code))
  if (module === 'cash') {
    if (archive) check(typeof v.archived === 'boolean')
    check(['EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION', 'FIXED_EXPENSE'].includes(String(v.cash_kind)))
    if (Object.hasOwn(v, 'storage_label')) check(v.storage_label === null || typeof v.storage_label === 'string' && v.storage_label.length <= 160)
    if (Object.hasOwn(v, 'planned_use')) check(v.planned_use === null || typeof v.planned_use === 'string' && v.planned_use.length <= 160)
    check(v.cash_kind === 'PENDING_ALLOCATION' || v.intended_asset === null)
  } else {
    check(typeof v.archived === 'boolean' && /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(String(v[module === 'bond' ? 'bond_code' : 'fund_code'])))
    if (module !== 'bond') check(['CLEAR', 'CONFLICT'].includes(String(v.conflict_status)) && (module === 'equity' ? buckets.includes(String(v.bucket)) : v.bucket === null))
  }
}

export function admitContext(context: ManualContext): void {
  check(isBusinessPeriod(context.period))
  const module = context.module, idField = module === 'cash' ? 'position_id' : 'holding_id'
  const current = facts(context), ids = new Set<string>()
  for (const fact of [...current, ...context.previous_period_facts]) {
    check(uuid.test(String(fact[idField])) && uuid.test(fact.revision_id) && uuid.test(fact.confirmation_id)); date(fact.as_of_date)
    completeFact(pick(fact, factFields(module)), module)
    if (module === 'bond') purchaseLots(fact, fact.as_of_date)
  }
  for (const fact of current) { const id = String(fact[idField]); check(!ids.has(id)); ids.add(id) }
  const live = context.dca_plans ?? [], removed = context.removed_dca_plans ?? []
  check(live.every(item => !Object.hasOwn(item, 'removed')) && removed.every(item => item.removed === true && item.active === false))
  const plans = new Map([...live, ...removed].map(item => [item.holding_id ?? item.plan_id, item] as const))
  check(plans.size === live.length + removed.length)
  check(['equity', 'gold'].includes(module) || !plans.size)
  for (const [id, value] of plans) {
    check((value.holding_id && value.plan_id === undefined || uuid.test(value.plan_id)) && (value.holding_id ? ids.has(id) : uuid.test(id) && value.module === module && /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(value.fund_code)) &&
      uuid.test(String(value.revision_id))); plan(value)
  }
  const aliases = [...plans.values()].filter(item => !item.holding_id || (item.plan_id !== item.holding_id && Object.hasOwn(context.base_revisions, item.plan_id)))
  check(Object.keys(context.base_revisions).length === ids.size + aliases.length)
  for (const fact of current) {
    const id = String(fact[idField]), base = row(context.base_revisions[id])
    keys(base, module === 'cash' ? ['cash_revision'] : ['holding_revision', 'dca_revision'])
    check(base[module === 'cash' ? 'cash_revision' : 'holding_revision'] === fact.revision_id)
    if (module !== 'cash') check(base.dca_revision === (plans.get(id)?.revision_id ?? null))
  }
  for (const value of aliases) {
    const base = row(context.base_revisions[value.plan_id]); keys(base, ['holding_revision', 'dca_revision'])
    check(base.holding_revision === null && base.dca_revision === value.revision_id)
  }
  for (const carried of context.carry_forward_candidates) {
    check(carried.draft_only === true && ids.has(String(carried[idField])) && uuid.test(carried.confirmation_id))
    if (module !== 'cash') check(typeof carried.include_dca_available === 'boolean')
  }
  if (context.last_confirmation) {
    const last = context.last_confirmation
    check(uuid.test(last.id) && last.module === module && isBusinessPeriod(last.period)); date(last.as_of_date)
    check(isUtcText(last.confirmed_at) && uuid.test(last.preview_id) && /^[0-9a-f]{64}$/.test(last.content_hash))
    check(Number.isSafeInteger(last.published_generation) && last.published_generation >= 0 && last.published_generation <= context.data_generation)
  }
}

/** Admit the complete closed v1 summary for the selected intent and baseline. Server still validates every write. */
export function admitPreview(preview: ConfirmationPreview, request: ManualCandidate, context: ManualContext): void {
  const value = preview.candidate, module = value.module
  candidate(value); check(equal(intent(value), intent(request)))
  const summary = row(preview.change_summary), idField = module === 'cash' ? 'position_id' : 'holding_id'
  keys(summary, module === 'cash' ? ['cash_positions'] : ['holdings', 'dca_plans'])
  const current = new Map(facts(context).map(fact => [fact.holding_id ?? fact.position_id, fact]))
  const expected = new Map<string, { operation: string; next: Row; old: Row | null; carry: boolean }>()
  for (const c of value.changes) {
    const id = identity(c), previous = current.get(id), old = c.operation === 'CREATE' ? null : previous
    check(c.operation === 'CREATE' || old)
    const next = c.operation === 'ARCHIVE' ? { ...old, archived: true } : { ...previous, ...c, module,
      archived: false, conflict_status: previous?.conflict_status ?? 'CLEAR' }
    check(!expected.has(id)); expected.set(id, { operation: c.operation, next, old: old ? pick({ ...old, archived: old.archived ?? false }, factFields(module, c.operation === 'ARCHIVE')) : null, carry: false })
  }
  for (const carry of value.carry_forward) {
    const id = identity(carry), old = current.get(id)
    check(old && !expected.has(id) && old.confirmation_id === carry.confirmation_id)
    expected.set(id, { operation: 'REVISE', next: old, old: pick(old, factFields(module)), carry: true })
  }
  const entries = summary[module === 'cash' ? 'cash_positions' : 'holdings']; check(Array.isArray(entries) && entries.length === expected.size)
  const seen = new Set<string>()
  for (const item of entries) {
    const entry = row(item), id = String(entry[idField]), selected = expected.get(id)
    check(selected && !seen.has(id) && entry.operation === selected.operation && !!entry.carry_forward === selected.carry); seen.add(id)
    check(selected.old ? entry.old && compareFacts(row(entry.old), selected.old, module) : entry.old === null)
    const archive = selected.operation === 'ARCHIVE'
    if (entry.old) completeFact(row(entry.old), module, archive)
    const next = row(entry.new); completeFact(next, module, archive)
    if (module === 'bond') purchaseLots(next, value.as_of)
    if (module === 'cash' && Object.hasOwn(next, 'storage_label') && !Object.hasOwn(selected.next, 'storage_label'))
      selected.next.storage_label = null
    const comparison = pick(selected.next, factFields(module, archive))
    if (module === 'equity' || module === 'gold') comparison.conflict_status = next.conflict_status // Server owns conflict classification.
    check(compareFacts(next, comparison, module))
  }
  if (module !== 'cash') {
    const fields = ['amount', 'frequency', 'active', 'effective_date', 'purchase_terms']
    const plans = new Map(context.dca_plans?.map(item => [item.holding_id ?? item.plan_id, pick(item, fields)]))
    const required = new Map<string, { operation: string; old: Row | null; next: Row; carry: boolean; fundCode?: string }>()
    for (const p of value.dca_changes) {
      const id = dcaIdentity(p)
      if (p.operation === 'REMOVE') {
        const plan = context.dca_plans?.find(item => item.plan_id === id)
        check(plan && !required.has(id))
        const old = pick(plan, fields)
        required.set(id, { operation: 'REMOVE', old, next: { ...old, active: false, removed: true }, carry: false, fundCode: plan.fund_code })
        continue
      }
      const removed = context.removed_dca_plans?.find(item => (item.holding_id ?? item.plan_id) === id)
      const old = plans.get(id) ?? (removed ? pick(removed, [...fields, 'removed']) : null)
      check((p.operation === 'CREATE') === (!old || old.removed === true) && !required.has(id))
      required.set(id, { operation: p.operation, old,
        next: { ...pick(old && !old.removed ? old : {}, fields), ...pick(row(p), fields) },
        carry: false, fundCode: p.plan_id ? p.operation === 'CREATE' ? p.fund_code : context.dca_plans?.find(item => item.plan_id === id)?.fund_code : undefined }) }
    for (const c of value.carry_forward) if ('include_dca' in c && c.include_dca) { const old = plans.get(c.holding_id); check(old && !required.has(c.holding_id)); required.set(c.holding_id, { operation: 'REVISE', old, next: old, carry: true }) }
    for (const c of value.changes) if (c.operation === 'ARCHIVE' && 'holding_id' in c) { const old = plans.get(c.holding_id); if (old) required.set(c.holding_id, { operation: 'REVISE', old, next: { ...old, active: false }, carry: false }) }
    check(Array.isArray(summary.dca_plans) && summary.dca_plans.length === required.size)
    const checked = new Set<string>()
    for (const item of summary.dca_plans) {
      const entry = row(item), id = String(entry.holding_id ?? entry.plan_id), expected = required.get(id)
      check(expected && !checked.has(id) && entry.operation === expected.operation && !!entry.carry_forward === expected.carry); checked.add(id)
      if (entry.plan_id) check(entry.fund_code === expected.fundCode)
      for (const v of [entry.old, entry.new]) if (v !== null) { const item = row(v); keys(item, [...fields.filter(field => field !== 'purchase_terms' || Object.hasOwn(item, field)), ...(Object.hasOwn(item, 'removed') ? ['removed'] : [])]); plan(item) }
      check(equal(entry.old, expected.old) && equal(entry.new, expected.next))
    }
  }
  const reasons = new Map<string, Set<string>>()
  for (const impact of preview.high_impact) {
    const item = row(impact); keys(item, [idField, 'reason'])
    const id = String(item[idField]), selected = expected.get(id), reason = String(item.reason)
    check(selected && ['ARCHIVE', 'UNITS_ZERO', 'FACE_AMOUNT_ZERO', 'TOTAL_COST_CHANGE_REVIEW_REQUIRED', 'CASH_AMOUNT_CHANGE_REVIEW_REQUIRED'].includes(reason))
    // Mandatory archive / exact zero are closed v1 rules. Cost and amount
    // thresholds remain the server's calculation, bound to this selection.
    if (reason === 'ARCHIVE') check(selected.operation === 'ARCHIVE')
    if (reason === 'UNITS_ZERO') check(['equity', 'gold'].includes(module) && selected.operation !== 'ARCHIVE' && row(selected.next.units).value === '0')
    if (reason === 'FACE_AMOUNT_ZERO') check(module === 'bond' && selected.operation !== 'ARCHIVE' && row(row(selected.next.quantity).face_amount).value === '0')
    if (reason === 'TOTAL_COST_CHANGE_REVIEW_REQUIRED') check(module !== 'cash')
    if (reason === 'CASH_AMOUNT_CHANGE_REVIEW_REQUIRED') check(module === 'cash')
    const selectedReasons = reasons.get(id) ?? new Set<string>(); check(!selectedReasons.has(reason))
    selectedReasons.add(reason); reasons.set(id, selectedReasons)
  }
  for (const [id, selected] of expected) {
    const required = selected.operation === 'ARCHIVE' ? 'ARCHIVE' : ['equity', 'gold'].includes(module) && row(selected.next.units).value === '0'
      ? 'UNITS_ZERO' : module === 'bond' && row(row(selected.next.quantity).face_amount).value === '0' ? 'FACE_AMOUNT_ZERO' : null
    if (required) check(reasons.get(id)?.has(required))
  }
}
