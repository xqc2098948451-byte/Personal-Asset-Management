import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { draftMemory } from '../../api/client'
import { ManualSession } from './state'
import { admitContext, admitPreview } from './admission'
import ManualFactFields from './ManualFactFields.vue'
import { fixturePreview } from './manual-fixtures'
import { copy, money } from './types'
import type { BondChange, ManualCandidate, ManualContext, ManualTransport } from './types'

const id = '11111111-1111-4111-8111-111111111111'
const revision = '22222222-2222-4222-8222-222222222222'
const lot = (date: string | null, face = '1000', cost = '1001.01') => ({ settlement_date: date, face_amount: money(face), total_cost: money(cost) })
function setup(lots?: ReturnType<typeof lot>[] | null) {
  let context: ManualContext = { schema_version: 1, module: 'bond', period: '2026-10', data_generation: 1,
    base_revisions: { [id]: { holding_revision: revision, dca_revision: null } }, last_confirmation: null,
    previous_period: '2026-09', previous_period_facts: [], carry_forward_candidates: [], dca_plans: [],
    holdings: [{ holding_id: id, revision_id: revision, confirmation_id: id, as_of_date: '2026-09-30',
      bond_code: 'TESTLOT', module: 'bond', archived: false, quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('1000') },
      total_cost: money('1001.01'), ...(lots === undefined ? {} : { purchase_lots: lots }) }] }
  const request = vi.fn(async (path: string, options?: { body?: unknown }) => {
    if (path.includes('/context/')) return { data: copy(context) }
    const body = options!.body as { candidate: ManualCandidate }
    if (path.endsWith('/preview/')) return { data: { ...body, ...fixturePreview(body.candidate, context),
      preview_id: id, content_hash: 'a'.repeat(64), preview_binding: 'synthetic', expires_at: 2_000_000_000, high_impact: [], challenge: null } }
    return { data: { id, module: 'bond', period: '2026-10', as_of_date: '2026-10-12', confirmed_at: '2026-10-12T10:00:00Z',
      preview_id: id, content_hash: 'a'.repeat(64), published_generation: context.data_generation + 1 } }
  })
  const session = new ManualSession({ request } as ManualTransport, { module: 'bond', period: '2026-10', asOf: '2026-10-12' })
  const change = () => session.state.draft.changes[0] as BondChange
  function topup(date = '2026-10-10') {
    session.selectBondTopup(id)
    Object.assign(session.state.entryInputs[id]!, { addedUnits: '1', tradeTotal: '99.99', unitPrice: '98', settlementDate: date })
    session.changed()
  }
  return { session, request, change, topup, context: () => context, latest: (value: ManualContext) => { context = value } }
}
beforeEach(() => draftMemory.clear())

