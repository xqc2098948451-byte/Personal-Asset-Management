import { mount, flushPromises as flushVue } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { privacyMode } from '../theme/privacy'
import ManualFactFields from './ManualFactFields.vue'
import ManualConfirmationDrawer from './ManualConfirmationDrawer.vue'
import HighImpactDialog from './HighImpactDialog.vue'
import ManualControls from '../read/ManualControls.vue'
import { holding } from '../read/assets'
import { wire } from '../../../tests/fixtures/read'
import { draftMemory } from '../../api/client'
import { ApiError } from '../../api/client'
import { fixturePreview } from './manual-fixtures'
import type { ManualAction, ManualCandidate, ManualContext, ManualTransport } from './types'

const id = '11111111-1111-4111-8111-111111111111'
const otherId = '33333333-3333-4333-8333-333333333333'
const independentId = '44444444-4444-4444-8444-444444444444'
const value = (text: string, unit = 'CNY', scale = 2) => ({ value: text, unit, scale })
function transport(module = 'gold', extraHolding = false, codes = ['TEST030', 'TEST031']) {
  let current: ManualContext
  const request = vi.fn(async (path: string, options?: { body?: unknown }) => {
    if (path.includes('/fund-check/?as_of=')) {
      const params = new URL(path, 'https://example.test').searchParams
      return { data: { holding_id: id, as_of_date: params.get('as_of'), nav_date: params.get('nav_date'),
        basis_hash: 'b'.repeat(64), mode: params.get('as_of')! < '2026-09-30' ? 'HISTORICAL' : 'CURRENT',
        baseline_revision_id: null, baseline_date: null, day_nav: null, plan: null, in_transit: { kind: 'NONE' }, records: [],
        prediction: { reasons: [], applications: [], expected: { units: '12.5', total_cost: '1234.56', market_value: null, unrealized_pl: null, unrealized_return: null } } } }
    }
    if (path.includes('/context/')) {
      const response = { data: { schema_version: 1, module, period: '2026-10', data_generation: 3,
      base_revisions: { [id]: module === 'cash' ? { cash_revision: id } : { holding_revision: id, dca_revision: null } },
      last_confirmation: { id, module, period: '2026-09', as_of_date: '2026-09-30', confirmed_at: '2026-10-01T08:00:00Z',
        preview_id: id, content_hash: 'a'.repeat(64), published_generation: 3 },
      previous_period: '2026-09', previous_period_facts: [], carry_forward_candidates: [{ holding_id: id, position_id: id, confirmation_id: id, draft_only: true, include_dca_available: false }],
      holdings: [{ holding_id: id, revision_id: id, confirmation_id: id, as_of_date: '2026-09-30', fund_code: codes[0]!,
        bond_code: 'BOND030', module, archived: false, bucket: module === 'equity' ? 'sp500' : null, units: value('12.5', 'fund_units', 6), total_cost: value('1234.56'),
        in_transit: { kind: 'NONE' }, conflict_status: 'CLEAR', quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: value('1250') } }],
      dca_plans: [], cash_positions: module === 'cash' ? [{ position_id: id, revision_id: id, confirmation_id: id,
        as_of_date: '2026-09-30', module, cash_kind: 'PENDING_ALLOCATION', currency: 'CNY', amount: value('75.01'), intended_asset: null }] : undefined } }
      current = response.data as unknown as ManualContext
      if (extraHolding) {
        current.holdings!.push({ ...current.holdings![0]!, holding_id: otherId, revision_id: otherId, fund_code: codes[1]! })
        current.base_revisions[otherId] = { holding_revision: otherId, dca_revision: null }
      }
      return response
    }
    if (path.endsWith('/preview/')) {
      const candidate = (options?.body as { candidate: ManualCandidate }).candidate
      const high = !!(candidate.changes.length + candidate.carry_forward.length)
      return { data: { ...(options?.body as object), ...fixturePreview(candidate, current),
      preview_id: '22222222-2222-4222-8222-222222222222', content_hash: 'a'.repeat(64),
      preview_binding: 'synthetic.preview.binding', challenge: high ? 'synthetic.challenge.binding' : null,
      expires_at: Math.floor(Date.now() / 1000) + 600, high_impact: high ? [{ holding_id: id, reason: 'TOTAL_COST_CHANGE_REVIEW_REQUIRED' }] : [] } }
    }
    return { data: { id, module, period: '2026-10', as_of_date: '2026-10-12', confirmed_at: '2026-10-12T08:00:00Z',
      preview_id: '22222222-2222-4222-8222-222222222222', content_hash: 'a'.repeat(64), published_generation: 4 } }
  })
  return { request }
}
const wrappers: ReturnType<typeof mount>[] = []
function drawer(module: 'equity' | 'gold' | 'bond' | 'cash' = 'gold', initialAction?: ManualAction, client = transport(module)) {
  const wrapper = mount(ManualConfirmationDrawer, { props: { modelValue: true, module, period: '2026-10', asOf: '2026-10-12', transport: client as ManualTransport, initialAction },
    attachTo: document.body, global: { stubs: { teleport: true, transition: false } } })
  wrappers.push(wrapper)
  return { wrapper, client }
}
function button(wrapper: ReturnType<typeof mount>, text: string) {
  const result = wrapper.findAll('button').find(item => item.text() === text)
  expect(result, `Missing button ${text}`).toBeDefined()
  return result!
}
async function flushPromises() {
  await flushVue()
  await vi.dynamicImportSettled()
}
beforeEach(() => draftMemory.clear())
afterEach(() => { wrappers.splice(0).forEach(wrapper => wrapper.unmount()); document.body.innerHTML = '' })
describe('shared manual drawer interactions', () => {
  it('dismisses an untouched DCA without a header or save and saves a complete draft from the backdrop', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'dca-add' })
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('添加定投')
    expect(wrapper.find('.el-drawer__header').exists()).toBe(false)
    expect(wrapper.text()).toContain('点击遮罩将自动预览并保存')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/preview/'))).toHaveLength(0)
    await wrapper.get('input[aria-label="定投基金代码"]').setValue('SYNTH-BACKDROP')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('80')
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await wrapper.get('.asset-form-backdrop').trigger('click')
    await flushPromises()
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
    expect(wrapper.emitted('saved')).toHaveLength(1)
    expect(wrapper.emitted('update:modelValue')).toEqual([[false], [false]])
  })

  it('dismisses an incomplete draft and restores it without sending a preview or commit', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'dca-add' })
    await flushPromises()
    await wrapper.get('input[aria-label="定投基金代码"]').setValue('SYNTH-DRAFT')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    expect(client.request.mock.calls.every(([path]) => path.includes('/context/'))).toBe(true)
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    expect(wrapper.get<HTMLInputElement>('input[aria-label="定投基金代码"]').element.value).toBe('SYNTH-DRAFT')
  })

  it('dismisses a holding draft with an invalid nonempty quantity without requesting a preview', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-add' })
    await flushPromises()
    await wrapper.get('input[aria-label="基金代码"]').setValue('SYNTH-LOCAL-ERROR')
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('abc')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/preview/'))).toHaveLength(0)
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    expect(wrapper.get<HTMLInputElement>('input[aria-label="已持有份额（份）"]').element.value).toBe('abc')
  })

  it('dismisses an invalid nonempty cash amount without requesting a preview', async () => {
    const { wrapper, client } = drawer('cash', { kind: 'holding-add' })
    await flushPromises()
    await wrapper.get('input[placeholder="例如：招商银行活期"]').setValue('合成现金账户')
    await wrapper.get('input[inputmode="decimal"]').setValue('9.123')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/preview/'))).toHaveLength(0)
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    expect(wrapper.get<HTMLInputElement>('input[inputmode="decimal"]').element.value).toBe('9.123')
  })

  it('allows backdrop dismissal only after the write finishes and retries the original uncertain request on reopening', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    let rejectFirst: ((error: Error) => void) | undefined
    client.request.mockImplementation((path, options) => path.endsWith('/commit/') && !rejectFirst
      ? new Promise((_resolve, reject) => { rejectFirst = reject }) : original(path, options))
    const { wrapper } = drawer('gold', { kind: 'dca-add' }, client)
    await flushPromises()
    await wrapper.get('input[aria-label="定投基金代码"]').setValue('SYNTH-PENDING')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('80')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    await flushPromises()
    expect(rejectFirst).toBeDefined()
    await wrapper.get('.asset-form-backdrop').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    rejectFirst!(new Error('lost receipt'))
    await flushPromises()
    await wrapper.get('.asset-form-backdrop').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await button(wrapper, '查询保存结果，再使用相同操作重试').trigger('click')
    await flushPromises()
    const commits = client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))
    expect(commits).toHaveLength(2)
    expect(commits[1]).toEqual(commits[0])
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('shows a definitive save failure and lets the next backdrop click close without retrying', async () => {
    const client = transport('gold')
    const original = client.request.getMockImplementation()!
    client.request.mockImplementation((path, options) => path.endsWith('/commit/')
      ? Promise.reject(new ApiError(400, 'INVALID_AMOUNT')) : original(path, options))
    const { wrapper } = drawer('gold', { kind: 'dca-add' }, client)
    await flushPromises()
    await wrapper.get('input[aria-label="定投基金代码"]').setValue('SYNTH-REJECT')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('80')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('请求未被接受')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    await wrapper.get('.asset-form-backdrop').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
  })

  it('keeps the second confirmation when a holding change is high impact', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('13.5')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    await flushPromises()
    expect(wrapper.findComponent(HighImpactDialog).exists()).toBe(true)
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    await button(wrapper, '我已核对，确认此修改').trigger('click')
    await flushPromises()
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
  })

  it('lets the backdrop dismiss an unconfirmed high-impact change without committing', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('13.5')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await wrapper.get('.asset-form-backdrop').trigger('click')
    await flushPromises()
    const confirmationBackdrop = wrapper.get('.el-overlay-dialog')
    expect(confirmationBackdrop.text()).toContain('高影响修改')
    expect(confirmationBackdrop.find('.el-dialog__headerbtn').exists()).toBe(false)
    await confirmationBackdrop.trigger('mousedown')
    await confirmationBackdrop.trigger('mouseup')
    await confirmationBackdrop.trigger('click')
    expect(wrapper.findComponent(HighImpactDialog).exists()).toBe(false)
    const backdrop = wrapper.get('.asset-form-backdrop')
    await backdrop.trigger('mousedown')
    await backdrop.trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })

  it.each(['减仓', '清仓并删除'])('dismisses %s without a header or transfer and restores the draft', async action => {
    const original = transport('gold').request
    const request = vi.fn((path: string, options?: { body?: unknown }) => path === '/api/v1/cash/calibration-context/'
      ? Promise.resolve({ data_generation: 3, data: { cash_positions: [{ position_id: otherId, revision_id: otherId,
        storage_label: '合成账户', cash_kind: 'INVESTMENT', amount: value('100') }] } })
      : original(path, options))
    const wrapper = mount(ManualControls, { props: { module: 'gold', contextual: true, transport: { request } as ManualTransport },
      attachTo: document.body, global: { stubs: { teleport: true, transition: false } } })
    wrappers.push(wrapper)
    const row = holding({ ...wire.assets.gold.data.funds[0], holding_id: id })
    async function openSale() {
      wrapper.vm.manageHolding(row)
      await flushPromises()
      await button(wrapper, action).trigger('click')
      await flushPromises()
    }
    await openSale()
    const dialog = wrapper.get('[role="dialog"].open')
    const backdrop = wrapper.get('.asset-form-backdrop:has(.open)')
    const amount = 'input[aria-label="净到账金额（元）"]'
    expect(dialog.find('.el-drawer__header').exists()).toBe(false)
    await dialog.get(amount).setValue('123.45')
    await dialog.get('select[aria-label="资金去向"]').setValue(otherId)
    if (action === '减仓') await dialog.get('input[aria-label="交易份额"]').setValue('2')
    await dialog.get(amount).trigger('mousedown')
    await backdrop.trigger('mouseup')
    await backdrop.trigger('click')
    expect(wrapper.find('[role="dialog"].open').exists()).toBe(true)
    await backdrop.trigger('mousedown')
    await backdrop.trigger('mouseup')
    await backdrop.trigger('click')
    await flushPromises()
    expect(wrapper.find('[role="dialog"].open').exists()).toBe(false)
    expect(request.mock.calls.every(([path]) => !path.endsWith('/preview/') && !path.endsWith('/commit/'))).toBe(true)
    await openSale()
    expect(wrapper.get<HTMLInputElement>(amount).element.value).toBe('123.45')
    expect(wrapper.get<HTMLSelectElement>('select[aria-label="资金去向"]').element.value).toBe(otherId)
  })
  it.each(['equity', 'gold'] as const)('allows an unheld fund DCA in %s', async module => {
    const { wrapper, client } = drawer(module, { kind: 'dca-add' })
    await flushPromises()
    expect((wrapper.get('select[aria-label="基金来源"]').element as HTMLSelectElement).value).toBe('')
    const code = wrapper.get<HTMLInputElement>('input[aria-label="定投基金代码"]')
    if (module === 'equity') {
      await code.setValue(' 017641 ')
      expect(wrapper.text()).toContain('摩根标普500指数(QDII)人民币A')
    }
    await code.setValue(' synth-unheld ')
    expect(code.element.value).toBe('SYNTH-UNHELD')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('80')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    expect(wrapper.find('.manual-preview').exists()).toBe(true)
    const preview = client.request.mock.calls.find(([path]) => path.endsWith('/preview/'))!
    const change = (preview[1]?.body as { candidate: ManualCandidate }).candidate.dca_changes[0]!
    expect(change).toMatchObject({ operation: 'CREATE', fund_code: 'SYNTH-UNHELD' })
    expect(change).toMatchObject({ purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0' } })
    expect(wrapper.text()).toContain('净申购金额')
    expect('holding_id' in change).toBe(false)
  })
  it('opens a DCA code form when there are no holdings', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      const result = await original(path, options)
      if (path.includes('/context/')) {
        const context = (result as { data: ManualContext }).data
        context.holdings = []; context.base_revisions = {}; context.carry_forward_candidates = []
      }
      return result
    })
    const { wrapper } = drawer('gold', { kind: 'dca-add' }, client)
    await flushPromises()
    expect(wrapper.find('input[aria-label="定投基金代码"]').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('原持仓的定投状态已变化')
  })
  it('edits an independent DCA without showing holding fields', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      const result = await original(path, options)
      if (path.includes('/context/')) {
        const context = (result as { data: ManualContext }).data
        context.dca_plans = [{ plan_id: independentId, holding_id: null, fund_code: 'SYNTH-UNHELD',
          module: 'gold', revision_id: independentId, amount: value('80'),
          frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-10-01' }]
        context.base_revisions[independentId] = { holding_revision: null, dca_revision: independentId }
      }
      return result
    })
    const { wrapper } = drawer('gold', { kind: 'dca-edit', holdingId: independentId }, client)
    await flushPromises()
    expect(wrapper.text()).toContain('SYNTH-UNHELD')
    expect(wrapper.get('.manual-draft-card').find('h3').exists()).toBe(false)
    expect(wrapper.text()).toContain('渠道和申购费用未知')
    expect(wrapper.find('input[aria-label="已持有份额（份）"]').exists()).toBe(false)
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('95')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    expect(wrapper.find('.manual-preview').exists()).toBe(true)
    const preview = client.request.mock.calls.find(([path]) => path.endsWith('/preview/'))!
    expect((preview[1]?.body as { candidate: ManualCandidate }).candidate.dca_changes[0]).toMatchObject({
      operation: 'REVISE', plan_id: independentId, amount: value('95') })
  })
  it('shows only the selected holding form when editing from its row', async () => {
    const { wrapper } = drawer('equity', { kind: 'holding-edit', holdingId: id }, transport('equity', true))
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('校对持仓')
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect(wrapper.text()).toContain('TEST030')
    expect(wrapper.get('.manual-draft-card').find('h3').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('TEST031')
    for (const extra of ['编辑事实', '沿用为草稿', '编辑定投计划', '归档', '新增基金事实', '上月（']) {
      expect(wrapper.text()).not.toContain(extra)
    }
    expect((wrapper.get('input[aria-label="已持有份额（份）"]').element as HTMLInputElement).value).toBe('12.5')
  })
  it('selects a different business day without carrying the later reported input', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('987')
    await wrapper.get('input[aria-label="校对日期"]').setValue('2026-09-15')
    await flushPromises()
    expect(client.request.mock.calls.some(([path]) => path.endsWith('/fund-check/?as_of=2026-09-15'))).toBe(true)
    expect(wrapper.text()).toContain('历史校对')
    expect((wrapper.get('input[aria-label="当前市值（元）"]').element as HTMLInputElement).value).toBe('')
    expect((wrapper.get('input[aria-label="已持有份额（份）"]').element as HTMLInputElement).value).toBe('')
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('12')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    const sent = client.request.mock.calls.find(([path]) => path.endsWith('/preview/'))
    expect(sent?.[1]?.body).toMatchObject({ candidate: { as_of: '2026-09-15', period: '2026-09', fund_check_basis: 'b'.repeat(64) } })
  })
  it('opens the new holding fields directly without listing old holdings', async () => {
    const { wrapper } = drawer('gold', { kind: 'holding-add' }, transport('gold', true))
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('添加持仓')
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect(wrapper.find('input[aria-label="基金代码"]').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('TEST030')
    expect(wrapper.text()).not.toContain('TEST031')
    expect(wrapper.text()).not.toContain('新增基金事实')
  })
  it('opens one DCA add form directly and preserves typed values when choosing another holding', async () => {
    const { wrapper } = drawer('gold', { kind: 'dca-add' }, transport('gold', true))
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('添加定投')
    expect(wrapper.find('input[aria-label="当前定投金额（元）"]').exists()).toBe(true)
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('填写定投计划')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('250')
    await wrapper.get('select[aria-label="基金来源"]').setValue(otherId)
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect((wrapper.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('250')
    expect(wrapper.text()).not.toContain('编辑事实')
  })
  it('shows confirmed share names and codes while keeping the holding IDs for DCA selection', async () => {
    const { wrapper } = drawer('equity', { kind: 'dca-add' }, transport('equity', true, ['161125', '161130']))
    await flushPromises()
    const chooser = wrapper.get('select[aria-label="基金来源"]')
    expect(chooser.findAll('option').map(option => [option.attributes('value'), option.text()])).toEqual([
      ['', '输入基金代码'], [id, '易方达标普500指数（QDII-LOF）A · 161125'],
      [otherId, '易方达纳斯达克100ETF联接（QDII-LOF）A · 161130'],
    ])
  })
  it('遮住债券面额、成本和历史批次，保留原始金额', async () => {
    const previous = privacyMode.value
    const money = (value: string) => ({ value, unit: 'CNY', scale: 2 } as const)
    const wrapper = mount(ManualFactFields, { props: { module: 'bond', change: {
      operation: 'REVISE', holding_id: id, quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('1250') },
      total_cost: money('1234.56'), purchase_lots: [{ settlement_date: null, face_amount: money('1250'), total_cost: money('1234.56') }],
    } } })
    try {
      privacyMode.value = true
      await flushPromises()
      const fields = wrapper.findAll<HTMLInputElement>('input[inputmode="decimal"]')
      expect(fields.map(field => field.element.value)).toEqual(Array(4).fill('****'))
      privacyMode.value = false
      await flushPromises()
      expect(fields.map(field => field.element.value)).toEqual(['1250', '1234.56', '1250', '1234.56'])
    } finally {
      wrapper.unmount()
      privacyMode.value = previous
    }
  })
  it('只在编辑时显示基金份额，保留原值和必填校验', async () => {
    const previous = privacyMode.value
    const { wrapper } = drawer('gold', { kind: 'holding-edit', holdingId: id })
    try {
      privacyMode.value = true
      await flushPromises()
      const input = wrapper.get<HTMLInputElement>('input[inputmode="decimal"]')
      expect(input.element.type).toBe('text')
      expect(input.element.value).toBe('****')
      await input.trigger('focus')
      expect(input.element.value).toBe('12.5')
      await input.setValue('2700')
      await input.trigger('blur')
      expect(input.element.value).toBe('****')
      expect(input.element.checkValidity()).toBe(true)
      await input.trigger('focus')
      expect(input.element.value).toBe('2700')
      await input.setValue('')
      await input.trigger('blur')
      expect(input.element.validity.valueMissing).toBe(true)
    } finally {
      wrapper.unmount()
      privacyMode.value = previous
    }
  })
  it('groups the month and as-of date in the bond edit form', async () => {
    const { wrapper } = drawer('bond', { kind: 'holding-edit', holdingId: id })
    await wrapper.setProps({ showPeriodSelector: true })
    await flushPromises()
    const dates = wrapper.get('.entry-dates')
    expect(dates.get<HTMLInputElement>('input[type="month"]').element.value).toBe('2026-10')
    expect(dates.get<HTMLInputElement>('input[type="date"]').element.value).toBe('2026-10-12')
    expect(wrapper.findAll('input[type="month"]')).toHaveLength(1)
  })
  it('opens a new holding draft from the contextual add action without saving', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-add' })
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('添加持仓')
    expect(wrapper.find('input[aria-label="基金代码"]').exists()).toBe(true)
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/preview/') || path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('opens the selected holding revision with its old fact already selected', async () => {
    const { wrapper } = drawer('gold', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('校对持仓')
    expect((wrapper.get('input[aria-label="已持有份额（份）"]').element as HTMLInputElement).value).toBe('12.5')
  })
  it('starts DCA addition with fund code entry even when a holding is eligible', async () => {
    const { wrapper } = drawer('gold', { kind: 'dca-add' })
    await flushPromises()
    expect(wrapper.get('select[aria-label="基金来源"]').findAll('option')).toHaveLength(2)
    expect((wrapper.get('select[aria-label="基金来源"]').element as HTMLSelectElement).value).toBe('')
    expect(wrapper.find('input[aria-label="定投基金代码"]').exists()).toBe(true)
    expect(wrapper.find('input[aria-label="当前定投金额（元）"]').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('暂无可添加定投计划')
  })

  it.each(['equity', 'gold'] as const)('derives %s holding revision cost from market value and profit', async module => {
    const { wrapper, client } = drawer(module, { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    expect(wrapper.find('input[aria-label="总成本（元）"]').exists()).toBe(false)
    const comparison = wrapper.get('[aria-label="所选日期校对"]').element
    expect(wrapper.get('form').element.compareDocumentPosition(comparison) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(wrapper.find('select[aria-label="在途资料"]').exists()).toBe(false)
    expect(wrapper.find('input[aria-label="当前市值（元）"]').exists()).toBe(true)
    expect(wrapper.find('input[aria-label="浮动盈亏（元，可为负）"]').exists()).toBe(true)
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('13.5')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1410.50')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('-89.50')
    expect(wrapper.get('[data-derived-cost]').text()).toContain('1500')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    const preview = client.request.mock.calls.find(([path]) => path.endsWith('/preview/'))!
    expect((preview[1]?.body as { candidate: ManualCandidate }).candidate.changes[0]).toMatchObject({
      operation: 'REVISE', units: value('13.5', 'fund_units', 6), reported: { unrealized_pl: value('-89.5') } })
    expect((preview[1]?.body as { candidate: ManualCandidate }).candidate.changes[0]).not.toHaveProperty('total_cost')
    expect(JSON.stringify((preview[1]?.body as { candidate: ManualCandidate }).candidate)).not.toContain('reportedProfit')
  })
  it('shows only the bond top-up trade inputs and previews accumulated confirmed facts', async () => {
    const { wrapper, client } = drawer('bond', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    expect(wrapper.findAll('.manual-draft-card input[aria-label]').map(item => item.attributes('aria-label'))).toEqual([
      '本次买入结算日', '本次加仓份额（份，每份面值100元）', '交易总价（元）', '交易单价（元/每百元面额）',
    ])
    await wrapper.get('input[aria-label="本次买入结算日"]').setValue('2026-10-10')
    await wrapper.get('input[aria-label="本次加仓份额（份，每份面值100元）"]').setValue('1.5')
    await wrapper.get('input[aria-label="交易总价（元）"]').setValue('150.23')
    await wrapper.get('input[aria-label="交易单价（元/每百元面额）"]').setValue('100.1234')
    expect(wrapper.get('[data-derived-cost]').text()).toContain('1384.79')
    expect(wrapper.get('[data-derived-cost]').text()).toContain('1400')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    const preview = client.request.mock.calls.find(([path]) => path.endsWith('/preview/'))!
    const candidate = (preview[1]?.body as { candidate: ManualCandidate }).candidate
    expect(candidate.changes[0]).toMatchObject({ operation: 'REVISE', quantity: {
      basis: 'UNITS_CONVERSION', face_amount: value('1400'), original_units: value('14', 'bond_units', 6),
      face_value_per_unit: value('100'), unit_source: { kind: 'USER_MANUAL' } }, total_cost: value('1384.79') })
    expect(JSON.stringify(candidate)).not.toContain('tradeTotal')
    expect(JSON.stringify(candidate)).not.toContain('unitPrice')
  })
  it('shows the selected existing DCA plan as a revision draft', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      const result = await original(path, options)
      if (path.includes('/context/')) Object.assign(result.data, {
        base_revisions: { [id]: { holding_revision: id, dca_revision: id } },
        dca_plans: [{ holding_id: id, revision_id: id, amount: value('175'),
          frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-09-01' }],
      })
      return result
    })
    const wrapper = mount(ManualConfirmationDrawer, { props: { modelValue: true, module: 'gold', period: '2026-10', asOf: '2026-10-12',
      transport: client as ManualTransport, initialAction: { kind: 'dca-edit', holdingId: id } },
      attachTo: document.body, global: { stubs: { teleport: true, transition: false } } })
    wrappers.push(wrapper)
    await flushPromises()
    expect((wrapper.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('175')
    expect(wrapper.find('select[aria-label="基金来源"]').exists()).toBe(false)
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toContain('修改定投')
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('编辑事实')
    expect(wrapper.find('input[aria-label="已持有份额（份）"]').exists()).toBe(false)
  })
  it('does not turn a missing DCA plan into an add action when edit was requested', async () => {
    const { wrapper } = drawer('gold', { kind: 'dca-edit', holdingId: id })
    await flushPromises()
    expect(wrapper.text()).toContain('所选记录已变化')
    expect(wrapper.find('input[aria-label="当前定投金额（元）"]').exists()).toBe(false)
    expect(button(wrapper, '预览变更').attributes('disabled')).toBeDefined()
  })
  it('keeps unfinished add and edit drafts separate', async () => {
    const first = drawer('gold', { kind: 'holding-add' }).wrapper
    await flushPromises()
    await first.get('input[aria-label="基金代码"]').setValue('NEW001')
    first.unmount()
    const second = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    expect(second.findAll('.manual-draft-card')).toHaveLength(1)
    expect(second.get('[role="dialog"]').attributes('aria-label')).toContain('校对持仓')
    expect(second.text()).not.toContain('NEW001')
    expect(second.text()).not.toContain('继续当前操作')
    second.unmount()
    const reopened = drawer('gold', { kind: 'holding-add' }).wrapper
    await flushPromises()
    expect((reopened.get('input[aria-label="基金代码"]').element as HTMLInputElement).value).toBe('NEW001')
  })
  it('does not overwrite an unfinished revision when reopening the same holding action', async () => {
    const first = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    await first.get('input[aria-label="已持有份额（份）"]').setValue('19.75')
    first.unmount()
    const second = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    expect((second.get('input[aria-label="已持有份额（份）"]').element as HTMLInputElement).value).toBe('19.75')
  })
  it('does not overwrite an unfinished revision when reopening the same DCA action', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      const result = await original(path, options)
      if (path.includes('/context/')) Object.assign(result.data, {
        base_revisions: { [id]: { holding_revision: id, dca_revision: id } },
        dca_plans: [{ holding_id: id, revision_id: id, amount: value('175'),
          frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-09-01' }],
      })
      return result
    })
    const action = { kind: 'dca-edit', holdingId: id } as const
    const first = drawer('gold', action, client).wrapper
    await flushPromises()
    await first.get('input[aria-label="当前定投金额（元）"]').setValue('195')
    first.unmount()
    const second = drawer('gold', action, client).wrapper
    await flushPromises()
    expect((second.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('195')
  })
  it('restores the same unfinished DCA add draft without creating another plan', async () => {
    const client = transport('gold', true)
    const first = drawer('gold', { kind: 'dca-add' }, client).wrapper
    await flushPromises()
    await first.get('input[aria-label="当前定投金额（元）"]').setValue('250')
    first.unmount()
    const second = drawer('gold', { kind: 'dca-add' }, client).wrapper
    await flushPromises()
    expect(second.findAll('.manual-draft-card')).toHaveLength(1)
    expect((second.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('250')
  })
  it('switches the holding for a single DCA add draft while keeping typed values', async () => {
    const { wrapper } = drawer('gold', { kind: 'dca-add' }, transport('gold', true))
    await flushPromises()
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('250')
    await wrapper.get('select[aria-label="基金来源"]').setValue(otherId)
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect((wrapper.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('250')
  })
  it('invalidates a DCA preview when the selected holding changes', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'dca-add' }, transport('gold', true))
    await flushPromises()
    await wrapper.get('select[aria-label="基金来源"]').setValue(id)
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('250')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    expect(wrapper.find('.manual-preview').exists()).toBe(true)
    await wrapper.get('select[aria-label="基金来源"]').setValue(otherId)
    expect(wrapper.find('.manual-preview').exists()).toBe(false)
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    const previews = client.request.mock.calls.filter(([path]) => path.endsWith('/preview/'))
    expect((previews.at(-1)?.[1]?.body as { candidate: ManualCandidate }).candidate.dca_changes[0]?.holding_id).toBe(otherId)
  })
  it('requires a fresh holding choice if a restored DCA add target now has a plan', async () => {
    const client = transport('gold', true), original = client.request.getMockImplementation()!
    const first = drawer('gold', { kind: 'dca-add' }, client).wrapper
    await flushPromises()
    await first.get('select[aria-label="基金来源"]').setValue(id)
    await first.get('input[aria-label="当前定投金额（元）"]').setValue('250')
    first.unmount()
    client.request.mockImplementation(async (path, options) => {
      const result = await original(path, options)
      if (path.includes('/context/')) Object.assign(result.data, {
        data_generation: 4,
        base_revisions: { [id]: { holding_revision: id, dca_revision: id }, [otherId]: { holding_revision: otherId, dca_revision: null } },
        dca_plans: [{ holding_id: id, revision_id: id, amount: value('100'),
          frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-09-01' }],
      })
      return result
    })
    const second = drawer('gold', { kind: 'dca-add' }, client).wrapper
    await flushPromises()
    expect(second.text()).toContain('最新事实已变化')
    await button(second, '保留草稿值，采用最新事实基线重新预览').trigger('click')
    await flushPromises()
    const chooser = second.get('select[aria-label="基金来源"]')
    expect((chooser.element as HTMLSelectElement).value).toBe('')
    expect(button(second, '预览变更').attributes('disabled')).toBeDefined()
    expect(second.text()).toContain('请重新选择基金')
    await chooser.setValue(otherId)
    expect((second.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('250')
    expect(button(second, '预览变更').attributes('disabled')).toBeUndefined()
  })
  it('blocks a different action while the same module and month has an unknown save', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      if (path.endsWith('/commit/')) throw new Error('network outcome unknown')
      return original(path, options)
    })
    const first = drawer('gold', { kind: 'holding-edit', holdingId: id }, client).wrapper
    await flushPromises()
    await first.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await first.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await button(first, '预览变更').trigger('click'); await flushPromises()
    await button(first, '确认保存').trigger('click'); await flushPromises()
    await button(first, '我已核对，确认此修改').trigger('click'); await flushPromises()
    expect(first.text()).toContain('保存结果尚未确认')
    expect(first.text()).toContain('查询保存结果')
    first.unmount()
    const second = drawer('gold', { kind: 'holding-add' }, client).wrapper
    await flushPromises()
    expect(second.text()).toContain('另有保存结果未确认')
    expect(second.findAll('.manual-draft-card')).toHaveLength(0)
    expect(button(second, '预览变更').attributes('disabled')).toBeDefined()
    const pendingKey = [...draftMemory.keys()].find(key => key.includes('holding-edit:'))!
    draftMemory.delete(pendingKey)
    await button(second, '重新读取当前操作').trigger('click')
    await flushPromises()
    expect(second.findAll('.manual-draft-card')).toHaveLength(1)
    expect(button(second, '预览变更').attributes('disabled')).toBeUndefined()
  })
  it('can reopen an unknown archive from a blocked holding action after the holding disappears', async () => {
    const client = transport('gold'), original = client.request.getMockImplementation()!
    let archiveSaved = false
    client.request.mockImplementation(async (path, options) => {
      if (path.includes('/archive/commit/')) { archiveSaved = true; throw new Error('response lost') }
      const result = await original(path, options)
      if (path.includes('/archive/preview/')) (result.data as { high_impact: Array<{ holding_id: string; reason: string }> }).high_impact =
        [{ holding_id: id, reason: 'ARCHIVE' }]
      if (path.includes('/context/') && archiveSaved) {
        const context = result.data as ManualContext
        context.data_generation = 4
        context.holdings![0]!.archived = true
        context.last_confirmation = { id, module: 'gold', period: '2026-10', as_of_date: '2026-10-12',
          confirmed_at: '2026-10-12T08:00:00Z', preview_id: '22222222-2222-4222-8222-222222222222',
          content_hash: 'a'.repeat(64), published_generation: 4 }
      }
      return result
    })
    const controls = mount(ManualControls, { props: { module: 'gold', transport: client as ManualTransport },
      attachTo: document.body, global: { stubs: { teleport: true, transition: false } } })
    wrappers.push(controls)
    await controls.get('input[aria-label="确认月份"]').setValue('2026-10')
    await controls.get('input[aria-label="事实日期"]').setValue('2026-10-12')
    const actions = controls.vm as unknown as { archive: (id: string) => void; addHolding: () => void }
    actions.archive(id); await flushPromises()
    await button(controls, '预览变更').trigger('click'); await flushPromises()
    await button(controls, '确认保存').trigger('click'); await flushPromises()
    expect(controls.text()).toContain('我已核对，确认此修改')
    await button(controls, '我已核对，确认此修改').trigger('click'); await flushPromises()
    expect(controls.text()).toContain('保存结果尚未确认')
    await controls.get('.asset-form-backdrop:has(.open)').trigger('click'); await flushPromises()
    expect(controls.findComponent(ManualConfirmationDrawer).props('modelValue')).toBe(false)
    actions.addHolding(); await flushPromises()
    expect(controls.text()).toContain('另有保存结果未确认')
    await button(controls, '返回归档操作查询结果').trigger('click'); await flushPromises()
    expect(controls.get('[role="dialog"]').attributes('aria-label')).toContain('删除已清仓持仓')
    await button(controls, '查询保存结果，再使用相同操作重试').trigger('click'); await flushPromises()
    expect(controls.text()).toContain('人工确认已保存')
    expect([...draftMemory.values()].some(value => (value as { pending?: unknown }).pending)).toBe(false)
  })
  it('previews only the selected holding revision before asking for high-impact confirmation', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-edit', holdingId: id }, transport('gold', true))
    await flushPromises()
    expect(wrapper.findAll('button').some(item => item.text() === '确认保存')).toBe(false)
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('13.5')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    expect(wrapper.get('.manual-preview').text()).toContain('TEST030')
    expect(wrapper.get('.manual-preview').text()).not.toContain('TEST031')
    expect(wrapper.findAll('button').some(item => item.text() === '确认保存')).toBe(true)
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('shows independent dates and copies carry only into an unsaved draft', async () => {
    const { wrapper, client } = drawer()
    await flushPromises()
    expect(wrapper.text()).toContain('2026-09-30')
    expect((wrapper.get('input[type="date"]').element as HTMLInputElement).value).toBe('2026-10-12')
    await button(wrapper, '沿用为草稿').trigger('click')
    expect(wrapper.text()).toContain('未保存')
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })
  it('shows full old/new before a separate high-impact dialog, with no first-click commit', async () => {
    const { wrapper, client } = drawer()
    await flushPromises(); await button(wrapper, '编辑事实').trigger('click')
    await wrapper.get('input[aria-label="已持有份额（份）"]').setValue('13.5')
    await wrapper.get('input[aria-label="当前市值（元）"]').setValue('1234.56')
    await wrapper.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('12.5 份'); expect(wrapper.text()).toContain('13.5 份')
    await button(wrapper, '确认保存').trigger('click'); await flushPromises()
    expect(wrapper.findComponent(HighImpactDialog).exists()).toBe(true)
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(0)
    await button(wrapper, '我已核对，确认此修改').trigger('click'); await flushPromises()
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/commit/'))).toHaveLength(1)
    expect(wrapper.text()).toContain('人工确认已保存')
    expect(wrapper.text()).not.toContain('未保存草稿')
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.text()).toContain('上次确认：2026-10-12T08:00:00Z')
  })
  it('never infers a bond CNY100 face unit or offers bond DCA', async () => {
    const { wrapper } = drawer('bond')
    await flushPromises(); await button(wrapper, '编辑事实').trigger('click')
    expect(wrapper.text()).toContain('债券面额（元）')
    expect(wrapper.findAll('button').some(item => item.text() === '编辑定投计划')).toBe(false)
    const basis = wrapper.get('select[aria-label="债券余额计量方式"]')
    await basis.setValue('UNITS_CONVERSION')
    expect((wrapper.get('input[aria-label="每份面值（元）"]').element as HTMLInputElement).value).toBe('')
    expect((wrapper.get('input[aria-label="债券原始份数（份）"]').element as HTMLInputElement).value).toBe('')
  })
  it('keeps Pending physically cash with explicit purpose and no archive/DCA action', async () => {
    const { wrapper } = drawer('cash')
    await flushPromises(); await button(wrapper, '编辑事实').trigger('click')
    expect(wrapper.text()).toContain('待配置资金仍计入现金')
    expect(wrapper.find('select[aria-label="计划用途"]').exists()).toBe(true)
    expect(wrapper.findAll('button').some(item => ['归档', '编辑定投计划'].includes(item.text()))).toBe(false)
    expect(wrapper.text()).not.toContain('卖出')
  })
  it('edits only the selected cash entry and carries its purpose into investment cash', async () => {
    const { wrapper } = drawer('cash', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toBe('现金 · 修改待分配现金（旧记录）')
    expect(wrapper.get('[role="dialog"]').classes()).toContain('asset-form-modal')
    expect(wrapper.find('input[aria-label="账户 / 存放"]').exists()).toBe(true)
    expect(wrapper.find('input[aria-label="现金金额（元）"]').exists()).toBe(true)
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    await wrapper.get('select[aria-label="计划用途"]').setValue('bond')
    await wrapper.get('select[aria-label="业务类型"]').setValue('INVESTMENT')
    expect(wrapper.find('select[aria-label="计划用途"]').exists()).toBe(false)
    expect((wrapper.get('input[aria-label="计划用途"]').element as HTMLInputElement).value).toBe('债券')
    expect(wrapper.text()).not.toContain('上月（')
  })
  it.each([
    ['EMERGENCY', '现金余额（旧记录）'],
    ['INVESTMENT', '现金余额'],
    ['PENDING_ALLOCATION', '待分配现金（旧记录）'],
    ['FIXED_EXPENSE', '固定支出'],
  ] as const)('names the %s cash entry in the edit drawer title', async (kind, label) => {
    const client = transport('cash'), request = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      const result = await request(path, options)
      if (path.includes('/context/')) (result as { data: ManualContext }).data.cash_positions![0]!.cash_kind = kind
      return result
    })
    const { wrapper } = drawer('cash', { kind: 'holding-edit', holdingId: id }, client)
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toBe(`现金 · 修改${label}`)
  })
  it('reopens the original cash period after a pending add crosses into a new month', async () => {
    draftMemory.set('manual:cash:2000-01:holding-add:new', { pending: true })
    const controls = mount(ManualControls, {
      props: { module: 'cash', contextual: true, transport: transport('cash') as ManualTransport },
      global: { stubs: { ManualConfirmationDrawer: true } },
    })
    wrappers.push(controls)
    const drawer = controls.findComponent(ManualConfirmationDrawer)
    const actions = controls.vm as unknown as { addHolding: () => void }
    actions.addHolding()
    await flushPromises()
    expect(drawer.props('period')).toBe('2000-01')
    expect(drawer.props('asOf')).toBe('2000-01-01')
  })
  it('adds an independent cash entry without choosing an existing category slot', async () => {
    const { wrapper } = drawer('cash', { kind: 'holding-add' })
    await flushPromises()
    expect(wrapper.get('[role="dialog"]').attributes('aria-label')).toBe('添加现金账户')
    expect(wrapper.find('[role="dialog"] :is(h2,h3,legend)').exists()).toBe(false)
    expect(wrapper.find('select[aria-label="业务类型"]').exists()).toBe(false)
    expect(wrapper.find('input[type="month"]').exists()).toBe(false)
    expect(wrapper.find('input[type="date"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('余额日期')
    expect(wrapper.text()).toContain('账户名称')
    expect(wrapper.text()).toContain('账户余额（元）')
    expect(wrapper.findAll('.manual-draft-card')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('新增待分配现金')
    expect(wrapper.text()).not.toContain('应急现金')
    expect(wrapper.text()).not.toContain('上月（')
  })
  it('edits a fixed expense as a monthly flow with a free-text purpose', async () => {
    const { wrapper } = drawer('cash', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    await wrapper.get('select[aria-label="业务类型"]').setValue('FIXED_EXPENSE')
    expect(wrapper.find('input[aria-label="每月固定支出（元）"]').exists()).toBe(true)
    await wrapper.get('input[aria-label="计划用途"]').setValue('房租')
    expect(wrapper.text()).toContain('不计入现金余额和总资产')
  })
  it('compares a DCA-only conflict against latest plan while preserving the typed draft', async () => {
    const { wrapper, client } = drawer()
    const originalRequest = client.request.getMockImplementation()!
    let latest = false
    client.request.mockImplementation(async (path, options) => {
      if (path.endsWith('/commit/')) { latest = true; throw new ApiError(409, 'STALE_REVISION') }
      const result = await originalRequest(path, options)
      if (path.includes('/context/')) Object.assign(result.data, { base_revisions: { [id]: { holding_revision: id, dca_revision: id } },
        dca_plans: [{ holding_id: id, revision_id: id,
        amount: value(latest ? '250' : '100'), frequency: { schema_version: 1, kind: 'MONTHLY' },
        active: true, effective_date: '2026-09-01' }] })
      return result
    })
    await wrapper.setProps({ modelValue: false }); await wrapper.setProps({ modelValue: true }); await flushPromises()
    await button(wrapper, '编辑定投计划').trigger('click')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('175.00')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    await button(wrapper, '确认保存').trigger('click'); await flushPromises()
    const comparison = wrapper.get('.manual-conflict')
    expect(comparison.text()).toContain('250 元')
    expect(comparison.text()).toContain('175.00 元')
    expect((wrapper.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('175.00')
  })
  it('identifies the holding for each selected DCA plan and its old/new summary', async () => {
    const { wrapper, client } = drawer()
    const originalRequest = client.request.getMockImplementation()!
    client.request.mockImplementation(async (path, options) => {
      const result = await originalRequest(path, options)
      if (path.endsWith('/preview/')) Object.assign(result.data, { change_summary: { holdings: [], dca_plans: [
        { holding_id: id, operation: 'CREATE', old: null, new: { amount: value('175'), frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-10-12', purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0' } } },
      ] } })
      return result
    })
    await flushPromises(); await button(wrapper, '编辑定投计划').trigger('click')
    expect(wrapper.get('.manual-draft-card h3').text()).toContain('TEST030')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('175.00')
    await button(wrapper, '预览变更').trigger('click'); await flushPromises()
    expect(wrapper.get('.manual-preview caption').text()).toContain('TEST030')
  })
})
