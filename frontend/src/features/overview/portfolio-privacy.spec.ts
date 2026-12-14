import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { expect, it } from 'vitest'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import PortfolioHoldingsOverview from './PortfolioHoldingsOverview.vue'
import { privacyMode, togglePrivacy } from '../theme/privacy'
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

it('同批持仓先显示，产品概要返回后补充费率', async () => {
  const equity = clone(wire.assets.equity)
  equity.data.holdings[0]!.asset_code = '123456'
  const transport = fixtureTransport({ '/api/v1/equity/': equity })
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  const client = { async request<T>(path: string): Promise<T> {
    if (!path.startsWith('/api/v1/fund-product-summary/')) return transport.request<T>(path)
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
  expect(wrapper.get('tbody td:last-child').text()).toBe('—')
  release()
  await flushPromises()
  expect(wrapper.get('tbody td:last-child').text()).toBe('1.25%')
  wrapper.unmount()
})

it('拒绝不同策略版本的持仓并允许重试', async () => {
  const equity = clone(wire.assets.equity)
  equity.strategy_version_id = 'different'
  const client = fixtureTransport({ '/api/v1/equity/': equity })
  const wrapper = mount(PortfolioHoldingsOverview, { props: { client, snapshot: wire.assets.overview } })
  await flushPromises()
  expect(wrapper.find('table').exists()).toBe(false)
  equity.strategy_version_id = wire.assets.overview.strategy_version_id
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(wrapper.find('tbody tr').exists()).toBe(true)
  wrapper.unmount()
})
