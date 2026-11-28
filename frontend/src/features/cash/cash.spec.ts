import { mount, flushPromises } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import CashView from '../../views/CashView.vue'
import ManualControls from '../read/ManualControls.vue'
import { api, ApiError } from '../../api/client'
import { convertMinorToCny, expenseBudget, newState, payloadDecoder } from '../finance/contracts'
import { calibrationContext, cashData } from './contracts'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import type { ReadTransport } from '../read/resource'

afterEach(() => { api.state.authenticated = null })
const options = (transport: ReadTransport = fixtureTransport()) => ({ props: { transport }, global: { stubs: { ManualConfirmationDrawer: true, ChartPanel: true } } })

describe('WU035 monthly cash facts', () => {
  it('links the fixed expense detail and distinguishes reserved cash from balance',async()=>{
    const cash=clone(wire.assets.cash)
    Object.assign(cash.data,{cash_budget:{month:'2026-11',basis:'CONFIRMED',items:[{name:'房租',amount_minor:12500,remaining_minor:4000}],
      total_minor:12500,balance_minor:3000,remaining_fixed_minor:4000,remaining_dca_minor:1000,available_minor:-2000}})
    const w=mount(CashView,options(fixtureTransport({'/api/v1/cash/':cash})));await flushPromises()
    expect(w.findAll('.cash-metrics dt').map(n => n.text())).toEqual(['可用现金余额', '账户余额合计', '本月固定生活开支', '本月剩余定投预计支出'])
    expect(w.findAll('[role=tab]').map(n => n.text())).toEqual(['现金账户', '偿债覆盖'])
    expect(w.get('#fixed-expenses').text()).toContain('房租')
    expect(w.get('#fixed-expenses').text()).not.toContain('修改金额')
    expect(w.get('[data-budget-available]').text()).toContain('-20.00')
    expect(w.findAll('th').some(el=>el.text()==='计划用途')).toBe(false)
    w.unmount()
  })
  it('opens the matching confirmed expense by its visible amount-edit action', async () => {
    const state = { business_date: '2026-11-24', data_generation: 3, expense_evidence: [], data: {
      id: 'expense-revision', payload: { ...newState('2026-11-24'), expense_budget: { month: '2026-11', items: [
        { id: 'rent', name: '房租', amount_minor: 123456, calibrated_paid_minor: 0, calibration_event_id: null, expense_event_ids: [] },
        { id: 'phone', name: '通信费', amount_minor: 8765, calibrated_paid_minor: 0, calibration_event_id: null, expense_event_ids: [] },
      ] } },
    } }
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/finance/state/': state })))
    try {
      await flushPromises()
      const row = w.get('#fixed-expenses tbody tr:nth-child(2)')
      expect(row.get('th').text()).toBe('通信费')
      expect(row.get('td.numeric').text()).toBe('¥87.65')
      const edit = row.get('button[aria-label="管理支出，通信费"]')
      expect(edit.text()).toBe('管理支出')
      await edit.trigger('click')
      await flushPromises()
      expect(w.get('dialog input[inputmode="decimal"]').element).toHaveProperty('value', '87.65')
    } finally { w.unmount() }
  })
  it('shows separate cash and fixed-expense totals with calibration and preserved fact rows', async () => {
    const w = mount(CashView, options()); await flushPromises()
    for (const text of ['现金余额', '可用现金余额', '固定支出', '账户 / 存放', '生活费覆盖月数', '3,000', '1,000', '尚未校对现金基准']) expect(w.text()).toContain(text)
    expect(w.get('[data-budget-available] dd').text()).toContain('—')
    expect(w.text()).toContain('账户 / 存放'); expect(w.text()).not.toContain('应急现金')
    expect(w.text()).not.toContain('人工确认日期')
    w.unmount()
  })
  it('does not promote legacy strategy cash categories to the new cash baseline', async () => {
    const cash = clone(wire.assets.cash); cash.data.emergency_in_strategic_denominator = true
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    expect(w.text()).toContain('尚未校对现金基准'); expect(w.text()).not.toContain('应急现金'); w.unmount()
  })
  it('renders absent intended use without turning pending cash into another asset', async () => {
    const cash = clone(wire.assets.cash); cash.data.categories[1]!.intended_asset = null
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    expect(w.get('[aria-label="现金分类与存放明细"]').text()).not.toContain('计划用途'); expect(w.text()).toContain('账户余额以最近录入或校对为基准，计入其后的定投扣款及冲销。')
    expect(w.text()).not.toContain('intended asset'); w.unmount()
  })
  it.each(['FRESH', 'STALE', 'MISSING', 'CONFLICT'])('keeps %s diagnostics out of the cash page', async status => {
    const cash = clone(wire.assets.cash); cash.data.data_status = status
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    expect(w.find(`[data-state="${status}"]`).exists()).toBe(false)
    expect(w.text()).not.toContain('需人工检查'); w.unmount()
  })
  it('reads immutable original snapshots and preserves null gaps without source metadata', async () => {
    const transport = fixtureTransport(), w = mount(CashView, options(transport)); await flushPromises()
    const chart = w.getComponent({ name: 'ChartPanel' }).props('chart')
    expect(chart.title).toBe('现金月度历史'); expect(chart.series).toHaveLength(3)
    expect(chart.series[0].values.slice(0, 11)).toEqual(Array(11).fill(null))
    expect(chart.series.every((row: { values: unknown[] }) => row.values.at(-1) === null)).toBe(true)
    expect(w.text()).not.toContain(wire.history.snapshot_original.data.effective.strategy.id)
    expect(transport.calls.filter(call => call.path.includes('/snapshots/')).every(call => call.path.endsWith('?mode=ORIGINAL'))).toBe(true)
    w.unmount()
  })
  it('keeps current facts when historical read fails and exposes partial availability', async () => {
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/history/?limit=100&offset=0': new ApiError(503, 'UNAVAILABLE') }))); await flushPromises()
    expect(w.get('[aria-label="现金分类与存放明细"]').text()).toContain('3,000.00'); expect(w.text()).toContain('历史暂不可用')
    expect(w.find('[role="alert"]').exists()).toBe(true); w.unmount()
  })
  it('keeps historical source issues out of the cash balance table', async () => {
    const snapshot = clone(wire.history.snapshot_original)
    Object.assign(snapshot.data.effective, { data_status: 'CONFLICT', investment_risk_status: 'YELLOW', coverage_status: 'PARTIAL', missing_reasons: ['SYNTHETIC_HISTORY_MISSING'] })
    const path = `/api/v1/history/snapshots/${snapshot.data.artifact_id}/?mode=ORIGINAL`
    const w = mount(CashView, options(fixtureTransport({ [path]: snapshot }))); await flushPromises()
    const history = w.get('[aria-label="现金逐月余额"]')
    expect(history.text()).toContain('2026-10')
    expect(history.text()).not.toContain('SYNTHETIC_HISTORY_MISSING')
    w.unmount()
  })
  it('keeps a null monthly point when original integrity fails', async () => {
    const snapshot = clone(wire.history.snapshot_original); snapshot.data.effective_hash = 'different'
    const path = `/api/v1/history/snapshots/${snapshot.data.artifact_id}/?mode=ORIGINAL`
    const w = mount(CashView, options(fixtureTransport({ [path]: snapshot }))); await flushPromises()
    expect(w.text()).toContain('历史部分可用')
    const chart = w.getComponent({ name: 'ChartPanel' }).props('chart')
    expect(chart.series.every((row: { values: unknown[] }) => row.values.at(-1) === null)).toBe(true)
    w.unmount()
  })
  it('shows empty cash facts, confirmations and history without fabricating accounts', async () => {
    const cash = clone(wire.assets.cash); cash.data.categories = []; cash.data.intended_asset = []; cash.data.confirmation_date = []
    const history = clone(wire.history.list); history.data = []; history.pagination.count = 0
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash, '/api/v1/history/?limit=100&offset=0': history }))); await flushPromises()
    for (const text of ['暂无已确认现金明细', '尚无月度原始快照']) expect(w.text()).toContain(text)
    expect(w.text()).not.toContain('人工确认日期')
    w.unmount()
  })
  it.each([403, 503])('renders HTTP %s without fabricated balances', async status => {
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'UNAVAILABLE') }))); await flushPromises()
    expect(w.find('[role="alert"]').exists()).toBe(true); expect(w.find('[data-metric-value]').exists()).toBe(false); w.unmount()
  })
  it('rejects invalid decimal types and does not expose arbitrary unknown response keys', async () => {
    const cash = clone(wire.assets.cash); Object.assign(cash.data.categories[0]!, { amount: 3000, secretToken: 'SHOULD_NEVER_DISPLAY' })
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    expect(w.text()).toContain('返回数据不符合已发布合同'); expect(w.text()).not.toContain('SHOULD_NEVER_DISPLAY')
    expect(w.find('[data-metric-value]').exists()).toBe(false); w.unmount()
  })
  it('shows loading and never lets an old session populate monthly financial facts', async () => {
    let resolve!: (value: unknown) => void
    const fallback = fixtureTransport()
    const transport: ReadTransport = { request: <T,>(path: string) => path === '/api/v1/cash/' ? new Promise<T>(done => { resolve = done as (value: unknown) => void }) : fallback.request<T>(path) }
    const w = mount(CashView, options(transport)); await nextTick(); expect(w.text()).toContain('正在读取')
    api.state.sessionEpoch++; resolve(wire.assets.cash); await flushPromises()
    expect(w.text()).not.toContain('3000'); expect(w.find('[data-metric-value]').exists()).toBe(false); w.unmount()
  })
  it('keeps a failed refresh tied to the last successful business date', async () => {
    const original = fixtureTransport(); let fail = false
    const transport = { request: async <T,>(path: string) => { if (fail && path === '/api/v1/cash/') throw new ApiError(503, 'UNAVAILABLE'); return original.request<T>(path) } }
    const w = mount(CashView, options(transport)); await flushPromises(); fail = true
    w.getComponent({ name: 'ResourceFeedback' }).vm.$emit('retry'); await flushPromises()
    expect(w.text()).toContain('保留上次成功视图'); w.unmount()
  })
  it('opens focused add and row edit, hides global controls and refreshes after saved', async () => {
    const transport = fixtureTransport(), w = mount(CashView, options(transport)); await flushPromises()
    const controls = w.getComponent(ManualControls)
    expect(controls.props('module')).toBe('cash')
    expect(controls.props('contextual')).toBe(true)
    expect(controls.find('.read-actions').exists()).toBe(false)
    expect(w.text()).not.toContain('人工确认日期')
    await w.get('[data-cash-add]').trigger('click')
    expect(controls.getComponent({ name: 'ManualConfirmationDrawer' }).props('initialAction')).toEqual({ kind: 'holding-add' })
    await w.get('[data-cash-edit]').trigger('click')
    expect(controls.getComponent({ name: 'ManualConfirmationDrawer' }).props('initialAction')).toEqual({ kind: 'holding-edit', holdingId: wire.assets.cash.data.categories[0]!.position_id })
    const action = w.get('[aria-label="现金分类与存放明细"] tbody tr:nth-child(2) td:last-child button')
    expect(action.text()).toBe('修改')
    await action.trigger('click')
    expect(controls.getComponent({ name: 'ManualConfirmationDrawer' }).props('initialAction')).toEqual({ kind: 'holding-edit', holdingId: wire.assets.cash.data.categories[1]!.position_id })
    const before = transport.calls.filter(call => call.path === '/api/v1/cash/').length
    controls.vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(transport.calls.filter(call => call.path === '/api/v1/cash/')).toHaveLength(before + 1)
    expect(transport.calls.every(call => call.options === undefined)).toBe(true); w.unmount()
  })
  it('shows the confirmed account description for each independent cash entry', async () => {
    const cash = clone(wire.assets.cash)
    Object.assign(cash.data.categories[0]!, { storage_label: '招商银行活期' })
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    expect(w.get('[aria-label="现金分类与存放明细"]').text()).toContain('招商银行活期')
    w.unmount()
  })
  it('opens settings on request and preserves the debt draft across disclosure and tabs', async () => {
    const mocked = fixtureTransport({ '/api/v1/finance/state/': { data:null, data_generation:2 } })
    const w = mount(CashView, options(mocked)); await flushPromises()
    await w.get('[data-tab="liabilities"]').trigger('click'); await flushPromises()
    const panel = w.get('[data-panel="liabilities"]')
    expect(panel.get('h2').text()).toBe('负债到期覆盖')
    expect(panel.get('[data-add-debt]').isVisible()).toBe(true)
    await panel.get('[data-add-debt]').trigger('click'); await flushPromises()
    const name = panel.get('input[maxlength]')
    await name.setValue('合成负债')
    const debt = panel.get<HTMLDetailsElement>('details.debt-item')
    expect(debt.element.open).toBe(true)
    debt.element.open = false
    await w.get('[data-tab="accounts"]').trigger('click')
    await w.get('[data-tab="liabilities"]').trigger('click')
    expect(debt.element.open).toBe(false)
    debt.element.open = true
    expect((panel.get('input[maxlength]').element as HTMLInputElement).value).toBe('合成负债')
    expect(mocked.calls.every(call => call.options === undefined)).toBe(true)
    w.unmount()
  })
  it('retains the cleared zero-balance account after an atomic merge', async () => {
    const cash = clone(wire.assets.cash)
    const retained = cash.data.categories[1]!
    Object.assign(retained, { classification: 'INVESTMENT', amount: '6000.00', planned_use: null, intended_asset: null })
    const cleared = clone(retained)
    Object.assign(cleared, { position_id: 'cleared-cash-position', amount: '0.00', planned_use: '债券' })
    cash.data.categories.push(cleared)
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    const table = w.get('[aria-label="现金分类与存放明细"]')
    expect(table.findAll('tbody tr td.numeric').map(cell => cell.text())).toEqual(['3,000.00', '6,000.00', '0.00'])
    expect(table.findAll('tbody tr button').filter(button => button.text() === '删除')).toHaveLength(1)
    expect(w.get('.cash-metrics > div:nth-child(2) dd').text()).toContain('9,000.00')
    w.unmount()
  })
  it('shows the published legacy budget fallback without listing legacy positions or counting them as cash', async () => {
    const cash = clone(wire.assets.cash)
    Object.assign(cash.data.total_cash, { value: '4000' })
    Object.assign(cash.data, { monthly_fixed_expense: { ...clone(cash.data.emergency_cash),
      metric_key: 'allocation.monthly_fixed_expense', value: '1200', unit: 'CNY_PER_MONTH' } })
    const fixedExpense = clone(cash.data.categories[0]!)
    Object.assign(fixedExpense, { position_id: 'fixed-expense', classification: 'FIXED_EXPENSE', amount: '1200', planned_use: '房租', storage_label: '代扣账户' })
    cash.data.categories.push(fixedExpense)
    Object.assign(cash.data, { cash_budget: { month: '2026-11', basis: 'LEGACY_ESTIMATE', items: [],
      total_minor: 120000, remaining_fixed_minor: 120000, remaining_dca_minor: null, available_minor: null, balance_minor: 400000 } })
    const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash }))); await flushPromises()
    expect(w.text()).toContain('尚未校对现金基准')
    const table = w.get('[aria-label="现金分类与存放明细"]')
    expect(table.text()).not.toContain('房租')
    expect(w.get('.cash-metrics > div:nth-child(2) dd').text()).toContain('4,000.00')
    expect(w.get('#fixed-expenses').text()).toContain('沿用旧预算')
    expect(w.get('#fixed-expenses tfoot').text()).toContain('1,200.00')
    expect(w.text()).not.toContain('旧固定支出明细')
    expect(w.get('#fixed-expenses').text()).not.toContain('代扣账户')
    expect(w.findAll('h2').map(heading => heading.text())).not.toContain('每月固定支出')
    w.unmount()
  })
})