describe('bond purchase lots through the signed manual flow', () => {
  it.each([undefined, null])('keeps legacy date unknown (%s) and appends exactly one actual-cost lot on repeated input', async old => {
    const h = setup(old); await h.session.load(); h.topup(); h.session.changed(); h.session.changed()
    expect(h.change()).toMatchObject({ purchase_lots: [lot(null), lot('2026-10-10', '100', '99.99')] })
    await h.session.preparePreview(); expect(h.session.state.phase).toBe('preview')
    await h.session.requestSave(); expect(h.session.state.phase).toBe('saved')
    const commit = h.request.mock.calls.find(([path]) => path.endsWith('/commit/'))![1]!.body
    expect(commit).toMatchObject({ candidate: { changes: [{ purchase_lots: [lot(null), lot('2026-10-10', '100', '99.99')] }] } })
  })
  it.each(['', '2026-02-30', '2026-10-13'])('blocks preview with absent, impossible or future settlement date %s', async date => {
    const h = setup(); await h.session.load(); h.topup(date); await h.session.preparePreview()
    expect(h.request.mock.calls.some(([path]) => path.endsWith('/preview/'))).toBe(false)
    expect(h.session.state.entryErrors[id]).toHaveProperty('settlementDate')
  })
  it('requires an explicit date on a new trade and uses actual total rather than the price product', async () => {
    const h = setup(); await h.session.load(); h.session.addBondFromTrade(revision)
    const change = h.change(); change.bond_code = 'NEWLOT'
    if (change.quantity.basis !== 'UNITS_CONVERSION') throw new Error('trade required')
    change.quantity.original_units.value = '1'; change.total_cost.value = '100.01'
    Object.assign(h.session.state.entryInputs[revision]!, { unitPrice: '99' }); h.session.changed()
    await h.session.preparePreview(); expect(h.session.state.entryErrors[revision]).toHaveProperty('settlementDate')
    Object.assign(h.session.state.entryInputs[revision]!, { settlementDate: '2026-10-09' }); h.session.changed()
    await h.session.preparePreview(); expect(h.session.state.phase).toBe('preview')
    expect(change).toMatchObject({ purchase_lots: [lot('2026-10-09', '100', '100.01')] })
  })
  it('does not let a generic new holding bypass explicit settlement dates', async () => {
    const h = setup(); await h.session.load(); h.session.addBond(revision)
    const change = h.change(); change.bond_code = 'NEWLOT'
    change.quantity.face_amount = money('100'); change.total_cost = money('100.01')
    h.session.changed(); await h.session.preparePreview()
    expect(h.session.state.entryErrors[revision]).toHaveProperty('purchase_lots')
    change.purchase_lots = [lot(null, '100', '100.01')]; h.session.changed(); await h.session.preparePreview()
    expect(h.session.state.preview).toBeNull()
    change.purchase_lots[0]!.settlement_date = '2026-10-09'; h.session.changed(); await h.session.preparePreview()
    expect(h.session.state.phase).toBe('preview')
  })
  it('refreshes baseline lots as well as amounts during explicit top-up rebase', async () => {
    const h = setup([lot('2026-08-01')]); await h.session.load(); h.topup()
    const next = copy(h.context()); next.data_generation = 2
    Object.assign(next.holdings![0]!, { quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('1500') },
      total_cost: money('1502.02'), purchase_lots: [lot('2026-08-01'), lot('2026-09-01', '500', '501.01')] })
    h.latest(next); await h.session.load(); expect(h.session.state.phase).toBe('conflict')
    h.session.useLatestBaseline(); h.session.changed()
    expect(h.change()).toMatchObject({ purchase_lots: [lot('2026-08-01'), lot('2026-09-01', '500', '501.01'), lot('2026-10-10', '100', '99.99')] })
    await h.session.preparePreview(); expect(h.session.state.phase).toBe('preview')
  })
  it('preserves multiple backfilled historical lots and null remainder, blocking exact-sum mismatch', async () => {
    const h = setup([lot('2026-08-01')]); await h.session.load(); h.session.selectCurrent(id)
    expect(h.change()).toMatchObject({ purchase_lots: [lot('2026-08-01')] })
    Object.assign(h.change(), { purchase_lots: [lot('2026-08-01', '400', '400.01'), lot(null, '600', '601')] }); h.session.changed()
    await h.session.preparePreview(); expect(h.session.state.phase).toBe('preview')
    Object.assign(h.change(), { purchase_lots: [lot('2026-08-01', '400', '400.01'), lot(null, '600', '601.01')] }); h.session.changed()
    await h.session.preparePreview(); expect(h.session.state.preview).toBeNull()
    expect(h.session.state.entryErrors[id]).toHaveProperty('purchase_lots')
  })
  it('rejects malformed wire lots, oversized lists, extra keys and mismatched sums in context', () => {
    for (const lots of [[lot('2026-02-30')], [lot('2026-10-01')], [lot(null), ...Array.from({ length: 128 }, () => lot(null, '0', '0'))], [lot(null, '999')], [{ ...lot(null), extra: true }]]) {
      const h = setup(lots); expect(() => admitContext(h.context())).toThrow()
    }
    expect(() => admitContext(setup([lot(null), ...Array.from({ length: 127 }, () => lot(null, '0', '0'))]).context())).not.toThrow()
  })
  it('blocks a 129th top-up lot even when the batch totals exactly match the balance', async () => {
    const h = setup([lot(null), ...Array.from({ length: 127 }, () => lot(null, '0', '0'))])
    await h.session.load(); h.topup(); await h.session.preparePreview()
    expect(h.session.state.entryErrors[id]!.purchase_lots).toContain('128')
    expect(h.request.mock.calls.some(([path]) => path.endsWith('/preview/'))).toBe(false)
  })
  it('retains original lots and settlement date when a top-up draft is reopened and reread', async () => {
    const h = setup([lot('2026-08-01')]); await h.session.load(); h.topup()
    const reopened = new ManualSession({ request: h.request } as ManualTransport, { module: 'bond', period: '2026-10', asOf: '2026-10-12' })
    await reopened.load(); reopened.changed()
    expect(reopened.state.entryInputs[id]).toMatchObject({ settlementDate: '2026-10-10', baseLots: [lot('2026-08-01')] })
    expect(reopened.state.draft.changes[0]).toMatchObject({ purchase_lots: [lot('2026-08-01'), lot('2026-10-10', '100', '99.99')] })
  })
  it('preserves top-up inputs when changing modes is rejected during a request', async () => {
    const h = setup(); await h.session.load(); h.topup()
    const inputs = copy(h.session.state.entryInputs)
    h.session.state.busy = true
    expect(() => h.session.selectCurrent(id)).toThrow()
    expect(h.session.state.entryInputs).toEqual(inputs)
  })
  it('compares cents exactly above Number safe precision and rejects excess amount scale', async () => {
    const h = setup(); await h.session.load(); h.session.selectCurrent(id)
    Object.assign(h.change(), { quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('90071992547409.93') },
      total_cost: money('0.3'), purchase_lots: [lot(null, '90071992547409.92', '0.1'), lot(null, '0.01', '0.2')] })
    h.session.changed(); await h.session.preparePreview(); expect(h.session.state.phase).toBe('preview')
    h.change().purchase_lots![1]!.total_cost.value = '0.201'; h.session.changed(); await h.session.preparePreview()
    expect(h.session.state.preview).toBeNull(); expect(h.session.state.entryErrors[id]).toHaveProperty('purchase_lots')
  })
  it('rejects a signed preview whose lot date differs from the submitted intent', async () => {
    const h = setup(); await h.session.load(); h.topup(); await h.session.preparePreview()
    const preview = copy(h.session.state.preview!); expect(preview).not.toBeNull()
    const entry = preview.change_summary.holdings![0]!.new! as { purchase_lots: ReturnType<typeof lot>[] }
    entry.purchase_lots[1]!.settlement_date = '2026-10-11'
    expect(() => admitPreview(preview, h.session.state.draft, h.context())).toThrow()
  })
  it('edits historical lots using real component inputs while retaining unknown dates', async () => {
    const h = setup(); await h.session.load(); h.session.selectCurrent(id)
    const view = mount(ManualFactFields, { props: { change: h.change(), module: 'bond', showErrors: true },
      attrs: { onEdited: () => h.session.changed() } })
    expect(view.find('input[aria-label="批次1结算日"]').exists()).toBe(true)
    expect((view.get('input[aria-label="批次1结算日"]').element as HTMLInputElement).value).toBe('')
    await view.get('input[aria-label="批次1面额（元）"]').setValue('400')
    await view.get('input[aria-label="批次1实付成本（元）"]').setValue('400.01')
    await view.get('input[aria-label="批次1结算日"]').setValue('2026-08-01')
    await view.get('button[data-lot-remainder]').trigger('click'); await flushPromises()
    expect(h.change()).toMatchObject({ purchase_lots: [lot('2026-08-01', '400', '400.01'), lot(null, '600', '601')] })
    view.unmount()
  })
})
