import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { nextTick } from 'vue'
import { vi, expect, it } from 'vitest'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import PortfolioHoldingsOverview from './PortfolioHoldingsOverview.vue'
import { privacyMode, togglePrivacy } from '../theme/privacy'
import { quotedBonds } from '../../../tests/fixtures/bond-quotes'
import BondsView from '../../views/BondsView.vue'
import BondPortfolioTrial from '../bonds/BondPortfolioTrial.vue'
import DcaTable from '../read/DcaTable.vue'
import HoldingsTable from '../read/HoldingsTable.vue'
import BondHoldingsTable from '../bonds/BondHoldingsTable.vue'
import { dca, holding } from '../read/assets'
import LedgerExport from '../history/LedgerExport.vue'
import IncomeAssumptions from '../finance/IncomeAssumptions.vue'
import { newState } from '../finance/contracts'
import { minorAmount } from '../finance/coverage'
import { amount } from '../read/format'

it('弹窗挂载后请求持仓，隐私切换保留百分比', async () => {
  const client = fixtureTransport()
  const wrapper = mount(PortfolioHoldingsOverview, { props: { client, snapshot: wire.assets.overview } })
  await flushPromises()
  expect(wrapper.findAll('thead th')).toHaveLength(8)
  expect(client.calls.map(c => c.path)).toEqual(expect.arrayContaining(['/api/v1/equity/', '/api/v1/gold/', '/api/v1/bonds/']))
  expect(wrapper.find('tbody tr').exists()).toBe(true)
  const previous = privacyMode.value
  try {
    if (!previous) togglePrivacy()
    await nextTick()
    expect(localStorage.getItem('pam-privacy-mode')).toBe('on')
    expect(document.documentElement.dataset.pamPrivacy).toBe('on')
    expect(wrapper.text()).toContain('****')
    expect(amount('1234.56')).toBe('****')
    expect(amount('0.25', 'fraction')).toContain('25')
    togglePrivacy()
    await nextTick()
    expect(wrapper.text()).not.toContain('****')
  } finally {
    if (privacyMode.value !== previous) togglePrivacy()
    wrapper.unmount()
  }
})

it('隐私模式遮住份额、在途份额和展开后的债券面额', async () => {
  const previous = privacyMode.value
  const fund = holding(wire.assets.gold.data.funds[0])
  const bond = holding(wire.assets.bonds.data.holdings[0])
  const funds = mount(HoldingsTable, { props: { rows: [{ ...fund, units: '7654321',
    pending_fields: { ...fund.pending_fields, units: '9876543' } }] } })
  const bonds = mount(BondHoldingsTable, { props: { rows: [{ ...bond, face_amount: '4567890' }] } })
  try {
    privacyMode.value = true
    await bonds.get('.holding-details-toggle').trigger('click')
    expect(funds.text()).toContain('在途份额 ****')
    expect(funds.text()).not.toMatch(/7654321|9876543/)
    expect(bonds.text()).toContain('面额****')
    privacyMode.value = false
    await nextTick()
    expect(funds.text()).toContain('7654321 份')
    expect(funds.text()).toContain('9876543 份')
    expect(bonds.text()).toContain('4567890')
  } finally {
    privacyMode.value = previous
    funds.unmount()
    bonds.unmount()
  }
})

