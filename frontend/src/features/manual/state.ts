import { reactive } from 'vue'
import { ApiError, draftMemory } from '../../api/client'
import { admitContext, admitPreview } from './admission'
import { isBusinessDate, isBusinessPeriod, isExpirySeconds, isUtcText } from './protocol-time'
import { calculateEntry } from './entry'
import { cents, centsText, historicalLots, lotErrors, settlementError } from './bond-lots'
import { decodePurchaseTerms } from '../fund-fees/contracts'
import { quotePurchase } from './purchase'
import type { EntryInput } from './entry'
import { copy, dcaIdentity, facts, fundUnits, identity, money } from './types'
import type { BaseRevisions, CommitRequest, ConfirmationPreview, ConfirmationRecord, DcaChange,
  BondPurchaseLot, ManualAction, ManualCandidate, ManualChange, ManualContext, ManualModule, ManualTransport, PreviewRequest } from './types'

type Phase = 'editing' | 'preview' | 'high-impact' | 'saving' | 'conflict' | 'uncertain' | 'saved'
type Pending = { body: CommitRequest; key: string; preview: ConfirmationPreview }
type MemoryDraft = { draft: ManualCandidate; pending: Pending | null; context: ManualContext | null; userEdited?: boolean; entryInputs?: Record<string, EntryInput> }
type SessionOptions = { module: ManualModule; period: string; asOf: string; archiveHoldingId?: string; draftScope?: string }
export type PendingManualOperation = (ManualAction | { kind: 'archive'; holdingId: string } | { kind: 'confirmation' })
  & { period: string; asOf: string }
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new ApiError(0, 'INVALID_RESPONSE')
  return value as Record<string, unknown>
}
function sameJson(left: unknown, right: unknown): boolean {
  if (left === right) return true
  if (!left || !right || typeof left !== 'object' || typeof right !== 'object' || Array.isArray(left) !== Array.isArray(right)) return false
  const a = left as Record<string, unknown>, b = right as Record<string, unknown>
  const keys = Object.keys(a)
  return keys.length === Object.keys(b).length && keys.every(key => Object.hasOwn(b, key) && sameJson(a[key], b[key]))
}
function summaryShape(value: unknown): boolean {
  return Object.values(object(value)).every(entries => Array.isArray(entries) && entries.every(item => {
    const entry = object(item)
    return ['CREATE', 'REVISE', 'ARCHIVE', 'REMOVE'].includes(String(entry.operation)) &&
      [entry.old, entry.new].every(fact => fact === null || (!!fact && typeof fact === 'object' && !Array.isArray(fact)))
  }))
}
function readContext(value: unknown, module: ManualModule, period: string): ManualContext {
  const data = object(object(value).data)
  if (data.schema_version !== 1 || data.module !== module || data.period !== period || !isBusinessPeriod(data.period) ||
    !Number.isSafeInteger(data.data_generation) || (data.data_generation as number) < 0 ||
    !Array.isArray(data[module === 'cash' ? 'cash_positions' : 'holdings']) ||
    !Array.isArray(data.previous_period_facts) || !Array.isArray(data.carry_forward_candidates)) throw new ApiError(0, 'INVALID_RESPONSE')
  object(data.base_revisions)
  const context = copy(data as unknown as ManualContext)
  admitContext(context); return context
}
function currentChange(context: ManualContext, id: string): ManualChange {
  const fact = facts(context).find(row => (row.holding_id ?? row.position_id) === id)
  if (!fact || fact.archived) throw new Error('Current editable fact is unavailable')
  if (context.module === 'cash') return { operation: 'REVISE', position_id: id, amount: copy(fact.amount) as never,
    currency: 'CNY', cash_kind: fact.cash_kind as 'EMERGENCY' | 'INVESTMENT' | 'PENDING_ALLOCATION' | 'FIXED_EXPENSE',
    storage_label: fact.storage_label as string | null ?? null, planned_use: fact.planned_use as string | null ?? null,
    intended_asset: copy(fact.intended_asset) as never }
  if (context.module === 'bond') return { operation: 'REVISE', holding_id: id,
    quantity: copy(fact.quantity) as never, total_cost: copy(fact.total_cost) as never,
    purchase_lots: historicalLots(fact.purchase_lots as BondPurchaseLot[] | null | undefined,
      (fact.quantity as { face_amount: { value: string } }).face_amount.value, (fact.total_cost as { value: string }).value) }
  return { operation: 'REVISE', holding_id: id, units: copy(fact.units) as never,
    total_cost: copy(fact.total_cost) as never, in_transit: copy(fact.in_transit) as never }
}
export function basesForDraft(context: ManualContext, draft: ManualCandidate): BaseRevisions {
  const creates = new Set(draft.changes.filter(change => change.operation === 'CREATE').map(identity))
  const ids = new Set([...draft.changes.map(identity), ...draft.carry_forward.map(identity),
    ...draft.dca_changes.filter(item => item.operation !== 'CREATE' || !!item.holding_id || !!context.base_revisions[dcaIdentity(item)]).map(dcaIdentity)])
  const result: BaseRevisions = {}
  for (const id of ids) {
    if (creates.has(id)) continue
    if (!context.base_revisions[id]) throw new ApiError(0, 'INVALID_BASE_REVISIONS')
    result[id] = copy(context.base_revisions[id])
  }
  return result
}