const rate = { pair: 'USD/CNY', rate: '6.7075', as_of_date: '2026-11-27', published_at: null, stale: true }

it('decodes legacy and projected recurring rows while preserving the finance write payload', () => {
  const legacy = { id: 'rent', name: '房租', amount_minor: 12500, expense_event_ids: [], calibrated_paid_minor: 0, calibration_event_id: null }
  const recurring = { ...legacy, cadence: 'ANNUAL', currency: 'USD', original_amount_minor: 2000,
    due_month: 11, amount_minor: 13415, settled: false, paid_period: '2026',
    paid_minor: 300, remaining_minor: 13115, status: 'DUE_THIS_MONTH', fx_missing: false }
  const budget = { month: '2026-11', items: [legacy, recurring] }
  expect(expenseBudget(budget).items).toEqual([
    expect.objectContaining({ cadence: 'MONTHLY', currency: 'CNY', original_amount_minor: 12500, due_month: null, settled: false, paid_period: null }),
    expect.objectContaining(recurring),
  ])
  const write = payloadDecoder({ ...newState('2026-11-28'), expense_budget: budget }).expense_budget
  expect(write?.items[0]).toEqual(legacy)
  expect(write?.items[1]).not.toHaveProperty('remaining_minor')
  const cash = cashData({ ...wire.assets.cash.data, cash_budget: { ...budget, basis: 'CONFIRMED', fx_rate: { ...rate, observation_id: 'captured' },
    total_minor: 25915, remaining_fixed_minor: 25615, remaining_dca_minor: 700, balance_minor: 50000, available_minor: 23685,
    monthly_total_minor: 12500, annual_due_total_minor: 13415, annual_total_minor: 13415,
    annual_monthly_equivalent_minor: 1118, coverage_monthly_minor: 13618, remaining_monthly_minor: 12500, remaining_annual_due_minor: 13115 } })
  expect(cash.cash_budget).toMatchObject({ fx_rate: rate, monthly_total_minor: 12500, annual_due_total_minor: 13415,
    annual_total_minor: 13415, annual_monthly_equivalent_minor: 1118, remaining_monthly_minor: 12500,
    remaining_annual_due_minor: 13115, coverage_monthly_minor: 13618 })
  const context = calibrationContext({ today: '2026-11-28', last_calibration_date: null, salary_day: null, salary_in_balance: null,
    cash_positions: [], fixed_expense_items: [recurring], fx_rate: { pair: 'USD/CNY', rate: '6.7075' },
    today_dca_deductions: { count: 2, total_minor: '9007199254740993' } })
  expect(context.fixed_expense_items[0]).toMatchObject({ id: 'rent', cadence: 'ANNUAL', currency: 'USD', due_month: 11,
    original_amount_minor: 2000, amount_minor: 13415, paid_minor: 300, remaining_minor: 13115,
    settled: false, paid_period: '2026', status: 'DUE_THIS_MONTH', fx_missing: false })
  expect(context.fx_rate).toMatchObject({ pair: 'USD/CNY', as_of_date: null, published_at: null, stale: false })
  expect(context.today_dca_deductions).toEqual({ count: 2, total_minor: '9007199254740993' })
})