it('同批持仓先显示，产品概要返回后补充费率', async () => {
  const equity = clone(wire.assets.equity)
  equity.data.holdings[0]!.asset_code = '123456'
  const gold = clone(wire.assets.gold)
  gold.data.funds[0]!.asset_code = '654321'
  const requests: string[] = []
  const transport = fixtureTransport({ '/api/v1/equity/': equity, '/api/v1/gold/': gold })
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  const client = { async request<T>(path: string): Promise<T> {
    if (!path.startsWith('/api/v1/fund-product-summary/')) return transport.request<T>(path)
    requests.push(path)
    if (path === '/api/v1/fund-product-summary/') return {
      schema_version: 'fund-product-summary-v1', data: { admitted_codes: ['123456'] },
    } as T
    await pending
    return { schema_version: 'fund-product-summary-v1', data: { code: '123456', issue: null, summary: {
      version: 'EID_PRODUCT_SUMMARY_V1', code: '123456', currency: 'CNY', customer: 'ORDINARY',
      source_name: '测试', title: '测试', publication_date: '2026-01-02', body_sha256: 'a'.repeat(64),
      source_url: 'https://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1',
      subscription: [], operating_included_in_nav: true, comprehensive_rate: '1.25',
    } } } as T
  } }
  const wrapper = mount(PortfolioHoldingsOverview, { props: { client, snapshot: wire.assets.overview } })
  await flushPromises()
  expect(wrapper.get('tbody tr').text()).toContain('123456')
  expect(wrapper.get('tbody td:last-child').text()).toBe('加载中…')
  expect(requests).toEqual(['/api/v1/fund-product-summary/', '/api/v1/fund-product-summary/?code=123456'])
  expect(wrapper.findAll('tbody tr').find(row => row.text().includes('654321'))?.text()).toContain('暂无数据')
  release()
  await flushPromises()
  expect(wrapper.get('tbody td:last-child').text()).toBe('1.25%')
  wrapper.unmount()
  const reopened = mount(PortfolioHoldingsOverview, { props: { client, snapshot: wire.assets.overview } })
  await flushPromises()
  expect(reopened.get('tbody td:last-child').text()).toBe('1.25%')
  expect(requests).toEqual(['/api/v1/fund-product-summary/', '/api/v1/fund-product-summary/?code=123456',
    '/api/v1/fund-product-summary/'])
  expect(transport.calls).toHaveLength(3)
  reopened.unmount()
})

it('拒绝不同策略版本的持仓并允许重试', async () => {
  const equity = clone(wire.assets.equity)
  equity.strategy_version_id = 'different'
  const client = fixtureTransport({ '/api/v1/equity/': equity })
  const wrapper = mount(PortfolioHoldingsOverview, { props: { client, snapshot: wire.assets.overview } })
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('股票基金')
  expect(wrapper.find('tbody tr').exists()).toBe(true)
  await wrapper.get('input[type="search"]').setValue('no-such-code')
  expect(wrapper.find('tbody tr').exists()).toBe(false)
  await wrapper.get('input[type="search"]').setValue('')
  equity.strategy_version_id = wire.assets.overview.strategy_version_id
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(wrapper.find('tbody tr').exists()).toBe(true)
  wrapper.unmount()
})

it('隐私模式下偿债、工资和预算脱敏，临时显示不改变自动保存请求', async () => {
  const previous = privacyMode.value
  privacyMode.value = true
  const payload = { ...newState('2025-01-02'), salary_minor: 123456 }
  const data = { id: 'rev', content_hash: 'hash', payload }
  const request = vi.fn().mockResolvedValueOnce({ data, data_generation: 1, business_date: payload.as_of,
    monthly_fixed_expense_minor: 32145, published_budget: { month: '2025-01', total_minor: 32145, remaining_dca_minor: 11223 } })
    .mockResolvedValueOnce({ data: { ...data, payload: { ...payload, salary_minor: 987654 } }, data_generation: 2 })
  const view = mount(IncomeAssumptions, { props: { transport: { request } } })
  try {
    await flushPromises()
    expect(minorAmount(123456)).toBe('**** 元')
    expect(view.html()).not.toMatch(/1234\.56|321\.45|112\.23|800\.88/)
    const reveal = view.get('button[aria-pressed]')
    await reveal.trigger('click')
    expect(view.text()).toContain('1234.56')
    vi.useFakeTimers()
    await view.get('input[inputmode=decimal]').setValue('9876.54')
    window.dispatchEvent(new Event('blur'))
    await nextTick()
    expect(view.find('input[inputmode=decimal]').exists()).toBe(false)
    await reveal.trigger('click')
    expect(view.get<HTMLInputElement>('input[inputmode=decimal]').element.value).toBe('9876.54')
    await vi.advanceTimersByTimeAsync(950)
    expect(request.mock.calls[1]?.[1].body.payload.salary_minor).toBe(987654)
    expect(view.html()).not.toContain('9876.54')
    expect(view.text()).toContain('已自动保存')
  } finally {
    vi.useRealTimers()
    view.unmount()
    privacyMode.value = previous
  }
})

