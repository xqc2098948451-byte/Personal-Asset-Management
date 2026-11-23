import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, draftMemory } from '../../api/client'
import { ManualSession } from './state'
import { fixturePreview } from './manual-fixtures'
import { admitContext } from './admission'
import type { ManualCandidate, ManualContext, ManualModule, ManualTransport } from './types'

const holdingId = '11111111-1111-4111-8111-111111111111'
const revision = '22222222-2222-4222-8222-222222222222'
const confirmationId = '33333333-3333-4333-8333-333333333333'
const previewId = '44444444-4444-4444-8444-444444444444'
const money = (value: string) => ({ value, unit: 'CNY', scale: 2 })
const units = (value: string) => ({ value, unit: 'fund_units', scale: 6 })
const currentTime = Date.parse('2026-10-12T12:00:00Z')
function context(module: ManualModule = 'equity', generation = 4): ManualContext {
  const common = { schema_version: 1, module, period: '2026-10', previous_period: '2026-09', data_generation: generation,
    last_confirmation: { id: confirmationId, module, period: '2026-09', as_of_date: '2026-09-30',
      confirmed_at: '2026-10-01T08:00:00Z', preview_id: previewId, content_hash: 'b'.repeat(64), published_generation: 4 },
    previous_period_facts: [], carry_forward_candidates: [{ holding_id: holdingId, confirmation_id: confirmationId,
      include_dca_available: true, draft_only: true }], base_revisions: { [holdingId]: { holding_revision: revision, dca_revision: null } } }
  const fact = { holding_id: holdingId, revision_id: revision, confirmation_id: confirmationId, module,
    as_of_date: '2026-09-30', archived: false, fund_code: 'TEST030', bucket: module === 'equity' ? 'sp500' : null,
    units: units('12.5'), total_cost: money('1234.56'), in_transit: { kind: 'NONE' }, conflict_status: 'CLEAR' }
  if (module === 'cash') return { ...common, cash_positions: [{ position_id: holdingId, revision_id: revision,
    confirmation_id: confirmationId, as_of_date: '2026-09-30', module, cash_kind: 'PENDING_ALLOCATION', amount: money('75.01'),
    currency: 'CNY', intended_asset: { asset_class: 'equity', equity_bucket: 'sp500' } }],
    base_revisions: { [holdingId]: { cash_revision: revision } },
    carry_forward_candidates: [{ position_id: holdingId, confirmation_id: confirmationId, draft_only: true }] } as ManualContext
  if (module === 'bond') return { ...common, holdings: [{ ...fact, bond_code: 'BOND030',
    quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('1250') } }], dca_plans: [] } as ManualContext
  return { ...common, holdings: [fact], dca_plans: [] } as ManualContext
}
function fixture(module: ManualModule = 'equity', high = false) {
  let latest = context(module)
  const calls: Array<{ path: string; options: Record<string, unknown> }> = []
  const request = vi.fn(async (path: string, options: Record<string, unknown> = {}): Promise<unknown> => {
    calls.push({ path, options })
    if (path.includes('/context/')) return { data: structuredClone(latest) }
    if (path.endsWith('/preview/')) return { data: { ...(options.body as object), ...fixturePreview((options.body as { candidate: ManualCandidate }).candidate, latest), preview_id: previewId,
      content_hash: 'a'.repeat(64), preview_binding: 'fixture.preview.binding', challenge: high ? 'fixture.challenge.binding' : null,
      high_impact: high ? [{ [module === 'cash' ? 'position_id' : 'holding_id']: holdingId, reason: (options.body as { candidate: ManualCandidate }).candidate.changes[0]?.operation === 'ARCHIVE' ? 'ARCHIVE' : module === 'cash' ? 'CASH_AMOUNT_CHANGE_REVIEW_REQUIRED' : 'TOTAL_COST_CHANGE_REVIEW_REQUIRED' }] : [],
      expires_at: currentTime / 1000 + 600 } }
    return { data: { id: confirmationId, module, period: '2026-10', as_of_date: '2026-10-12',
      preview_id: previewId, content_hash: 'a'.repeat(64), confirmed_at: '2026-10-12T12:00:00Z', published_generation: latest.data_generation + 1 } }
  })
  const session = new ManualSession({ request } as ManualTransport,
    { module, period: '2026-10', asOf: '2026-10-12' }, { now: () => currentTime, key: () => 'confirmed-operation-030' })
  return { session, request, calls, latest: (value: ManualContext) => { latest = value } }
}
function selectCurrentWithReported(session: ManualSession, id: string, reportedValue = '1234.56', reportedProfit = '0') {
  session.selectCurrent(id)
  setFundReported(session, id, reportedValue, reportedProfit)
}
function setFundReported(session: ManualSession, id: string, reportedValue: string, reportedProfit = '0') {
  if (session.options.module === 'equity' || session.options.module === 'gold') {
    session.state.entryInputs[id] = { kind: 'FUND_REPORTED_VALUE', reportedValue, reportedProfit }
    session.changed()
  }
}
beforeEach(() => draftMemory.clear())
describe('shared manual confirmation protocol', () => {
  it('binds zero-balance cash archive to its position ID and requires a separate confirmation', async () => {
    const f = fixture('cash', true), latest = context('cash')
    latest.cash_positions![0]!.amount = money('0')
    f.latest(latest)
    const session = new ManualSession({ request: f.request } as ManualTransport,
      { module: 'cash', period: '2026-10', asOf: '2026-10-12', archiveHoldingId: holdingId },
      { now: () => currentTime, key: () => 'cash-archive-operation' })
    await session.load()
    await session.preparePreview()
    expect(session.state.preview?.candidate.changes).toEqual([{ operation: 'ARCHIVE', position_id: holdingId }])
    await session.requestSave()
    expect(session.state.phase).toBe('high-impact')
    await session.confirmHighImpact()
    expect(session.state.phase).toBe('saved')
  })

  it.each(['linked', 'independent'])('removes a %s paused plan using its plan ID', async kind => {
    const f = fixture('gold'), latest = context('gold')
    const planId = confirmationId
    latest.dca_plans = [{ plan_id: planId, holding_id: kind === 'linked' ? holdingId : null, fund_code: 'TEST030',
      module: 'gold', revision_id: revision, amount: money('100'),
      frequency: { schema_version: 1, kind: 'MONTHLY' }, active: false, effective_date: '2026-09-01' }]
    if (kind === 'linked') latest.base_revisions[holdingId] = { holding_revision: revision, dca_revision: revision }
    latest.base_revisions[planId] = { holding_revision: null, dca_revision: revision }
    f.latest(latest)
    await f.session.load()
    f.session.edit(draft => { draft.dca_changes = [{ operation: 'REMOVE', plan_id: planId }] })
    await f.session.preparePreview()
    expect(f.session.state.preview?.base_revisions).toEqual({ [planId]: { holding_revision: null, dca_revision: revision } })
    expect(f.session.state.preview?.change_summary.dca_plans?.[0]?.new).toMatchObject({ removed: true, active: false })
    await f.session.requestSave()
    expect(f.session.state.phase).toBe('saved')
  })

  it('preserves known fees when a revision omits purchase_terms and admits the inherited signed summary', async () => {
    const f = fixture('gold'), latest = context('gold')
    latest.dca_plans = [{ plan_id: holdingId, holding_id: holdingId, fund_code: 'TEST030', module: 'gold', revision_id: revision,
      amount: money('100'), frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-09-01',
      purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '1.25' } }]
    latest.base_revisions[holdingId] = { holding_revision: revision, dca_revision: revision }
    f.latest(latest); await f.session.load(); f.session.selectDca(holdingId)
    expect(f.session.state.draft.dca_changes[0]!.purchase_terms).toMatchObject({ fee_amount: '1.25' })
    f.session.edit(draft => { delete draft.dca_changes[0]!.purchase_terms; draft.dca_changes[0]!.amount!.value = '200' })
    await f.session.preparePreview()
    expect(f.session.state.phase).toBe('preview')
    expect(f.session.state.preview!.change_summary.dca_plans![0]!.new!.purchase_terms).toMatchObject({ fee_amount: '1.25' })
  })
  it('keeps incomplete channel inputs in memory and does not submit unknown fees as zero', async () => {
    const f = fixture('gold')
    await f.session.load(); f.session.selectDca(holdingId)
    f.session.edit(draft => { draft.dca_changes[0]!.amount!.value = '100'; draft.dca_changes[0]!.purchase_terms = {
      schema_version: 1, channel: 'OTHER', channel_name: '支付宝', discount: '1' } })
    await f.session.preparePreview()
    expect(f.calls.some(call => call.path.endsWith('/preview/'))).toBe(false)
    expect(f.session.state.message).toContain('草稿已保留')
    const reloaded = new ManualSession({ request: f.request } as ManualTransport, { module: 'gold', period: '2026-10', asOf: '2026-10-12' })
    expect(reloaded.state.draft.dca_changes[0]!.purchase_terms).toMatchObject({ channel_name: '支付宝', discount: '1' })
  })
  it.each(['equity', 'gold'] as const)('accepts %s workday DCA through preview admission', async module => {
    const f = fixture(module)
    await f.session.load()
    f.session.selectDca(holdingId)
    f.session.edit(draft => {
      draft.dca_changes[0]!.amount!.value = '100'
      draft.dca_changes[0]!.frequency!.kind = 'WORKDAY'
    })
    await f.session.preparePreview()
    expect(f.session.state.phase).toBe('preview')
    expect(f.session.state.preview?.candidate.dca_changes[0]?.frequency?.kind).toBe('WORKDAY')
  })
  it('rebases a bond top-up against the latest confirmed face and cost without resending the old totals', async () => {
    const f = fixture('bond')
    await f.session.load(); f.session.selectBondTopup(holdingId)
    const input = f.session.state.entryInputs[holdingId]
    if (!input || input.kind !== 'BOND_TOPUP') throw new Error('top-up entry required')
    input.settlementDate = '2026-10-10'; input.addedUnits = '0.5'; input.tradeTotal = '50.01'; input.unitPrice = '100'
    f.session.changed()
    expect(f.session.state.draft.changes[0]).toMatchObject({
      quantity: { face_amount: { value: '1300' } }, total_cost: { value: '1284.57' } })
    const fresh = context('bond', 6)
    fresh.base_revisions[holdingId] = { holding_revision: previewId, dca_revision: null }
    fresh.holdings![0]!.revision_id = previewId
    ;(fresh.holdings![0]!.quantity as { face_amount: { value: string } }).face_amount.value = '1500'
    ;(fresh.holdings![0]!.total_cost as { value: string }).value = '1400'
    f.latest(fresh); await f.session.load()
    expect(f.session.state.phase).toBe('conflict')
    expect(f.session.state.draft.changes[0]).toMatchObject({ total_cost: { value: '1284.57' } })
    f.session.useLatestBaseline()
    expect(f.session.state.draft.changes[0]).toMatchObject({
      quantity: { face_amount: { value: '1550' }, original_units: { value: '15.5' } },
      total_cost: { value: '1450.01' } })
    expect(f.session.state.entryInputs[holdingId]).toMatchObject({ addedUnits: '0.5', tradeTotal: '50.01', baseFace: '1500', baseCost: '1400' })
    await f.session.preparePreview()
    const body = f.calls.filter(call => call.path.endsWith('/preview/')).at(-1)!.options.body as { candidate: ManualCandidate; base_generation: number }
    expect(body.base_generation).toBe(6)
    expect(JSON.stringify(body.candidate)).not.toContain('BOND_TOPUP')
  })
  it.each(['equity', 'gold', 'bond', 'cash'] as const)('loads %s dates and carry into a draft without creating confirmation', async module => {
    const f = fixture(module)
    await f.session.load()
    f.session.carry(holdingId)
    expect(f.session.state.context?.last_confirmation?.as_of_date).toBe('2026-09-30')
    expect(f.session.state.draft.as_of).toBe('2026-10-12')
    expect(f.session.state.draft.carry_forward).toHaveLength(1)
    expect(f.session.state.draft.changes).toEqual([])
    expect(f.calls.every(call => !call.path.endsWith('/commit/'))).toBe(true)
    expect(f.session.state.saved).toBeNull()
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })
  it('requires preview then a separate high-impact action and sends opaque challenge, not a boolean', async () => {
    const f = fixture('equity', true)
    await f.session.load(); selectCurrentWithReported(f.session, holdingId)
    await f.session.requestSave()
    expect(f.calls.filter(call => call.path.endsWith('/commit/'))).toHaveLength(0)
    await f.session.preparePreview()
    await f.session.requestSave(); await f.session.requestSave()
    expect(f.session.state.phase).toBe('high-impact')
    expect(f.calls.filter(call => call.path.endsWith('/commit/'))).toHaveLength(0)
    await f.session.confirmHighImpact()
    const commit = f.calls.find(call => call.path.endsWith('/commit/'))!
    expect(commit.options.idempotencyKey).toBe('confirmed-operation-030')
    expect(commit.options.body).toMatchObject({ preview_id: previewId, content_hash: 'a'.repeat(64),
      preview_binding: 'fixture.preview.binding', challenge: 'fixture.challenge.binding', base_generation: 4 })
    expect(commit.options.body).not.toHaveProperty('confirmed')
    expect(f.session.state.phase).toBe('saved')
  })
  it('invalidates a preview when facts change and refuses expired second confirmation', async () => {
    const f = fixture('gold', true)
    await f.session.load(); selectCurrentWithReported(f.session, holdingId); await f.session.preparePreview()
    f.session.edit(draft => { draft.as_of = '2026-10-11' })
    expect(f.session.state.preview).toBeNull()
    await f.session.confirmHighImpact()
    expect(f.calls.filter(call => call.path.endsWith('/commit/'))).toHaveLength(0)
    await f.session.preparePreview()
    f.session.state.preview!.expires_at = currentTime / 1000 - 1
    await f.session.requestSave(); await f.session.confirmHighImpact()
    expect(f.session.state.preview).toBeNull()
    expect(f.session.state.phase).not.toBe('saved')
    expect(f.calls.filter(call => call.path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('preserves the exact memory draft on 409 and only rebases after an explicit decision', async () => {
    const f = fixture()
    await f.session.load(); selectCurrentWithReported(f.session, holdingId)
    setFundReported(f.session, holdingId, '1299.99')
    await f.session.preparePreview()
    const original = structuredClone(JSON.parse(JSON.stringify(f.session.state.draft)))
    const fresh = context('equity', 6)
    fresh.base_revisions[holdingId] = { holding_revision: '55555555-5555-4555-8555-555555555555', dca_revision: null }
    fresh.holdings![0]!.revision_id = '55555555-5555-4555-8555-555555555555'
    f.latest(fresh)
    f.request.mockImplementationOnce(async () => { throw new ApiError(409, 'STALE_REVISION') })
    await f.session.requestSave()
    expect(f.session.state.phase).toBe('conflict')
    expect(f.session.state.draft).toEqual(original)
    expect(f.session.state.latestContext?.data_generation).toBe(6)
    expect(f.session.state.context?.data_generation).toBe(4)
    expect(f.session.state.saved).toBeNull()
    f.session.useLatestBaseline()
    await f.session.preparePreview()
    const newest = f.calls.filter(call => call.path.endsWith('/preview/')).at(-1)!
    expect(newest.options.body).toMatchObject({ base_generation: 6, base_revisions: fresh.base_revisions })
    expect(f.session.state.draft).toEqual(original)
  })
  it('keeps the original conflict baseline across drawer close/reopen until explicit rebase', async () => {
    const f = fixture()
    await f.session.load(); selectCurrentWithReported(f.session, holdingId); await f.session.preparePreview()
    const fresh = context('equity', 6)
    fresh.base_revisions[holdingId] = { holding_revision: confirmationId, dca_revision: null }
    fresh.holdings![0]!.revision_id = confirmationId
    f.latest(fresh)
    f.request.mockImplementationOnce(async () => { throw new ApiError(409, 'STALE_REVISION') })
    await f.session.requestSave()
    const reopened = new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period: '2026-10', asOf: '2026-10-12' },
      { now: () => currentTime, key: () => 'reopened-confirmed-operation-030' })
    await reopened.load()
    expect(reopened.state.context?.data_generation).toBe(4)
    expect(reopened.state.latestContext?.data_generation).toBe(6)
    expect(reopened.state.phase).toBe('conflict')
    expect(reopened.state.draft).toEqual(f.session.state.draft)
    await reopened.preparePreview()
    expect(reopened.state.preview).toBeNull()
    reopened.useLatestBaseline(); await reopened.preparePreview()
    expect(reopened.state.preview?.base_generation).toBe(6)
  })
  it('queries an uncertain offline save before retrying the exact body with the same key', async () => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId); await f.session.preparePreview()
    f.request.mockImplementationOnce(async () => { throw new TypeError('Network offline; do not disclose details') })
    await f.session.requestSave()
    expect(f.session.state.phase).toBe('uncertain')
    expect(f.session.state.saved).toBeNull()
    await f.session.retrySave()
    const writes = f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))
    expect(writes).toHaveLength(2)
    expect(writes[0]![1]).toEqual(writes[1]![1])
    expect(f.request.mock.calls.at(-2)![0]).toContain('/context/')
    expect(f.session.state.phase).toBe('saved')
    expect(f.session.state.message).not.toContain('Network offline')
  })
  it('resolves an accepted save with a lost response by a read and does not write it again', async () => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId); await f.session.preparePreview()
    f.request.mockImplementationOnce(async () => { throw new TypeError('lost response') })
    await f.session.requestSave()
    const latest = context('equity', 5)
    latest.last_confirmation = { ...latest.last_confirmation!, preview_id: previewId, content_hash: 'a'.repeat(64), period: '2026-10', as_of_date: '2026-10-12', published_generation: 5 }
    f.latest(latest)
    await f.session.retrySave()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
    expect(f.session.state.phase).toBe('saved')
  })
  it('keeps exact bond units and Pending purpose separate, and only funds accept DCA', async () => {
    const bond = fixture('bond'); await bond.session.load(); selectCurrentWithReported(bond.session, holdingId)
    expect(bond.session.state.draft.changes[0]).toMatchObject({ quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('1250') } })
    expect(() => bond.session.selectDca(holdingId)).toThrow()
    const cash = fixture('cash'); await cash.session.load(); selectCurrentWithReported(cash.session, holdingId)
    expect(cash.session.state.draft.changes[0]).toMatchObject({ amount: money('75.01'),
      intended_asset: { asset_class: 'equity', equity_bucket: 'sp500' } })
    expect(cash.session.state.draft.dca_changes).toEqual([])
    expect(() => cash.session.selectDca(holdingId)).toThrow()
  })
  it('binds archive endpoints and still requires a separate challenge, without deleting history', async () => {
    const f = fixture('gold', true)
    const session = new ManualSession({ request: f.request } as ManualTransport,
      { module: 'gold', period: '2026-10', asOf: '2026-10-12', archiveHoldingId: holdingId },
      { now: () => currentTime, key: () => 'archive-operation-030' })
    await session.load(); await session.preparePreview(); await session.requestSave()
    expect(session.state.draft.changes).toEqual([{ operation: 'ARCHIVE', holding_id: holdingId }])
    expect(f.calls.filter(call => call.path.endsWith('/commit/'))).toHaveLength(0)
    await session.confirmHighImpact()
    expect(f.calls.at(-1)!.path).toBe(`/api/v1/holdings/${holdingId}/archive/commit/`)
    expect(f.calls.every(call => call.options.method !== 'DELETE')).toBe(true)
  })
  it('rejects cross-module preview responses and never reports failed saves as success', async () => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId)
    f.request.mockImplementationOnce(async () => ({ data: { candidate: { module: 'cash' } } }))
    await f.session.preparePreview(); await f.session.requestSave()
    expect(f.session.state.preview).toBeNull()
    expect(f.session.state.saved).toBeNull()
    expect(f.calls.filter(call => call.path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('does not report a matching preview hash as accepted without complete confirmation metadata', async () => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId); await f.session.preparePreview()
    f.request.mockImplementationOnce(async () => ({ data: { module: 'equity', preview_id: previewId, content_hash: 'a'.repeat(64) } }))
    await f.session.requestSave()
    expect(f.session.state.saved).toBeNull()
    expect(f.session.state.phase).toBe('uncertain')
  })
  it.each(['schema', 'bases', 'summary'] as const)('rejects an unsupported or mismatched preview %s before any write', async bad => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId)
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const result = await originalRequest(path, options) as { data: Record<string, unknown> }
      if (bad === 'schema') (result.data.candidate as { schema_version: number }).schema_version = 2
      if (bad === 'bases') result.data.base_revisions = {}
      if (bad === 'summary') result.data.change_summary = { holdings: 'invalid-summary' }
      return result
    })
    await f.session.preparePreview(); await f.session.requestSave()
    expect(f.session.state.preview).toBeNull()
    expect(f.session.state.saved).toBeNull()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })
  it.each(['missing-fields', 'missing-entry', 'changed-intent', 'unknown-intent'] as const)('admits only the complete typed summary of this draft: %s', async bad => {
    const f = fixture(bad === 'unknown-intent' ? 'cash' : 'equity')
    await f.session.load(); selectCurrentWithReported(f.session, holdingId)
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const result = await originalRequest(path, options) as { data: Record<string, unknown> }
      if (bad === 'missing-fields') result.data.change_summary = { holdings: [{ holding_id: holdingId, operation: 'REVISE',
        old: { units: units('12.5') }, new: { units: units('12.5') } }], dca_plans: [] }
      if (bad === 'missing-entry') result.data.change_summary = { holdings: [], dca_plans: [] }
      if (bad === 'changed-intent') ((result.data.candidate as ManualCandidate).changes[0] as { units: { value: string } }).units.value = '999'
      if (bad === 'unknown-intent') ((result.data.candidate as ManualCandidate).changes[0] as unknown as { intended_asset: { asset_class: string } }).intended_asset.asset_class = 'crypto'
      return result
    })
    await f.session.preparePreview(); await f.session.requestSave()
    expect(f.session.state.preview).toBeNull()
    expect(f.session.state.saved).toBeNull()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('preserves int64-bound exact text above JavaScript safe integer precision', async () => {
    const f = fixture()
    await f.session.load(); selectCurrentWithReported(f.session, holdingId)
    setFundReported(f.session, holdingId, '92233720368547758.07')
    f.session.edit(draft => { (draft.changes[0] as { units: { value: string } }).units.value = '9223372036854.775807' })
    await f.session.preparePreview(); await f.session.requestSave()
    const body = f.calls.find(call => call.path.endsWith('/commit/'))!.options.body as { candidate: ManualCandidate }
    expect(body.candidate.changes[0]).toMatchObject({ units: units('9223372036854.775807'), total_cost: money('92233720368547758.07') })
    expect(f.session.state.phase).toBe('saved')
  })
  it('accepts server decimal spelling normalization while preserving the selected economic intent', async () => {
    const f = fixture()
    await f.session.load(); selectCurrentWithReported(f.session, holdingId)
    f.session.edit(draft => { (draft.changes[0] as { units: { value: string } }).units.value = '+0012.5000' })
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const response = await originalRequest(path, options) as { data: { candidate: ManualCandidate; change_summary: { holdings: Array<{ new: { units: { value: string } } }> } } }
      ;(response.data.candidate.changes[0] as { units: { value: string } }).units.value = '12.5'
      response.data.change_summary.holdings[0]!.new.units.value = '12.5'
      return response
    })
    await f.session.preparePreview()
    expect(f.session.state.preview?.candidate.changes[0]).toMatchObject({ units: units('12.5') })
  })
  it('admits legitimate JSON property order changes without changing the confirmed intent', async () => {
    const f = fixture()
    await f.session.load(); selectCurrentWithReported(f.session, holdingId)
    const originalRequest = f.request.getMockImplementation()!
    function reorder(value: unknown): unknown {
      if (Array.isArray(value)) return value.map(reorder)
      if (!value || typeof value !== 'object') return value
      return Object.fromEntries(Object.entries(value).reverse().map(([key, item]) => [key, reorder(item)]))
    }
    f.request.mockImplementationOnce(async (path, options) => reorder(await originalRequest(path, options)))
    await f.session.preparePreview()
    expect(f.session.state.preview).not.toBeNull()
    await f.session.requestSave()
    expect(f.session.state.phase).toBe('saved')
  })
  it('restores an uncertain operation in memory and queries its original key/hash before any further write', async () => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId); await f.session.preparePreview()
    f.request.mockImplementationOnce(async () => { throw new TypeError('lost response') })
    await f.session.requestSave()
    const reopened = new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period: '2026-10', asOf: '2026-10-12' }, { now: () => currentTime, key: () => 'must-not-use-a-new-key' })
    const latest = context('equity', 5)
    latest.last_confirmation = { ...latest.last_confirmation!, preview_id: previewId, content_hash: 'a'.repeat(64),
      period: '2026-10', as_of_date: '2026-10-12', published_generation: 5 }
    f.latest(latest)
    await reopened.load(); await reopened.retrySave()
    expect(reopened.state.phase).toBe('saved')
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
  })
  it.each(['unit', 'intent'] as const)('does not present unsupported context %s as editable known facts', async bad => {
    const f = fixture(bad === 'intent' ? 'cash' : 'equity'), malformed = context(bad === 'intent' ? 'cash' : 'equity')
    if (bad === 'unit') (malformed.holdings![0]!.units as { unit: string }).unit = 'shares'
    else (malformed.cash_positions![0]!.intended_asset as { asset_class: string }).asset_class = 'crypto'
    f.latest(malformed)
    await f.session.load(); await f.session.preparePreview()
    expect(f.session.state.context).toBeNull()
    expect(f.session.state.saved).toBeNull()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/preview/'))).toHaveLength(0)
  })
  it('retries a failed 409 comparison read without silently rebasing even when only the preview expired', async () => {
    const f = fixture()
    await f.session.load(); f.session.carry(holdingId); await f.session.preparePreview()
    f.request.mockImplementationOnce(async () => { throw new ApiError(409, 'PREVIEW_EXPIRED') })
    f.request.mockImplementationOnce(async () => { throw new TypeError('offline comparison') })
    await f.session.requestSave()
    expect(f.session.state.phase).toBe('conflict'); expect(f.session.state.latestContext).toBeNull()
    const draft = JSON.parse(JSON.stringify(f.session.state.draft))
    await f.session.load()
    expect(f.session.state.latestContext?.data_generation).toBe(4)
    expect(f.session.state.draft).toEqual(draft)
    await f.session.preparePreview(); expect(f.session.state.preview).toBeNull()
    f.session.useLatestBaseline()
    setFundReported(f.session, holdingId, '1234.56')
    await f.session.preparePreview()
    expect(f.session.state.preview).not.toBeNull()
  })
  it.each(['2026-02-30T12:00:00Z', '2026-10-12T12:00:00+08:00', '2026-10-12T24:00:00Z', '0000-01-01T12:00:00Z'])('rejects an impossible or non-UTC last confirmation time: %s', async confirmedAt => {
    const f = fixture(), malformed = context()
    malformed.last_confirmation!.confirmed_at = confirmedAt
    f.latest(malformed); await f.session.load()
    expect(f.session.state.context).toBeNull()
    expect(f.session.state.saved).toBeNull()
  })
  it.each(['2026-02-30T12:00:00Z', '2026-10-12T12:00:00+08:00', '2026-10-12T24:00:00Z', '0000-01-01T12:00:00Z'])('does not report a commit accepted with an impossible or non-UTC timestamp: %s', async confirmedAt => {
    const f = fixture(); await f.session.load(); f.session.carry(holdingId); await f.session.preparePreview()
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const response = await originalRequest(path, options) as { data: { confirmed_at: string } }
      response.data.confirmed_at = confirmedAt; return response
    })
    await f.session.requestSave()
    expect(f.session.state.saved).toBeNull(); expect(f.session.state.phase).toBe('uncertain')
  })
  it.each(['2026-10-12T12:00:00Z', '2026-10-12T12:00:00.123456Z', '2024-02-29T12:00:00.000001Z'])('preserves a real UTC microsecond timestamp without converting the source: %s', async confirmedAt => {
    const f = fixture(), latest = context()
    latest.last_confirmation!.confirmed_at = confirmedAt
    f.latest(latest); await f.session.load()
    expect(f.session.state.context?.last_confirmation?.confirmed_at).toBe(confirmedAt)
    f.session.carry(holdingId); await f.session.preparePreview()
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const response = await originalRequest(path, options) as { data: { confirmed_at: string } }
      response.data.confirmed_at = confirmedAt; return response
    })
    await f.session.requestSave()
    expect(f.session.state.phase).toBe('saved'); expect(f.session.state.saved?.confirmed_at).toBe(confirmedAt)
  })
  it.each([Number.MAX_SAFE_INTEGER, 253402300800, 0, -1, 1.5])('refuses non-renderable or non-positive preview expiry: %s', async expiresAt => {
    const f = fixture(); await f.session.load(); f.session.carry(holdingId)
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const response = await originalRequest(path, options) as { data: { expires_at: number } }
      response.data.expires_at = expiresAt; return response
    })
    await f.session.preparePreview(); await f.session.requestSave()
    expect(f.session.state.preview).toBeNull(); expect(f.session.state.saved).toBeNull()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('admits the last second of the existing four-digit UTC year range', async () => {
    const f = fixture(); await f.session.load(); f.session.carry(holdingId)
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const response = await originalRequest(path, options) as { data: { expires_at: number } }
      response.data.expires_at = 253402300799; return response
    })
    await f.session.preparePreview()
    expect(f.session.state.preview?.expires_at).toBe(253402300799)
  })
  it('rejects business-date year zero in both facts and confirmation metadata', async () => {
    for (const target of ['fact', 'confirmation'] as const) {
      const f = fixture(), malformed = context()
      if (target === 'fact') malformed.holdings![0]!.as_of_date = '0000-01-01'
      else malformed.last_confirmation!.as_of_date = '0000-01-01'
      f.latest(malformed); await f.session.load()
      expect(f.session.state.context).toBeNull(); expect(f.session.state.saved).toBeNull()
    }
  })
  it.each(['archive', 'fund-zero', 'bond-zero', 'carry-zero'] as const)('refuses missing known required high-impact reason: %s', async kind => {
    const module = kind === 'bond-zero' ? 'bond' : 'equity'
    const f = fixture(module)
    const session = kind === 'archive' ? new ManualSession({ request: f.request } as ManualTransport,
      { module, period: '2026-10', asOf: '2026-10-12', archiveHoldingId: holdingId },
      { now: () => currentTime, key: () => 'archive-boundary' }) : f.session
    if (kind === 'carry-zero') {
      const latest = context(); (latest.holdings![0]!.units as { value: string }).value = '0'; f.latest(latest)
    }
    await session.load()
    if (kind === 'carry-zero') session.carry(holdingId)
    else if (kind !== 'archive') {
      selectCurrentWithReported(session, holdingId); session.edit(draft => {
        const change = draft.changes[0] as unknown as { units: { value: string }; quantity: { face_amount: { value: string } } }
        if (kind === 'bond-zero') {
          change.quantity.face_amount.value = '0'
          Object.assign(change, { purchase_lots: [{ settlement_date: null, face_amount: money('0'), total_cost: money('1234.56') }] })
        } else change.units.value = '0'
      })
    }
    await session.preparePreview(); await session.requestSave(); await session.confirmHighImpact()
    expect(session.state.preview).toBeNull(); expect(session.state.saved).toBeNull()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('keeps an expired unknown operation and its exact body/key locked after an inconclusive read', async () => {
    const f = fixture(); let time = currentTime
    const session = new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period: '2026-10', asOf: '2026-10-12' }, { now: () => time, key: () => 'original-expired-unknown' })
    await session.load(); session.carry(holdingId); await session.preparePreview()
    f.request.mockImplementationOnce(async () => { throw new TypeError('controlled unknown response') })
    await session.requestSave()
    const original = JSON.parse(JSON.stringify(draftMemory.get(session.memoryKey)))
    time += 601000
    await session.retrySave(); await session.retrySave()
    expect(session.state.phase).toBe('uncertain'); expect(session.state.saved).toBeNull()
    expect(draftMemory.get(session.memoryKey)).toEqual(original)
    expect(() => session.edit(draft => { draft.as_of = '2026-10-11' })).toThrow()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
    expect(f.request.mock.calls.at(-1)![0]).toContain('/context/')
    expect(session.state.message).toContain('预览已过期')
    const reopened = new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period: '2026-10', asOf: '2026-10-12' }, { now: () => time, key: () => 'must-not-rebind' })
    await reopened.load(); await reopened.retrySave()
    expect(reopened.state.phase).toBe('uncertain'); expect(draftMemory.get(session.memoryKey)).toEqual(original)
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
  })
  it.each(['fund-zero', 'bond-zero', 'carry-zero'] as const)('admits the bound required zero reason but still waits for a separate confirmation: %s', async kind => {
    const f = fixture(kind === 'bond-zero' ? 'bond' : 'equity')
    if (kind === 'carry-zero') {
      const latest = context(); (latest.holdings![0]!.units as { value: string }).value = '0'; f.latest(latest)
    }
    await f.session.load()
    if (kind === 'carry-zero') f.session.carry(holdingId)
    else {
      selectCurrentWithReported(f.session, holdingId); f.session.edit(draft => {
        const change = draft.changes[0] as unknown as { units: { value: string }; quantity: { face_amount: { value: string } } }
        if (kind === 'bond-zero') {
          change.quantity.face_amount.value = '0'
          Object.assign(change, { purchase_lots: [{ settlement_date: null, face_amount: money('0'), total_cost: money('1234.56') }] })
        } else change.units.value = '0'
      })
    }
    const originalRequest = f.request.getMockImplementation()!
    f.request.mockImplementationOnce(async (path, options) => {
      const response = await originalRequest(path, options) as { data: Record<string, unknown> }
      response.data.high_impact = [{ holding_id: holdingId, reason: kind === 'bond-zero' ? 'FACE_AMOUNT_ZERO' : 'UNITS_ZERO' }]
      response.data.challenge = 'required-zero-bound-challenge'; return response
    })
    await f.session.preparePreview(); await f.session.requestSave()
    expect(f.session.state.phase).toBe('high-impact')
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
    await f.session.confirmHighImpact()
    expect(f.session.state.phase).toBe('saved')
    expect(f.calls.at(-1)!.options.body).toMatchObject({ challenge: 'required-zero-bound-challenge' })
  })
  it('rejects the original year-zero last-confirmation period counterexample before editing', async () => {
    const f = fixture(), malformed = context()
    malformed.last_confirmation!.period = '0000-10'
    expect(() => admitContext(malformed)).toThrow(ApiError)
    f.latest(malformed); await f.session.load()
    expect(f.session.state.context).toBeNull(); expect(f.session.state.saved).toBeNull()
  })
  it.each(['0000-10', '10000-10', '2026-00', '2026-13'])('rejects an invalid actual caller period: %s', period => {
    const f = fixture()
    expect(() => new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period, asOf: '2026-10-12' })).toThrow(TypeError)
    expect(f.request).not.toHaveBeenCalled()
  })
  it.each(['0000-01-01', '2026-02-30'])('rejects an impossible caller as-of: %s', asOf => {
    const f = fixture()
    expect(() => new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period: '2026-10', asOf })).toThrow(TypeError)
    expect(f.request).not.toHaveBeenCalled()
  })
  it('checks the actual current context period even at the direct DTO admission boundary', () => {
    const malformed = context(); malformed.period = '0000-10'
    expect(() => admitContext(malformed)).toThrow(ApiError)
  })
  it('refuses a year-zero candidate period without creating a confirmation', async () => {
    const f = fixture(); await f.session.load(); f.session.carry(holdingId)
    f.session.edit(draft => { draft.period = '0000-10' })
    await f.session.preparePreview(); await f.session.requestSave()
    expect(f.session.state.preview).toBeNull(); expect(f.session.state.saved).toBeNull()
    expect(f.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })
  it.each(['0001-01', '9999-12'])('preserves a legal boundary period and the derived first-year previous sentinel: %s', period => {
    const legal = context()
    legal.period = period; legal.previous_period = period === '0001-01' ? '0000-12' : '9999-11'
    legal.last_confirmation!.period = period
    expect(() => admitContext(legal)).not.toThrow()
    const f = fixture()
    expect(() => new ManualSession({ request: f.request } as ManualTransport,
      { module: 'equity', period, asOf: `${period}-01` })).not.toThrow()
    expect(legal.previous_period).toBe(period === '0001-01' ? '0000-12' : '9999-11')
  })
})
