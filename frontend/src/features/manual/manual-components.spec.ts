import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ManualConfirmationDrawer from './ManualConfirmationDrawer.vue'
import HighImpactDialog from './HighImpactDialog.vue'
import { draftMemory } from '../../api/client'
import { ApiError } from '../../api/client'
import { fixturePreview } from './manual-fixtures'
import type { ManualAction, ManualCandidate, ManualContext, ManualTransport } from './types'

const id = '11111111-1111-4111-8111-111111111111'
const otherId = '33333333-3333-4333-8333-333333333333'
const value = (text: string, unit = 'CNY', scale = 2) => ({ value: text, unit, scale })
function transport(module = 'gold', extraHolding = false) {
  let current: ManualContext
  const request = vi.fn(async (path: string, options?: { body?: unknown }) => {
    if (path.includes('/context/')) {
      const response = { data: { schema_version: 1, module, period: '2026-10', data_generation: 3,
      base_revisions: { [id]: module === 'cash' ? { cash_revision: id } : { holding_revision: id, dca_revision: null } },
      last_confirmation: { id, module, period: '2026-09', as_of_date: '2026-09-30', confirmed_at: '2026-10-01T08:00:00Z',
        preview_id: id, content_hash: 'a'.repeat(64), published_generation: 3 },
      previous_period: '2026-09', previous_period_facts: [], carry_forward_candidates: [{ holding_id: id, position_id: id, confirmation_id: id, draft_only: true, include_dca_available: false }],
      holdings: [{ holding_id: id, revision_id: id, confirmation_id: id, as_of_date: '2026-09-30', fund_code: 'TEST030',
        bond_code: 'BOND030', module, archived: false, bucket: null, units: value('12.5', 'fund_units', 6), total_cost: value('1234.56'),
        in_transit: { kind: 'NONE' }, conflict_status: 'CLEAR', quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: value('1250') } }],
      dca_plans: [], cash_positions: module === 'cash' ? [{ position_id: id, revision_id: id, confirmation_id: id,
        as_of_date: '2026-09-30', module, cash_kind: 'PENDING_ALLOCATION', currency: 'CNY', amount: value('75.01'), intended_asset: null }] : undefined } }
      current = response.data as unknown as ManualContext
      if (extraHolding) {
        current.holdings!.push({ ...current.holdings![0]!, holding_id: otherId, revision_id: otherId, fund_code: 'TEST031' })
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
function drawer(module: 'gold' | 'bond' | 'cash' = 'gold', initialAction?: ManualAction, client = transport(module)) {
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
beforeEach(() => draftMemory.clear())
afterEach(() => { wrappers.splice(0).forEach(wrapper => wrapper.unmount()); document.body.innerHTML = '' })
describe('shared manual drawer interactions', () => {
  it('opens a new holding draft from the contextual add action without saving', async () => {
    const { wrapper, client } = drawer('gold', { kind: 'holding-add' })
    await flushPromises()
    expect(wrapper.text()).toContain('未保存草稿 · 新增')
    expect(wrapper.find('input[aria-label="基金代码"]').exists()).toBe(true)
    expect(client.request.mock.calls.filter(([path]) => path.endsWith('/preview/') || path.endsWith('/commit/'))).toHaveLength(0)
  })
  it('opens the selected holding revision with its old fact already selected', async () => {
    const { wrapper } = drawer('gold', { kind: 'holding-edit', holdingId: id })
    await flushPromises()
    expect(wrapper.text()).toContain('未保存草稿 · 修订')
    expect((wrapper.get('input[aria-label="已持有份额（份）"]').element as HTMLInputElement).value).toBe('12.5')
  })
  it('chooses a holding without a plan before adding its DCA draft', async () => {
    const { wrapper } = drawer('gold', { kind: 'dca-add' })
    await flushPromises()
    expect(wrapper.get('select[aria-label="选择持仓基金"]').findAll('option')).toHaveLength(1)
    await button(wrapper, '填写定投计划').trigger('click')
    expect(wrapper.text()).toContain('当前定投计划 · 未保存')
    expect(wrapper.find('input[aria-label="当前定投金额（元）"]').exists()).toBe(true)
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
    expect(wrapper.find('select[aria-label="选择持仓基金"]').exists()).toBe(false)
  })
  it('preserves an unfinished add draft before explicitly including a selected edit', async () => {
    const first = drawer('gold', { kind: 'holding-add' }).wrapper
    await flushPromises()
    expect(first.text()).toContain('未保存草稿 · 新增')
    first.unmount()
    const second = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    expect(second.text()).toContain('已有未保存草稿')
    expect(second.findAll('.manual-draft-card')).toHaveLength(1)
    await button(second, '继续当前操作').trigger('click')
    expect(second.findAll('.manual-draft-card')).toHaveLength(2)
    expect(second.text()).toContain('未保存草稿 · 修订')
  })
  it('does not overwrite an unfinished revision when reopening the same holding action', async () => {
    const first = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    await first.get('input[aria-label="已持有份额（份）"]').setValue('19.75')
    first.unmount()
    const second = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    expect((second.get('input[aria-label="已持有份额（份）"]').element as HTMLInputElement).value).toBe('19.75')
    if (second.text().includes('继续当前操作')) await button(second, '继续当前操作').trigger('click')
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
    if (second.text().includes('继续当前操作')) await button(second, '继续当前操作').trigger('click')
    expect((second.get('input[aria-label="当前定投金额（元）"]').element as HTMLInputElement).value).toBe('195')
  })
  it('keeps the add-DCA chooser available alongside an unfinished different DCA draft', async () => {
    const client = transport('gold', true)
    const first = drawer('gold', { kind: 'dca-add' }, client).wrapper
    await flushPromises()
    await button(first, '填写定投计划').trigger('click')
    first.unmount()
    const second = drawer('gold', { kind: 'dca-add' }, client).wrapper
    await flushPromises()
    const chooser = second.get('select[aria-label="选择持仓基金"]')
    expect(chooser.findAll('option')).toHaveLength(1)
    expect((chooser.element as HTMLSelectElement).value).toBe(otherId)
    await button(second, '填写定投计划').trigger('click')
    expect(second.findAll('.manual-draft-card').filter(row => row.text().includes('当前定投计划'))).toHaveLength(2)
  })
  it('advances the DCA chooser without replacing the plan just drafted in the same drawer', async () => {
    const { wrapper } = drawer('gold', { kind: 'dca-add' }, transport('gold', true))
    await flushPromises()
    await button(wrapper, '填写定投计划').trigger('click')
    await wrapper.get('input[aria-label="当前定投金额（元）"]').setValue('250')
    await flushPromises()
    expect((wrapper.get('select[aria-label="选择持仓基金"]').element as HTMLSelectElement).value).toBe(otherId)
    await button(wrapper, '填写定投计划').trigger('click')
    expect(wrapper.findAll('.manual-draft-card').filter(row => row.text().includes('当前定投计划'))).toHaveLength(2)
    expect((wrapper.findAll('input[aria-label="当前定投金额（元）"]')[0]!.element as HTMLInputElement).value).toBe('250')
  })
  it('hides the pending action button while a draft preview is active', async () => {
    const first = drawer('gold', { kind: 'holding-edit', holdingId: id }).wrapper
    await flushPromises()
    first.unmount()
    const second = drawer('gold', { kind: 'holding-add' }).wrapper
    await flushPromises()
    expect(second.text()).toContain('继续当前操作')
    await button(second, '预览变更').trigger('click'); await flushPromises()
    expect(second.text()).not.toContain('继续当前操作')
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
        { holding_id: id, operation: 'CREATE', old: null, new: { amount: value('175'), frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-10-12' } },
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
