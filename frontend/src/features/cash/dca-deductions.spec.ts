import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, draftMemory } from '../../api/client'
import CashView from '../../views/CashView.vue'
import { clone, wire } from '../../../tests/fixtures/read'
import CashCutoffNotice from '../manual/CashCutoffNotice.vue'
import { ManualSession } from '../manual/state'
import type { ManualTransport } from '../manual/types'
import CashflowForm from './CashflowForm.vue'

const planId = '11111111-1111-4111-8111-111111111111'
const secondPlanId = '11111111-1111-4111-8111-111111111112'
const accountId = '22222222-2222-4222-8222-222222222222'
const path = '/api/v1/cash/dca-deductions/'
const bindingPath = '/api/v1/cash/dca-bindings/'
const envelope = { schema_version: 'dca-deductions-v1', request_id: 'synthetic-dca', data_generation: 7 }
const statuses = ['PENDING_NAV', 'CONFIRMED', 'REVERSED', 'SKIPPED'] as const
const baseRecords = statuses.map((status, index) => ({
  id: '33333333-3333-4333-8333-33333333333' + index,
  plan_id: planId, fund_code: 'TEST001', cash_position_id: accountId, cash_account_name: '合成现金账户',
  deduction_date: '2026-11-25', amount_minor: '12345', status,
  skip_reason: status === 'SKIPPED' ? 'DCA_PURCHASE_SUSPENDED' : null,
  expected_confirmation_date: status === 'PENDING_NAV' ? '2026-11-27' : null,
  confirmation_nav_date: status === 'CONFIRMED' ? '2026-11-26' : null,
  confirmed_units_micro: status === 'CONFIRMED' ? '12003450' : null,
  net_amount_minor: status === 'CONFIRMED' ? '12300' : null, fee_minor: status === 'CONFIRMED' ? '45' : null,
  created_at: '2026-11-25T09:00:00Z', reversed_at: status === 'REVERSED' ? '2026-11-26T03:00:00Z' : null,
  reversible: status === 'PENDING_NAV' || status === 'CONFIRMED',
}))

function ledger(rejectPlan?: string) {
  const bindings = new Map<string, string | null>([[planId, null], [secondPlanId, null]])
  const records = baseRecords.map(row => ({ ...row }))
  const request = vi.fn(async (url: string, options?: { method?: string; body?: unknown }) => {
    if (url === path) return { ...envelope, data: {
      plans: [...bindings].map(([plan_id, cash_position_id], index) => ({
        plan_id, fund_code: index === 0 ? 'TEST001' : 'TEST002', frequency_kind: 'WORKDAY', amount_minor: '12345', cash_position_id,
      })),
      cash_accounts: [{ id: accountId, name: '合成现金账户', cash_kind: 'INVESTMENT' }], records,
    } }
    if (url === bindingPath) {
      const body = options?.body as { plan_id: string; cash_position_id: string | null }
      if (body.plan_id === rejectPlan) throw new ApiError(409, 'DCA_CASH_ACCOUNT_UNAVAILABLE')
      bindings.set(body.plan_id, body.cash_position_id)
      return { ...envelope, data: body }
    }
    const row = records.find(row => url === path + row.id + '/reverse/')
    if (!row) throw new Error('Unexpected path ' + url)
    Object.assign(row, { status: 'REVERSED', expected_confirmation_date: null, reversed_at: '2026-11-27T03:00:00Z', reversible: false })
    return { ...envelope, data: row }
  })
  return { request, transport: { request } as ManualTransport }
}

const planSelect = 'select[aria-label="TEST001扣款现金账户"]'
const secondSelect = 'select[aria-label="TEST002扣款现金账户"]'
const batchSave = 'button[data-save-bindings]'

afterEach(() => { vi.useRealTimers(); draftMemory.clear() })

