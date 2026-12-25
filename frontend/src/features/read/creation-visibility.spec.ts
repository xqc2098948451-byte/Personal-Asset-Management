import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import BondsView from '../../views/BondsView.vue'
import CashView from '../../views/CashView.vue'
import ManualControls from './ManualControls.vue'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { fixturePreview } from '../manual/manual-fixtures'
import type { ManualContext, ManualTransport, PreviewRequest } from '../manual/types'
import { chinaToday } from './format'

const stubs = { ManualConfirmationDrawer: true, ChartPanel: true,
  FundPool: true, GoldFundPool: true, BondQuotesPanel: true, BondPortfolioTrial: true }
const receipt = { id: '11111111-1111-4111-8111-111111111111', module: 'equity', period: '2026-11',
  as_of_date: '2026-11-09', published_generation: 12, description: '添加持仓 · TESTENTRY' } as const
afterEach(() => { api.state.sessionEpoch++; api.state.authenticated = null })

describe('fact entry is independent of a captured valuation', () => {
  for (const [view, endpoint, text] of [[EquityView, 'equity', '添加持仓'], [GoldView, 'gold', '添加持仓'],
    [BondsView, 'bonds', '添加持仓'], [CashView, 'cash', '添加账户']] as const) {
    it(`${endpoint} retains its add entry while the current assessment is unavailable`, async () => {
      const w = mount(view, { props: { transport: fixtureTransport({ [`/api/v1/${endpoint}/`]: new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE') }) }, global: { stubs } })
      await flushPromises()
      const button = w.findAll('button').find(button => button.text().includes(text))
      expect(button, `${endpoint} add entry`).toBeDefined()
      await button!.trigger('click')
      expect(w.getComponent(ManualConfirmationDrawer).props('modelValue')).toBe(true)
      expect(w.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'holding-add' })
      expect(w.findComponent({ name: 'MetricValue' }).exists()).toBe(false)
      w.unmount()
    })
  }
  for (const view of [EquityView, GoldView]) it('retains independent DCA entry before a valuation exists', async () => {
    const transport = { request: async () => { throw new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE') } }
    const w = mount(view, { props: { transport }, global: { stubs } })
    await flushPromises(); await w.get('[role="tab"][data-tab="dca"]').trigger('click')
    await w.findAll('button').find(button => button.text().includes('添加定投'))!.trigger('click')
    expect(w.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'dca-add' })
    w.unmount()
  })
  it.each([new Error('offline'), new ApiError(403, 'OWNER_REQUIRED')])('does not describe a read failure as a first empty portfolio', async error => {
    const w = mount(EquityView, { props: { transport: { request: async () => { throw error } } }, global: { stubs } })
    await flushPromises()
    expect(w.get('[role="alert"]').text()).toMatch(/网络|权限/)
    expect(w.text()).not.toMatch(/暂无持仓|尚无持仓|首次录入|尚无估值/)
    w.unmount()
  })
})

describe('formal write receipts remain visible until a captured run includes them', () => {
  function controls() { return mount(ManualControls, { props: { module: 'equity', contextual: true,
    transport: fixtureTransport(), assessment: { run_id: 'old-capture', data_generation: 10 } }, global: { stubs } }) }
  it('keeps a concrete receipt after closing and remounting, without adding synthetic holdings', async () => {
    const w = controls()
    w.getComponent(ManualConfirmationDrawer).vm.$emit('recorded', receipt); await flushPromises()
    expect(w.get('[data-pending-receipt]').text()).toContain('TESTENTRY')
    expect(w.get('[data-pending-receipt]').text()).toContain('已录入，待估值更新')
    expect(w.get('[data-pending-receipt]').text()).toContain(receipt.id)
    w.unmount()
    const next = controls(); await flushPromises()
    expect(next.find('[data-pending-receipt]').exists()).toBe(true)
    await next.setProps({ assessment: { run_id: 'still-old', data_generation: 11 } })
    expect(next.find('[data-pending-receipt]').exists()).toBe(true)
    await next.setProps({ assessment: { run_id: 'new-capture', data_generation: 12 } })
    expect(next.find('[data-pending-receipt]').exists()).toBe(false)
    next.unmount()
  })
  it('does not carry receipts into another login session', async () => {
    const w = controls(); w.getComponent(ManualConfirmationDrawer).vm.$emit('recorded', receipt); await flushPromises()
    expect(w.find('[data-pending-receipt]').exists()).toBe(true)
    api.state.sessionEpoch++; await flushPromises()
    expect(w.find('[data-pending-receipt]').exists()).toBe(false)
    w.getComponent(ManualConfirmationDrawer).vm.$emit('recorded', receipt); await flushPromises()
    expect(w.find('[data-pending-receipt]').exists()).toBe(false)
    w.unmount()
  })
  it('shows the accepted receipt after a real empty-context add and commit while valuation stays unavailable', async () => {
    const today = chinaToday(), period = today.slice(0, 7)
    const context: ManualContext = { schema_version: 1, module: 'equity', period, data_generation: 11,
      holdings: [], dca_plans: [], base_revisions: {}, last_confirmation: null,
      previous_period: period, previous_period_facts: [], carry_forward_candidates: [] }
    let preview: PreviewRequest | undefined
    const transport: ManualTransport = { async request<T>(path: string, options?: { body?: unknown }): Promise<T> {
      if (path.includes('/context/')) return { data: context } as T
      if (path.endsWith('/preview/')) {
        preview = options!.body as PreviewRequest
        return { data: { ...preview, ...fixturePreview(preview.candidate, context), preview_id: receipt.id,
          content_hash: 'a'.repeat(64), preview_binding: 'synthetic-only', expires_at: Math.floor(Date.now() / 1000) + 600,
          high_impact: [], challenge: null } } as T
      }
      if (path.endsWith('/commit/')) return { data: { ...receipt, period, as_of_date: today,
        confirmed_at: new Date().toISOString(), preview_id: receipt.id, content_hash: 'a'.repeat(64) } } as T
      throw new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE')
    } }
    const w = mount(EquityView, { props: { transport }, attachTo: document.body,
      global: { stubs: { ...stubs, ManualConfirmationDrawer: false, teleport: true, transition: false } } })
    await flushPromises()
    await w.get('button[aria-label="添加持仓"]').trigger('click'); await flushPromises()
    await vi.dynamicImportSettled()
    await w.get('input[aria-label="基金代码"]').setValue('TESTENTRY')
    await w.get('select[aria-label="基金类别"]').setValue('sp500')
    await w.get('input[aria-label="已持有份额（份）"]').setValue('10')
    await w.get('input[aria-label="当前市值（元）"]').setValue('100')
    await w.get('input[aria-label="浮动盈亏（元，可为负）"]').setValue('0')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(preview?.candidate.changes).toHaveLength(1)
    await w.findAll('button').find(button => button.text() === '确认保存')!.trigger('click'); await flushPromises()
    w.getComponent(ManualConfirmationDrawer).vm.$emit('update:modelValue', false); await flushPromises()
    expect(w.get('[data-pending-receipt]').text()).toContain('TESTENTRY')
    expect(w.get('[data-pending-receipt]').text()).toContain('已录入，待估值更新')
    expect(w.findComponent({ name: 'MetricValue' }).exists()).toBe(false)
    w.unmount()
  })
})