/** One module/period/purpose per instance. Only explicit UI decisions create writes. */
export class ManualSession {
  readonly state: { context: ManualContext | null; latestContext: ManualContext | null; draft: ManualCandidate;
    preview: ConfirmationPreview | null; phase: Phase; busy: boolean; queryOnly: boolean; userEdited: boolean; message: string; saved: ConfirmationRecord | null;
    entryInputs: Record<string, EntryInput>; entryErrors: Record<string, Record<string, string>>; entryValidationAttempted: boolean }
  private pending: Pending | null = null
  private operationKey: string | null = null
  private editGeneration = 0
  readonly memoryKey: string
  get hasOtherPending(): boolean { return this.otherPendingOperation !== null }
  get otherPendingOperation(): PendingManualOperation | null {
    const prefix = `manual:${this.options.module}:`
    for (const [key, value] of draftMemory) {
      const pending = (value as MemoryDraft)?.pending
      if (key === this.memoryKey || !key.startsWith(prefix) || !pending) continue
      const period = key.slice(prefix.length, prefix.length + 7)
      const asOf = pending.body.candidate.as_of
      const scope = key.slice(prefix.length + period.length + 1)
      const timing = { period, asOf }
      if (scope === 'confirmation') return { kind: 'confirmation', ...timing }
      if (uuid.test(scope)) return { kind: 'archive', holdingId: scope, ...timing }
      if (scope === 'holding-add:new' || scope === 'dca-add:new') return { kind: scope.split(':')[0] as 'holding-add' | 'dca-add', ...timing }
      const match = /^(holding-edit|dca-edit|dca-remove):(.+)$/.exec(scope)
      if (match && uuid.test(match[2]!)) {
        if (match[1] === 'dca-remove') return { kind: 'dca-remove', planId: match[2]!, ...timing }
        return { kind: match[1] as 'holding-edit' | 'dca-edit', holdingId: match[2]!, ...timing }
      }
    }
    return null
  }
  constructor(private readonly transport: ManualTransport, readonly options: SessionOptions,
    private readonly dependencies: { now: () => number; key: () => string } = { now: () => Date.now(), key: () => crypto.randomUUID() }) {
    if (!['equity', 'gold', 'bond', 'cash'].includes(options.module) || !isBusinessPeriod(options.period) ||
      !isBusinessDate(options.asOf) || (options.archiveHoldingId &&
        !uuid.test(options.archiveHoldingId))) throw new TypeError('Invalid manual form scope')
    this.memoryKey = `manual:${options.module}:${options.period}:${options.archiveHoldingId ?? options.draftScope ?? 'confirmation'}`
    const saved = draftMemory.get(this.memoryKey) as MemoryDraft | undefined
    this.pending = saved?.pending ? copy(saved.pending) : null
    const usesActionDate = !!options.archiveHoldingId || options.draftScope?.startsWith('dca-remove:')
      || (options.module === 'cash' && options.draftScope === 'holding-add:new')
    const draft = saved ? copy(saved.draft) : null
    if (draft && usesActionDate && !this.pending) draft.as_of = options.asOf
    this.state = reactive({ context: saved?.context ? copy(saved.context) : null, latestContext: null, draft: draft ?? {
      schema_version: 1, module: options.module, period: options.period, as_of: options.asOf,
      changes: options.archiveHoldingId ? [options.module === 'cash' ? { operation: 'ARCHIVE', position_id: options.archiveHoldingId }
        : { operation: 'ARCHIVE', holding_id: options.archiveHoldingId }] : [],
      carry_forward: [], dca_changes: [],
    }, preview: this.pending ? copy(this.pending.preview) : null,
      phase: this.pending ? 'uncertain' : 'editing', busy: false,
      queryOnly: !!this.pending && (!isExpirySeconds(this.pending.preview.expires_at) || this.pending.preview.expires_at * 1000 <= this.dependencies.now()),
      userEdited: saved?.userEdited ?? false, message: '', saved: null, entryInputs: saved?.entryInputs ? copy(saved.entryInputs) : {}, entryErrors: {}, entryValidationAttempted: false })
  }
  private remember() { draftMemory.set(this.memoryKey, copy({ draft: this.state.draft, pending: this.pending, context: this.state.context, userEdited: this.state.userEdited, entryInputs: this.state.entryInputs })) }
  private recalculateEntries(): void {
    const errors: Record<string, Record<string, string>> = {}
    for (const change of this.state.draft.changes) {
      const id = identity(change)
      if ((this.options.module === 'equity' || this.options.module === 'gold') && 'units' in change &&
          !this.state.entryInputs[id]) {
        this.state.entryInputs[id] = { kind: 'FUND_REPORTED_VALUE', reportedValue: '', reportedProfit: '' }
      }
      const input = this.state.entryInputs[id]
      if (!input) {
        if ('quantity' in change) { const issues = lotErrors(change, this.state.draft.as_of); if (Object.keys(issues).length) errors[id] = issues }
        continue
      }
      const calculation = calculateEntry(change, input)
      if (input.kind === 'FUND_REPORTED_VALUE' && 'units' in change) {
        change.total_cost = money(calculation.totalCost ?? '')
        if (!Object.keys(calculation.errors).length) change.reported = { market_value: money(calculation.reportedValue!),
          unrealized_pl: money(calculation.reportedProfit!), nav_date: input.navDate || null }
        else delete change.reported
      }
      if (input.kind === 'BOND_TOPUP' && 'quantity' in change) {
        change.quantity = { basis: 'UNITS_CONVERSION', face_amount: money(calculation.faceAmount ?? ''),
          original_units: { value: calculation.totalUnits ?? '', unit: 'bond_units', scale: 6 },
          face_value_per_unit: money('100'), unit_source: { kind: 'USER_MANUAL' } }
        change.total_cost = money(calculation.totalCost ?? '')
      }
      if (change.operation === 'CREATE' && input.kind === 'BOND_TRADE' && 'quantity' in change) change.quantity.face_amount = money(calculation.faceAmount ?? '')
      if ('quantity' in change && (input.kind === 'BOND_TRADE' || input.kind === 'BOND_TOPUP')) {
        const dateError = settlementError(input.settlementDate, this.state.draft.as_of)
        if (dateError) calculation.errors.settlementDate = dateError
        if (input.kind === 'BOND_TOPUP') {
          const base = input.baseLots ?? historicalLots(null, input.baseFace, input.baseCost)
          const totalFace = calculation.faceAmount === null ? null : cents(calculation.faceAmount)
          const baseFace = cents(input.baseFace)
          change.purchase_lots = [...copy(base), { settlement_date: input.settlementDate || null,
            face_amount: money(totalFace !== null && baseFace !== null ? centsText(totalFace - baseFace) : ''),
            total_cost: money(input.tradeTotal) }]
        } else change.purchase_lots = [{ settlement_date: input.settlementDate || null,
          face_amount: copy(change.quantity.face_amount), total_cost: copy(change.total_cost) }]
        Object.assign(calculation.errors, lotErrors(change, this.state.draft.as_of))
      }
      if (Object.keys(calculation.errors).length) errors[id] = calculation.errors
    }
    this.state.entryErrors = errors
  }
  private async context(): Promise<ManualContext> {
    return readContext(await this.transport.request(`/api/v1/manual-confirmations/context/?module=${this.options.module}&period=${this.options.period}`),
      this.options.module, this.options.period)
  }
  async load(): Promise<void> {
    this.state.busy = true
    try {
      const latest = await this.context(), original = this.state.context
      const edited = this.state.draft.changes.length + this.state.draft.carry_forward.length + this.state.draft.dca_changes.length > 0
      if (original && edited && (this.state.phase === 'conflict' || original.data_generation !== latest.data_generation ||
        JSON.stringify(original.base_revisions) !== JSON.stringify(latest.base_revisions))) {
        if (!this.pending) {
          this.state.latestContext = latest; this.state.phase = 'conflict'
          this.state.message = '事实已变化。原草稿和基线保留，请比较最新资料后明确采用新基线。'
        }
      } else this.state.context = latest
      if (!this.pending) this.recalculateEntries()
      this.remember()
    }
    catch { this.state.message = '读取确认资料失败。草稿保留在本标签页内存，请稍后重试。' }
    finally { this.state.busy = false }
  }
  changed(userEdited = false): void {
    if (userEdited) this.state.userEdited = true
    this.editGeneration += 1; this.state.preview = null; this.operationKey = null
    this.state.saved = null; this.state.phase = this.pending ? 'uncertain' : this.state.latestContext ? 'conflict' : 'editing'; this.state.message = ''
    this.recalculateEntries(); this.remember()
  }
  edit(change: (draft: ManualCandidate) => void, userEdited = false): void {
    if (this.state.busy || this.pending || this.hasOtherPending) throw new Error('Resolve the current save before changing its draft')
    change(this.state.draft); this.changed(userEdited)
  }
  selectCurrent(id: string): void {
    if (!this.state.context || this.options.archiveHoldingId) throw new Error('Current context required')
    const change = currentChange(this.state.context, id)
    this.edit(draft => { delete this.state.entryInputs[id]; draft.changes = [...draft.changes.filter(item => identity(item) !== id), change]
      draft.carry_forward = draft.carry_forward.filter(item => identity(item) !== id) })
  }
  selectBondTopup(id: string): void {
    if (this.options.module !== 'bond' || !this.state.context) throw new Error('Current bond required')
    const fact = facts(this.state.context).find(row => row.holding_id === id && !row.archived)
    if (!fact || !fact.quantity || !fact.total_cost) throw new Error('Current bond fact unavailable')
    const quantity = fact.quantity as { basis: string; face_amount: { value: string };
      face_value_per_unit?: { value: string } }
    if (quantity.basis === 'UNITS_CONVERSION' && quantity.face_value_per_unit?.value !== '100')
      throw new Error('Bond denomination differs from the confirmed CNY100 per share')
    this.selectCurrent(id)
    this.state.entryInputs[id] = { kind: 'BOND_TOPUP', addedUnits: '', tradeTotal: '', unitPrice: '',
      baseFace: quantity.face_amount.value, baseCost: (fact.total_cost as { value: string }).value, settlementDate: '',
      baseLots: historicalLots(fact.purchase_lots as BondPurchaseLot[] | null | undefined, quantity.face_amount.value, (fact.total_cost as { value: string }).value) }
    this.changed()
  }
  carry(id: string, includeDca = false): void {
    const candidate = this.state.context?.carry_forward_candidates.find(item => (item.holding_id ?? item.position_id) === id)
    if (!candidate || this.options.archiveHoldingId || (includeDca && !candidate.include_dca_available)) throw new Error('Carry is unavailable')
    this.edit(draft => { draft.changes = draft.changes.filter(item => identity(item) !== id)
      draft.dca_changes = draft.dca_changes.filter(item => item.holding_id !== id)
      draft.carry_forward = [...draft.carry_forward.filter(item => identity(item) !== id), this.options.module === 'cash'
        ? { position_id: id, confirmation_id: candidate.confirmation_id }
        : { holding_id: id, confirmation_id: candidate.confirmation_id, include_dca: includeDca }] })
  }
  selectDca(id: string): void {
    if (!['equity', 'gold'].includes(this.options.module) || !this.state.context || this.options.archiveHoldingId) throw new Error('DCA is only a current fund plan')
    const independent = this.state.context.dca_plans?.find(item => item.plan_id === id && !item.holding_id)
    if (independent) {
      const change: DcaChange = { operation: 'REVISE', plan_id: id, amount: copy(independent.amount) as never,
        frequency: copy(independent.frequency) as never, active: independent.active as boolean,
        effective_date: independent.effective_date as string,
        ...(independent.purchase_terms ? { purchase_terms: decodePurchaseTerms(independent.purchase_terms) } : {}) }
      this.edit(draft => { draft.dca_changes = [...draft.dca_changes.filter(item => dcaIdentity(item) !== id), change] })
      return
    }
    const row = facts(this.state.context).find(item => item.holding_id === id)
    const created = this.state.draft.changes.some(item => identity(item) === id && item.operation === 'CREATE')
    if ((!row && !created) || row?.archived) throw new Error('Editable holding required')
    const independentForFund = this.state.context.dca_plans?.find(item => !item.holding_id && item.fund_code === row?.fund_code)
    if (independentForFund) { this.selectDca(independentForFund.plan_id); return }
    const plan = this.state.context.dca_plans?.find(item => item.holding_id === id)
    const change: DcaChange = plan ? { operation: 'REVISE', holding_id: id, amount: copy(plan.amount) as never,
      frequency: copy(plan.frequency) as never, active: plan.active as boolean, effective_date: plan.effective_date as string,
      ...(plan.purchase_terms ? { purchase_terms: decodePurchaseTerms(plan.purchase_terms) } : {}) }
      : { operation: 'CREATE', holding_id: id, amount: money(), frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: this.state.draft.as_of,
        purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0' } }
    this.edit(draft => { draft.dca_changes = [...draft.dca_changes.filter(item => dcaIdentity(item) !== id), change]
      const carry = draft.carry_forward.find(item => identity(item) === id)
      if (carry && 'include_dca' in carry) carry.include_dca = false })
  }
  addIndependentDca(id: string): void {
    if (!['equity', 'gold'].includes(this.options.module)) throw new Error('Fund module required')
    this.edit(draft => { draft.dca_changes.push({ operation: 'CREATE', plan_id: id, fund_code: '',
      amount: money(), frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true,
      effective_date: draft.as_of, purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0' } }) })
  }
  addFund(id: string): void {
    if (!['equity', 'gold'].includes(this.options.module)) throw new Error('Fund module required')
    this.edit(draft => draft.changes.push({ operation: 'CREATE', holding_id: id, fund_code: '', bucket: null,
      units: fundUnits(), total_cost: money(), in_transit: { kind: 'NONE' } }))
  }
  addBond(id: string): void {
    if (this.options.module !== 'bond') throw new Error('Bond module required')
    this.edit(draft => draft.changes.push({ operation: 'CREATE', holding_id: id, bond_code: '',
      quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money() }, total_cost: money() }))
  }
  addFundFromReportedValue(id: string): void {
    this.addFund(id)
    this.state.entryInputs[id] = { kind: 'FUND_REPORTED_VALUE', reportedValue: '', reportedProfit: '' }
    this.changed()
  }
  addBondFromTrade(id: string): void {
    this.addBond(id)
    const change = this.state.draft.changes.find(item => identity(item) === id)!
    if ('quantity' in change) change.quantity = { basis: 'UNITS_CONVERSION', face_amount: money(),
      original_units: { value: '', unit: 'bond_units', scale: 6 }, face_value_per_unit: money('100'), unit_source: { kind: 'USER_MANUAL' } }
    this.state.entryInputs[id] = { kind: 'BOND_TRADE', unitPrice: '', settlementDate: '' }
    this.changed()
  }
  addCash(id: string, kind: 'EMERGENCY' | 'INVESTMENT' | 'FIXED_EXPENSE'): void {
    if (this.options.module !== 'cash') throw new Error('Cash module required')
    this.edit(draft => draft.changes.push({ operation: 'CREATE', position_id: id, cash_kind: kind, storage_label: null,
      amount: money(), currency: 'CNY', intended_asset: null, planned_use: null }))
  }
  remove(id: string): void {
    this.edit(draft => { delete this.state.entryInputs[id]; draft.changes = draft.changes.filter(item => identity(item) !== id)
      draft.carry_forward = draft.carry_forward.filter(item => identity(item) !== id)
      draft.dca_changes = draft.dca_changes.filter(item => dcaIdentity(item) !== id) })
  }
  useLatestBaseline(): void {
    if (this.pending || this.state.busy || !this.state.latestContext || !this.state.context) return
    const oldContext = this.state.context
    const topupBases: Array<{ input: Extract<EntryInput, { kind: 'BOND_TOPUP' }>; face: string; cost: string; lots: BondPurchaseLot[] }> = []
    for (const [id, input] of Object.entries(this.state.entryInputs)) {
      if (input.kind !== 'BOND_TOPUP' || !this.state.draft.changes.some(change => identity(change) === id)) continue
      const latest = facts(this.state.latestContext).find(row => row.holding_id === id && !row.archived)
      const quantity = latest?.quantity as { basis: string; face_amount: { value: string };
        face_value_per_unit?: { value: string } } | undefined
      if (!quantity || !latest?.total_cost || (quantity.basis === 'UNITS_CONVERSION' && quantity.face_value_per_unit?.value !== '100')) {
        this.state.message = '最新持仓已删除或债券面值规则已变化，无法把本次加仓套用到新基线。'
        return
      }
      topupBases.push({ input, face: quantity.face_amount.value,
        cost: (latest.total_cost as { value: string }).value,
        lots: historicalLots(latest.purchase_lots as BondPurchaseLot[] | null | undefined, quantity.face_amount.value, (latest.total_cost as { value: string }).value) })
    }
    // A stale carry cannot silently acquire a new source confirmation. An
    // explicit rebase keeps its old values as an edited manual draft instead.
    for (const carry of this.state.draft.carry_forward) {
      this.state.draft.changes.push(currentChange(oldContext, identity(carry)))
      if ('include_dca' in carry && carry.include_dca) this.selectDca(identity(carry))
    }
    this.state.draft.carry_forward = []
    for (const { input, face, cost, lots } of topupBases) { input.baseFace = face; input.baseCost = cost; input.baseLots = lots }
    this.state.context = this.state.latestContext; this.state.latestContext = null; this.changed()
  }
  private endpoint(action: 'preview' | 'commit'): string {
    return this.options.archiveHoldingId ? `/api/v1/holdings/${this.options.archiveHoldingId}/archive/${action}/`
      : `/api/v1/manual-confirmations/${action}/`
  }
  private validPreview(): boolean {
    if (!this.state.preview || !isExpirySeconds(this.state.preview.expires_at) || this.state.preview.expires_at * 1000 <= this.dependencies.now()) {
      this.state.preview = null; this.operationKey = null; this.state.phase = 'editing'
      this.state.message = '预览已失效，请重新生成变更预览。'; return false
    }
    return true
  }
  async preparePreview(basis?: string): Promise<void> {
    if (this.state.busy || this.pending || this.hasOtherPending || !this.state.context || this.state.phase === 'conflict') return
    this.state.entryValidationAttempted = true; this.recalculateEntries()
    for (const plan of this.state.draft.dca_changes) if (plan.purchase_terms !== undefined) {
      const quote = quotePurchase(plan.amount.value, plan.purchase_terms)
      if ('error' in quote) {
        this.state.message = `${quote.error} 草稿已保留。`; this.state.preview = null; this.operationKey = null; this.remember(); return
      }
    }
    if (Object.keys(this.state.entryErrors).length) {
      this.state.preview = null; this.operationKey = null
      this.state.message = '请核对持仓份额、市值、盈亏或债券成交资料，具体原因已在输入区列出；草稿已保留。'
      this.remember(); return
    }
    const generation = this.editGeneration
    const expected = copy(this.state.draft)
    if (basis) { expected.fund_check_basis = basis; expected.period = expected.as_of.slice(0, 7) }
    for (const [index, plan] of expected.dca_changes.entries()) {
      if (plan.purchase_terms !== undefined) plan.purchase_terms = decodePurchaseTerms(plan.purchase_terms)
      if (plan.operation === 'CREATE' && plan.plan_id) {
        const removed = this.state.context.removed_dca_plans?.find(item => item.fund_code === plan.fund_code)
        if (!removed) continue
        if (!removed.holding_id) plan.plan_id = removed.plan_id
        else if (facts(this.state.context).some(row => row.holding_id === removed.holding_id && !row.archived)) {
          const { plan_id: _planId, fund_code: _fundCode, ...fields } = plan
          expected.dca_changes[index] = { ...fields, holding_id: removed.holding_id }
        } else {
          this.state.message = '此基金原定投绑定的持仓已归档，无法重建该计划。'
          return
        }
      }
    }
    const changes = expected.changes.map(change => {
      if (!('reported' in change) || !change.reported) return change
      const { total_cost: _localEstimate, reported, ...facts } = change
      return { ...facts, reported }
    })
    this.state.busy = true; this.state.preview = null; this.operationKey = null; this.state.saved = null
    try {
      const body: PreviewRequest = { candidate: { ...expected, changes }, base_revisions: basesForDraft(this.state.context, expected),
        base_generation: this.state.context.data_generation }
      const value = object(object(await this.transport.request(this.endpoint('preview'), { method: 'POST', body })).data)
      const candidate = object(value.candidate)
      if (generation !== this.editGeneration) return
      if (candidate.schema_version !== 1 || ![candidate.changes, candidate.carry_forward, candidate.dca_changes].every(Array.isArray) ||
        candidate.module !== body.candidate.module || candidate.period !== body.candidate.period || candidate.as_of !== body.candidate.as_of ||
        typeof value.preview_id !== 'string' || !uuid.test(value.preview_id) || typeof value.content_hash !== 'string' || !/^[0-9a-f]{64}$/.test(value.content_hash) ||
        typeof value.preview_binding !== 'string' || !value.preview_binding || value.base_generation !== body.base_generation ||
        !isExpirySeconds(value.expires_at) || value.expires_at * 1000 <= this.dependencies.now() ||
        !Array.isArray(value.high_impact) || (value.high_impact.length ? typeof value.challenge !== 'string' || !value.challenge : value.challenge !== null)) {
        throw new ApiError(0, 'INVALID_RESPONSE')
      }
      if (!sameJson(object(value.base_revisions), body.base_revisions) || !summaryShape(value.change_summary)) throw new ApiError(0, 'INVALID_RESPONSE')
      admitPreview(value as unknown as ConfirmationPreview, expected, this.state.context!)
      this.state.preview = copy(value as unknown as ConfirmationPreview); this.operationKey = this.dependencies.key()
      this.state.phase = 'preview'; this.state.message = '请核对完整原值、新值及日期，再明确确认保存。'
    } catch (error) { await this.rejected(error, false) }
    finally { this.state.busy = false; this.remember() }
  }
  async requestSave(): Promise<void> {
    if (this.state.busy || this.pending || this.hasOtherPending || !this.validPreview()) return
    if (this.state.preview!.high_impact.length) { this.state.phase = 'high-impact'; return }
    await this.performCommit(null)
  }
  async confirmHighImpact(): Promise<void> {
    if (this.state.busy || this.pending || this.hasOtherPending || this.state.phase !== 'high-impact' || !this.validPreview()) return
    await this.performCommit(this.state.preview!.challenge)
  }
  cancelHighImpact(): void { if (this.state.phase === 'high-impact') this.state.phase = 'preview' }
  private async performCommit(challenge: string | null): Promise<void> {
    const p = this.state.preview!
    if (!this.operationKey) throw new Error('Confirmed operation key required')
    this.pending = { body: copy({ candidate: p.candidate, base_revisions: p.base_revisions, base_generation: p.base_generation,
      preview_id: p.preview_id, content_hash: p.content_hash, preview_binding: p.preview_binding, challenge }),
      key: this.operationKey, preview: copy(p) }
    this.remember(); await this.sendPending()
  }
  private accepted(result: ConfirmationRecord): void {
    if (!this.pending || result.module !== this.options.module || result.preview_id !== this.pending.body.preview_id ||
      result.content_hash !== this.pending.body.content_hash || typeof result.id !== 'string' || !uuid.test(result.id) ||
      !isBusinessPeriod(result.period) || !isBusinessDate(result.as_of_date) ||
      result.period !== this.pending.body.candidate.period || result.as_of_date !== this.pending.body.candidate.as_of ||
      !isUtcText(result.confirmed_at) ||
      !Number.isSafeInteger(result.published_generation) || result.published_generation <= this.pending.body.base_generation) throw new ApiError(0, 'INVALID_RESPONSE')
    this.state.saved = copy(result); this.state.phase = 'saved'; this.state.message = result.historical_only ? '历史校对已保存。' : '人工确认已保存。'
    this.pending = null; this.state.preview = null; this.operationKey = null; draftMemory.delete(this.memoryKey)
  }
  private async sendPending(): Promise<void> {
    if (!this.pending) return
    this.state.busy = true; this.state.phase = 'saving'
    try { const value = object(await this.transport.request(this.endpoint('commit'), { method: 'POST',
      body: copy(this.pending.body), idempotencyKey: this.pending.key })); this.accepted(object(value.data) as unknown as ConfirmationRecord) }
    catch (error) { await this.rejected(error, true) }
    finally { this.state.busy = false; if (this.pending || !this.state.saved) this.remember() }
  }
  private async rejected(error: unknown, write: boolean): Promise<void> {
    this.state.saved = null
    const blockedRemoval: Record<string, string> = {
      CASH_ACCOUNT_NONZERO: '请先校对该账户余额。余额为零后可以删除。',
      CASH_ACCOUNT_BOUND_TO_DCA: '该现金账户仍绑定着生效中的定投计划，请先在「定投扣款管理」中更换或解绑扣款账户。',
      CASH_PENDING_RECONCILIATION_REQUIRED: '该现金账户仍有待处理的扣款，请先核对扣款流水。',
      CASH_ACCOUNT_ARCHIVED: '此账户已归档，请刷新账户列表。',
      HOLDING_NOT_CLEARED: '持仓仍有份额、成本或在途项目，请完成清仓和校对后再删除。',
      HOLDING_PENDING_SETTLEMENT: '此基金还有待核验的模拟扣款，请先处理。',
      HOLDING_ACTIVE_INDEPENDENT_PLAN: '此基金还有启用的定投计划，请先停用或删除计划。',
      DCA_PLAN_REMOVED: '此计划已删除，请刷新计划列表。',
      DCA_DATE_BEFORE_CURRENT: '最新计划的事实日期晚于本次操作日期，请核对计划日期。',
    }
    if (error instanceof ApiError && blockedRemoval[error.code]) {
      this.pending = null; this.state.preview = null; this.operationKey = null; this.state.phase = 'editing'
      this.state.message = blockedRemoval[error.code]!
    } else if (error instanceof ApiError && error.status === 409) {
      this.pending = null; this.state.preview = null; this.operationKey = null; this.state.phase = 'conflict'
      this.state.message = '事实或预览已变化。草稿保留，请比较最新资料后重新预览。'
      try { this.state.latestContext = await this.context() } catch { /* keep the original draft and baseline */ }
    } else if (write && !(error instanceof ApiError && error.status >= 400 && error.status < 500)) {
      this.state.phase = 'uncertain'; this.state.message = '保存结果尚未确认。先查询保存结果，再使用相同操作重试。'
    } else {
      this.pending = null; this.state.preview = null; this.operationKey = null; this.state.phase = 'editing'
      this.state.message = error instanceof ApiError && ['SESSION_EXPIRED', 'AUTH_REQUIRED', 'OWNER_REQUIRED'].includes(error.code)
        ? '请重新登录；未提交草稿仍保留在当前标签页内存。' : '请求未被接受。草稿保留，请核对输入后重新预览。'
    }
  }
  async retrySave(): Promise<void> {
    if (this.state.busy || this.state.phase !== 'uncertain' || !this.pending) return
    this.state.busy = true
    try {
      if (this.pending.body.candidate.fund_check_basis) {
        const target = identity(this.pending.body.candidate.changes[0]!)
        const response = object(object(await this.transport.request(`/api/v1/holdings/${target}/fund-check/?preview_id=${this.pending.body.preview_id}`)).data)
        if (response.receipt) { this.accepted(object(response.receipt) as unknown as ConfirmationRecord)
          return }
      }
      const latest = await this.context()
      if (latest.last_confirmation?.preview_id === this.pending.body.preview_id && latest.last_confirmation.content_hash === this.pending.body.content_hash) {
        this.accepted(latest.last_confirmation); return
      }
      if (!isExpirySeconds(this.pending.preview.expires_at) || this.pending.preview.expires_at * 1000 <= this.dependencies.now()) {
        // A latest receipt cannot prove an earlier unknown operation absent.
        // Expiry must never discard or rebind its original body/key.
        this.state.phase = 'uncertain'; this.state.queryOnly = true
        this.state.message = '保存结果仍未知，预览已过期。原操作保留，仅查询保存结果，不再发送过期操作。'; return
      }
      await this.sendPending()
    } catch { this.state.phase = 'uncertain'; this.state.message = '查询保存结果失败。原草稿与操作仍保留，请稍后重试。' }
    finally { this.state.busy = false }
  }
}