it('matches backend half-up conversion at a half cent and above the browser safe-integer limit', () => {
  expect(convertMinorToCny(2000, 'USD', '6.7075')).toBe(13415n)
  expect(convertMinorToCny(1, 'USD', '6.5000')).toBe(7n)
  expect(convertMinorToCny('9007199254740993', 'USD', '1.5')).toBe(13510798882111490n)
  expect(convertMinorToCny('9007199254740993', 'CNY')).toBe(9007199254740993n)
  expect(convertMinorToCny(2000, 'USD', null)).toBeNull()
})

it('shows carried monthly and annual rows, CFETS, annual equivalent, and distinct cash reserves', async () => {
  const date = '2026-11-28'
  const monthly = { id: 'monthly', name: '美元订阅', cadence: 'MONTHLY', currency: 'USD', due_month: null,
    settled: true, paid_period: '2026-10', original_amount_minor: 2000, amount_minor: 13500 }
  const annual = { id: 'annual', name: '年付保险', cadence: 'ANNUAL', currency: 'CNY', due_month: 11,
    settled: false, paid_period: null, original_amount_minor: 12000, amount_minor: 12000 }
  const cash = clone(wire.assets.cash)
  Object.assign(cash.data, { cash_budget: { month: '2026-11', basis: 'CONFIRMED', items: [], total_minor: 25415,
    annual_due_total_minor: 12000, balance_minor: 60000, remaining_fixed_minor: 25415,
    remaining_monthly_minor: 13415, remaining_annual_due_minor: 12000, remaining_dca_minor: 500, available_minor: 34085 } })
  const state = { business_date: date, data_generation: 3, fx_rate: rate, expense_evidence: [], data: {
    id: 'revision', payload: { ...newState(date), expense_budget: { month: '2026-10', items: [
      monthly, annual, { ...annual, id: 'paid', name: '已扣年费', due_month: 8, settled: true, paid_period: '2026' },
      { ...annual, id: 'overdue', name: '过期年费', due_month: 9 },
      { ...annual, id: 'upcoming', name: '即将年费', due_month: 12 },
    ] } },
  } }
  const w = mount(CashView, options(fixtureTransport({ '/api/v1/cash/': cash, '/api/v1/finance/state/': state })))
  try {
    await flushPromises()
    expect(w.get('.cash-fx-badge').text()).toBe('CFETS 美元中间价 6.7075 · 2026-11-27')
    expect(w.get('[aria-label="每月固定支出"]').text()).toContain('$20.00 · 约 ¥134.15')
    expect(w.get('[aria-label="每月固定支出"] .expense-status').text()).toBe('未付')
    const annualGroup = w.get('[aria-label="年度固定支出"]')
    expect(annualGroup.findAll('.expense-status').map(row => row.text())).toEqual(['本月到期','本年已付','已过期未付','待支付'])
    expect(annualGroup.get('tfoot').text()).toContain('折合月均 ¥40.00/月')
    expect(w.get('.cash-metrics').text()).toContain('含本月到期年付 120.00 元')
    expect(w.text()).toContain('未付月度固定支出 134.15 元 − 未付本月到期年付 120.00 元')
    await w.get('[aria-label="管理支出，美元订阅"]').trigger('click')
    await flushPromises()
    expect(w.get<HTMLInputElement>('dialog [data-expense-amount]').element.value).toBe('20.00')
    expect(w.get<HTMLInputElement>('dialog [data-expense-settled]').element.checked).toBe(false)
  } finally { w.unmount() }
})