it('定投明细和续作预算随隐私切换，公开报价可见且保留导出警告', async () => {
  const previous = privacyMode.value
  privacyMode.value = false
  const plan = dca({ ...wire.assets.equity.data.dca_plans[0]!, amount: '9876.54',
    purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '12.34' } })
  const transport = fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds() })
  const plans = mount(DcaTable, { props: { rows: [plan], holdings: [] } })
  const trial = mount(BondPortfolioTrial, { props: { transport, active: false, rolloverDraft:
    { code: 'OLD', name: '合成到期券', amount: '76543.21', maturityDate: '2027-05-15' } } })
  const bonds = mount(BondsView, { props: { transport }, global: { components: { RouterLink: RouterLinkStub }, stubs: { ManualConfirmationDrawer: true } } })
  const ledger = mount(LedgerExport, { props: { client: transport } })
  try {
    await flushPromises()
    expect(plans.text()).toContain('申购费 12.34 元 · 净额 9864.20 元')
    expect(trial.text()).toContain('76,543.21')
    privacyMode.value = true
    await nextTick()
    expect(plans.html()).not.toMatch(/9876\.54|9864\.20|12\.34/)
    expect(trial.html()).not.toContain('76,543.21')
    expect(bonds.get('[aria-label="债券公开报价"]').text()).toContain('101.25')
    expect(ledger.text()).toContain('导出文件仍包含真实金额')
  } finally {
    for (const view of [plans, trial, bonds, ledger]) view.unmount()
    privacyMode.value = previous
  }
})

it('masks trial amounts and preserves drafts when focus leaves the trial', async () => {
  const previous = privacyMode.value
  privacyMode.value = false
  const context = { context_hash: 'test', run_id: 'run', as_of: '2026-11-08', benchmark: '0.02',
    missing_holdings: [], holdings: [{ code: 'T', units: '8765' }],
    instruments: [{ code: 'T', name: '合成债券', buy: '100', sell: '99' }], basis: 'TEMPORARY' }
  const metrics = { cost: '100', market_value: '100', cost_xirr: null, cost_reason: null, duration: '1', dv01: '0.01' }
  const request = vi.fn().mockResolvedValueOnce({ data: context }).mockResolvedValueOnce({ data: {
    mode: 'RIDE', as_of: context.as_of, benchmark: context.benchmark, before: metrics, after: metrics,
    purchase_total: '111', sale_total: '222', cash_after: '333', basis: context.basis,
    scenario: { state: 'READY', end: '2027-05-08', hold_terminal: '444', switched_terminal: '555',
      initial_capital: '100', hold_net_return: null, switched_net_return: null, excess_profit: '111' },
  } })
  const w = mount(BondPortfolioTrial, { attachTo: document.body, props: { transport: { request }, active: true } })
  try {
    await flushPromises()
    await w.get('[data-test=trial-mode]').setValue('RIDE')
    await w.findAll('button').find(button => button.text() === '添加拟卖出旧券')!.trigger('click')
    await w.get('[data-test=trial-sell-code]').setValue('T')
    await w.get('[data-test=trial-code]').setValue('T')
    const input = w.get<HTMLInputElement>('.buy-order input[inputmode=decimal]')
    await input.setValue('123')
    await w.get('[data-test=trial-calculate]').trigger('click')
    await flushPromises()
    expect(w.get('.trial-result').text()).toContain('555.00')
    privacyMode.value = true
    await nextTick()
    expect(w.get('.trial-result').text()).not.toMatch(/(111|222|333|444|555)\.00/)
    expect(w.findAll('input[type=password]')).toHaveLength(0)
    expect(input.element.value).toBe('****')
    input.element.focus()
    window.dispatchEvent(new Event('blur'))
    expect(document.activeElement).not.toBe(input.element)
    input.element.focus()
    await w.setProps({ active: false })
    expect(document.activeElement).not.toBe(input.element)
    privacyMode.value = false
    await nextTick()
    expect(input.element.type).toBe('text')
    expect(input.element.value).toBe('123')
  } finally {
    w.unmount()
    privacyMode.value = previous
  }
})