describe('自动定投扣款', () => {
  it('applies drafts to both plans, saves them together, and only sends changed plans when unbinding', async () => {
    const { request, transport } = ledger()
    const wrapper = mount(CashflowForm, { props: { transport } })
    await flushPromises()
    expect(request).toHaveBeenNthCalledWith(1, path)
    const select = wrapper.get<HTMLSelectElement>(planSelect)
    const save = wrapper.get(batchSave)
    expect(select.text()).toContain('不自动扣款')
    expect(wrapper.text()).toContain('每个申购开放日')
    expect(save.attributes('disabled')).toBeDefined()
    await wrapper.get('select[aria-label="全部设为"]').setValue(accountId)
    await wrapper.findAll('button').find(button => button.text() === '应用到全部')!.trigger('click')
    expect(select.element.value).toBe(accountId)
    expect(wrapper.get<HTMLSelectElement>(secondSelect).element.value).toBe(accountId)
    expect(request).toHaveBeenCalledTimes(1)
    expect(save.text()).toBe('批量保存（已改 2 项）')
    await save.trigger('click')
    await flushPromises()
    expect(request.mock.calls.filter(([url]) => url === bindingPath)).toEqual([planId, secondPlanId].map(plan_id => [
      bindingPath, { method: 'POST', body: { plan_id, cash_position_id: accountId, expected_cash_position_id: null } },
    ]))
    expect(wrapper.get('[role="status"]').text()).toBe('已保存 2 项扣款账户绑定。')
    expect(request.mock.calls.filter(([url]) => url === path)).toHaveLength(2)
    expect(save.attributes('disabled')).toBeDefined()
    expect(select.element.value).toBe(accountId)
    await select.setValue('')
    await save.trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith(bindingPath, {
      method: 'POST', body: { plan_id: planId, cash_position_id: null, expected_cash_position_id: accountId },
    })
    expect(request.mock.calls.filter(([url]) => url === bindingPath)).toHaveLength(3)
    expect(wrapper.emitted('saved')).toHaveLength(2)
    wrapper.unmount()
  })

  it('displays four status labels and reverses only records marked reversible', async () => {
    const { request, transport } = ledger()
    const wrapper = mount(CashflowForm, { props: { transport } })
    await flushPromises()
    const row = (status: string) => wrapper.get('[data-status="' + status + '"]').element.closest('tr')!
    expect(row('PENDING_NAV').textContent).toContain('待净值确认')
    expect(row('PENDING_NAV').querySelector('small')?.textContent?.trim()).toBe('预计确认 2026-11-27')
    expect(row('PENDING_NAV').querySelector('time[datetime="2026-11-27"]')).not.toBeNull()
    expect(row('CONFIRMED').textContent).toContain('已确认份额')
    expect(row('CONFIRMED').textContent).toContain('12.00345 份 · 净值日 2026-11-26')
    expect(row('REVERSED').textContent).toContain('已撤销')
    expect(row('SKIPPED').textContent).toContain('已跳过')
    expect(row('SKIPPED').textContent).toContain('基金暂停申购')
    expect(row('REVERSED').querySelector('button')).toBeNull()
    expect(row('SKIPPED').querySelector('button')).toBeNull()
    const buttons = wrapper.findAll('button').filter(button => button.text() === '撤销')
    expect(buttons).toHaveLength(2)
    await buttons[0]!.trigger('click')
    expect(wrapper.get('.reverse-confirm').text()).toContain('取消待确认申购')
    await wrapper.findAll('button').find(button => button.text() === '取消')!.trigger('click')
    expect(wrapper.find('.reverse-confirm').exists()).toBe(false)
    await buttons[1]!.trigger('click')
    expect(request).toHaveBeenCalledTimes(1)
    const confirmation = wrapper.get('.reverse-confirm')
    for (const text of ['冲回已确认份额', 'TEST001', '2026-11-25', '123.45', '合成现金账户']) {
      expect(confirmation.text()).toContain(text)
    }
    await confirmation.findAll('button').find(button => button.text() === '确认撤销')!.trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith(path + baseRecords[1]!.id + '/reverse/', {
      method: 'POST', body: { expected_status: 'CONFIRMED' },
    })
    expect(wrapper.findAll('[data-status="REVERSED"]')).toHaveLength(2)
    expect(wrapper.get('[role="status"]').text()).toBe('已撤销扣款。')
    expect(wrapper.emitted('saved')).toHaveLength(1)
    wrapper.unmount()
  })

  it.each([
    ['6000000', '6.00'],
    ['9230000', '9.23'],
    ['8900000', '8.90'],
    ['5995923', '5.995923'],
  ])('displays %s micro-units and distinguishes NAV and confirmation dates', async (micro, units) => {
    const records = [{ ...baseRecords[1]!, confirmed_units_micro: micro, confirmed_date: '2026-11-27' }]
    const request = vi.fn(async () => ({ ...envelope, data: { plans: [], cash_accounts: [], records } }))
    const wrapper = mount(CashflowForm, { props: { transport: { request } as ManualTransport } })
    await flushPromises()
    const subtitle = wrapper.get('.deduction-records tbody small')
    expect(subtitle.text()).toBe(`${units} 份 · 2026-11-26 净值 · 2026-11-27 确认`)
    expect(subtitle.findAll('time').map(time => time.attributes('datetime'))).toEqual(['2026-11-26', '2026-11-27'])
    wrapper.unmount()
  })

  it('pages by deduction day and jumps between dates with pending NAV', async () => {
    const records = baseRecords.map((row, index) => ({ ...row, deduction_date: [
      '2026-12-01', '2026-12-02', '2026-12-02', '2026-11-28',
    ][index]! }))
    records.push({ ...baseRecords[0]!, id: '33333333-3333-4333-8333-333333333334', deduction_date: '2026-09-01' })
    const request = vi.fn(async () => ({ ...envelope, data: { plans: [], cash_accounts: [], records } }))
    const wrapper = mount(CashflowForm, { props: { transport: { request } as ManualTransport } })
    await flushPromises()
    const pager = wrapper.get('nav[aria-label="定投扣款日期分页"]')
    const select = pager.get<HTMLSelectElement>('select[aria-label="扣款日期"]')
    const datesShown = () => wrapper.findAll('.deduction-records tbody tr > td:first-child time').map(time => time.text())
    const button = (text: string) => pager.findAll('button').find(node => node.text() === text)!
    expect(select.findAll('option').map(option => option.text())).toEqual([
      '2026-12-02 · 2 笔', '2026-12-01 · 1 笔 · 待确认', '2026-11-28 · 1 笔', '2026-09-01 · 1 笔 · 待确认',
    ])
    expect(select.element.value).toBe('2026-12-02')
    expect(datesShown()).toEqual(['2026-12-02', '2026-12-02'])
    expect(pager.text()).toContain('第 1 / 4 天')
    expect(button('下一天').attributes('disabled')).toBeDefined()
    await button('上一天').trigger('click')
    expect(datesShown()).toEqual(['2026-12-01'])
    await button('下一天').trigger('click')
    expect(datesShown()).toEqual(['2026-12-02', '2026-12-02'])
    await button('另有 2 笔待净值确认').trigger('click')
    expect(datesShown()).toEqual(['2026-12-01'])
    await button('另有 1 笔待净值确认').trigger('click')
    expect(datesShown()).toEqual(['2026-09-01'])
    expect(button('上一天').attributes('disabled')).toBeDefined()
    await button('另有 1 笔待净值确认').trigger('click')
    expect(datesShown()).toEqual(['2026-12-01'])
    await select.setValue('2026-11-28')
    expect(datesShown()).toEqual(['2026-11-28'])
    wrapper.unmount()
  })

  it('keeps the selected day through refresh and returns to the latest if it disappears', async () => {
    vi.useFakeTimers()
    const records = [{ ...baseRecords[0]!, deduction_date: '2026-12-01' }, { ...baseRecords[1]!, deduction_date: '2026-12-02' }]
    const request = vi.fn(async () => ({ ...envelope, data: { plans: [], cash_accounts: [], records } }))
    const wrapper = mount(CashflowForm, { props: { transport: { request } as ManualTransport } })
    await flushPromises()
    const select = wrapper.get<HTMLSelectElement>('select[aria-label="扣款日期"]')
    await select.setValue('2026-12-01')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(request).toHaveBeenCalledTimes(2)
    expect(select.element.value).toBe('2026-12-01')
    records.shift()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(request).toHaveBeenCalledTimes(3)
    expect(select.element.value).toBe('2026-12-02')
    expect(wrapper.get('.deduction-records tbody time').text()).toBe('2026-12-02')
    expect(wrapper.find('.deduction-pending-jump').exists()).toBe(false)
    wrapper.unmount()
  })

  it('displays fund names instead of raw codes when known', async () => {
    const request = vi.fn(async () => ({ ...envelope, data: {
      plans: [
        { plan_id: planId, fund_code: '020602', frequency_kind: 'DAILY', amount_minor: '1000', cash_position_id: accountId },
        { plan_id: '11111111-1111-4111-8111-111111111112', fund_code: '009504', frequency_kind: 'DAILY', amount_minor: '1000', cash_position_id: accountId },
      ],
      cash_accounts: [{ id: accountId, name: '建设银行', cash_kind: 'INVESTMENT' }],
      records: [{ ...baseRecords[0]!, fund_code: '021707' }],
    } }))
    const wrapper = mount(CashflowForm, { props: { transport: { request } as ManualTransport } })
    await flushPromises()
    const bindingHeads = wrapper.findAll('table[aria-label="定投扣款账户绑定"] tbody th').map(cell => cell.text())
    expect(bindingHeads[0]).toBe('易方达中证红利低波动ETF联接发起式A')
    expect(bindingHeads[1]).toBe('富国上海金ETF联接A')
    expect(wrapper.get('table[aria-labelledby="dca-records-title"] tbody th').text()).toBe('富国中证红利低波动ETF发起式联接A')
    wrapper.unmount()
  })

  it('shows the missing-fee reason on an older pending deduction', async () => {
    const request = vi.fn(async () => ({ ...envelope, data: {
      plans: [], cash_accounts: [],
      records: [{ ...baseRecords[0]!, deduction_date: '2026-09-01', pending_reason: 'MISSING_PURCHASE_TERMS' }],
    } }))
    const wrapper = mount(CashflowForm, { props: { transport: { request } as ManualTransport } })
    await flushPromises()
    const row = wrapper.get('[data-status="PENDING_NAV"]').element.closest('tr')!
    expect(row.textContent).toContain('2026-09-01')
    expect(row.textContent).toContain('缺少申购费率，请补充计划费率后自动结算')
    wrapper.unmount()
  })

  it('explains why a plan without purchase terms cannot be bound', async () => {
    const { request, transport } = ledger()
    const wrapper = mount(CashflowForm, { props: { transport } })
    await flushPromises()
    await wrapper.get(planSelect).setValue(accountId)
    request.mockRejectedValueOnce(new ApiError(409, 'DCA_PURCHASE_TERMS_REQUIRED'))
    await wrapper.get(batchSave).trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('请先补充定投计划的申购费率，再绑定扣款账户。')
    expect(wrapper.get<HTMLSelectElement>(planSelect).element.value).toBe(accountId)
    expect(wrapper.emitted('saved')).toBeUndefined()
    wrapper.unmount()
  })

  it('reports a rejected binding without emitting saved or discarding the selection', async () => {
    const { request, transport } = ledger()
    const wrapper = mount(CashflowForm, { props: { transport } })
    await flushPromises()
    await wrapper.get(planSelect).setValue(accountId)
    request.mockRejectedValueOnce(new ApiError(409, 'DCA_CASH_ACCOUNT_UNAVAILABLE'))
    await wrapper.get(batchSave).trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('该扣款账户已停用，请选择其他账户。')
    expect(wrapper.get<HTMLSelectElement>(planSelect).element.value).toBe(accountId)
    expect(wrapper.emitted('saved')).toBeUndefined()
    wrapper.unmount()
  })

  it('refreshes after partial success and keeps only the rejected plan dirty', async () => {
    const { request, transport } = ledger(secondPlanId)
    const wrapper = mount(CashflowForm, { props: { transport } })
    await flushPromises()
    await wrapper.get(planSelect).setValue(accountId)
    await wrapper.get(secondSelect).setValue(accountId)
    await wrapper.get(batchSave).trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="status"]').text()).toBe('已保存 1 项扣款账户绑定。')
    expect(wrapper.get('[role="alert"]').text()).toContain('TEST002')
    expect(wrapper.get<HTMLSelectElement>(secondSelect).element.value).toBe(accountId)
    expect(wrapper.get(batchSave).text()).toBe('批量保存（已改 1 项）')
    expect(request.mock.calls.filter(([url]) => url === path)).toHaveLength(2)
    expect(wrapper.emitted('saved')).toHaveLength(1)
    wrapper.unmount()
  })

  it('updates the notice at 17:00 Beijing time', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-27T08:59:59Z'))
    const wrapper = mount(CashCutoffNotice)
    expect(wrapper.text()).toBe('提示：每日 17:00 后基金公司结束当日定投扣款；17:00 后校对的余额将视为已扣过款的余额，不会重复扣减。')
    await vi.advanceTimersByTimeAsync(1000)
    expect(wrapper.text()).toBe('当前已过 17:00（北京时间），基金公司已结束当日扣款，下一笔定投将顺延至下一周期；此时校对的余额即视为扣过款的余额，不会重复扣减。')
    wrapper.unmount()
  })

  it('marks the negative account and available cash without highlighting positive balances', async () => {
    const cash = clone(wire.assets.cash)
    cash.data.categories[0]!.amount = '-10.25'
    Object.assign(cash.data, { cash_budget: { month: '2026-11', basis: 'CONFIRMED', items: [], total_minor: 0,
      remaining_fixed_minor: 0, remaining_dca_minor: 0, balance_minor: -1025, available_minor: -1025 } })
    const request = vi.fn(async (url: string) => {
      if (url === '/api/v1/cash/') return cash
      if (url === path) return { ...envelope, data: { plans: [], cash_accounts: [], records: [] } }
      if (url === '/api/v1/finance/state/') return { data: null, business_date: '2026-11-27' }
      if (url.startsWith('/api/v1/history/')) return wire.history.list
      throw new Error('Unexpected path ' + url)
    })
    const wrapper = mount(CashView, { props: { transport: { request } as ManualTransport }, global: {
      stubs: { ChartPanel: true, ManualControls: true, ExpenseBudgetEditor: true, InvestmentHistory: true },
    } })
    await flushPromises()
    const manager = wrapper.get('section[aria-labelledby="dca-manager-title"]')
    expect(manager.get('h2').text()).toBe('定投扣款管理')
    expect(manager.element.closest('details')).toBeNull()
    expect(manager.text()).toContain('近 30 天暂无定投扣款记录。')
    const account = wrapper.get('td .negative-balance')
    expect(account.text()).toBe('-10.25')
    expect(account.element.parentElement?.textContent).toContain('余额为负')
    expect(wrapper.get('[data-budget-available] .negative-balance').text()).toBe('-10.25')
    expect(wrapper.findAll('td .negative-balance')).toHaveLength(1)
    wrapper.unmount()
  })

  it('shows the actionable archive error for a cash account bound to DCA', async () => {
    const row = wire.assets.cash.data.categories[0]!
    const id = row.position_id
    const request = vi.fn(async (url: string) => {
      if (url.endsWith('/preview/')) throw new ApiError(409, 'CASH_ACCOUNT_BOUND_TO_DCA')
      return { data: { schema_version: 1, module: 'cash', period: '2026-11', data_generation: 7,
        base_revisions: { [id]: { cash_revision: row.revision_id } }, last_confirmation: null,
        previous_period: null, previous_period_facts: [], carry_forward_candidates: [], cash_positions: [{
          position_id: id, revision_id: row.revision_id, confirmation_id: row.confirmation_id, module: 'cash',
          as_of_date: '2026-11-01', cash_kind: 'INVESTMENT', currency: 'CNY', intended_asset: null,
          amount: { value: '0', unit: 'CNY', scale: 2 },
        }] } }
    })
    const session = new ManualSession({ request } as ManualTransport,
      { module: 'cash', period: '2026-11', asOf: '2026-11-27', archiveHoldingId: id })
    await session.load()
    await session.preparePreview()
    expect(request).toHaveBeenCalledWith('/api/v1/holdings/' + id + '/archive/preview/', expect.objectContaining({ method: 'POST' }))
    expect(session.state.message).toBe('该现金账户仍绑定着生效中的定投计划，请先在「定投扣款管理」中更换或解绑扣款账户。')
  })
})
