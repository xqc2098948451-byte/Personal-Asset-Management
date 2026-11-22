import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import ManualControls from '../read/ManualControls.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

function account() {
  const result = clone(wire.assets.equity), base = result.data.holdings[0]!
  result.data.holdings = Array.from({ length: 25 }, (_, i) => ({ ...clone(base), holding_id: `held-${i}`,
    asset_code: `HELD-${i.toString().padStart(2, '0')}`,
    classification: i < 12 ? 'sp500' : i < 19 ? 'nasdaq100' : 'china_low_vol_dividend' }))
  return result
}
const options = (transport: ReturnType<typeof fixtureTransport>) => ({ props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
const rows = (w: ReturnType<typeof mount>) => w.findAll('.holdings-table tbody tr')

describe('equity held-fund bucket filter and ten-row pagination', () => {
  it('removes stock archive controls and the bucket from fund identity cells', async () => {
    const w = mount(EquityView, options(fixtureTransport())); await flushPromises()
    expect(w.get('.holdings-table thead').text()).toContain('基金代码 / 名称')
    expect(w.get('.holdings-table thead').text()).not.toContain('战略桶')
    expect(w.get('.holdings-table thead').text()).toContain('操作')
    expect(w.get('.holdings-table tbody th').text()).not.toContain('S&P 500')
    expect(w.findAll('button').some(b => b.text() === '归档')).toBe(false)
    expect(w.get('.holdings-table tbody tr').findAll('button').some(b => b.text() === '校对')).toBe(true)
    expect(w.text()).not.toContain('归档需要预览和确认')
    expect(w.get('.holdings-table thead').text()).not.toContain('人工确认'); w.unmount()
  })
  it('shows 10/10/5 rows and bounds the first/last pages', async () => {
    const w = mount(EquityView, options(fixtureTransport({ '/api/v1/equity/': account() }))); await flushPromises()
    const paging = () => w.get('[aria-label="持仓基金分页"]')
    expect(rows(w)).toHaveLength(10)
    expect(paging().findAll('button')[0]!.attributes('disabled')).toBeDefined()
    await paging().findAll('button')[1]!.trigger('click'); expect(rows(w)).toHaveLength(10)
    expect(rows(w)[0]!.text()).toContain('HELD-10')
    await paging().findAll('button')[1]!.trigger('click'); expect(rows(w)).toHaveLength(5)
    expect(paging().text()).toContain('第 3 页')
    expect(paging().findAll('button')[1]!.attributes('disabled')).toBeDefined(); w.unmount()
  })
  it.each([['标普500', 10, 'HELD-00'], ['纳斯达克100', 7, 'HELD-12'], ['A股红利', 6, 'HELD-19']])('filters %s locally and resets the page', async (name, count, first) => {
    const transport = fixtureTransport({ '/api/v1/equity/': account() }), w = mount(EquityView, options(transport)); await flushPromises()
    const before = transport.calls.length
    await w.get('[aria-label="持仓基金分页"]').findAll('button')[1]!.trigger('click')
    const choices = w.get<HTMLSelectElement>('select[aria-label="基金类别"]')
    const option = choices.findAll('option').find(item => item.text() === name)!
    await choices.setValue(option.element.value)
    expect(rows(w)).toHaveLength(count as number); expect(rows(w)[0]!.text()).toContain(first as string)
    if (name === '标普500') {
      expect(w.get('[aria-label="持仓基金分页"]').text()).toContain('第 1 页')
    } else {
      expect(w.find('[aria-label="持仓基金分页"]').exists()).toBe(false)
    }
    expect(choices.element.selectedOptions[0]!.textContent).toBe(name)
    expect(transport.calls).toHaveLength(before)
    expect(w.get('[aria-label="基金池指数范围"] button').attributes('aria-pressed')).toBe('true'); w.unmount()
  })
  it('preserves bucket and page on a fresh read and recovers when results shrink', async () => {
    const a = account(), transport = fixtureTransport({ '/api/v1/equity/': a }), w = mount(EquityView, options(transport)); await flushPromises()
    await w.get('select[aria-label="基金类别"]').setValue('sp500')
    await w.get('[aria-label="持仓基金分页"]').findAll('button')[1]!.trigger('click')
    w.getComponent(ManualControls).vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(w.get('[aria-label="持仓基金分页"]').text()).toContain('第 2 页')
    expect(rows(w)).toHaveLength(2)
    a.data.holdings = a.data.holdings.slice(0, 3)
    w.getComponent(ManualControls).vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(w.find('[aria-label="持仓基金分页"]').exists()).toBe(false)
    expect(rows(w)[0]!.text()).toContain('HELD-00')
    expect(rows(w)).toHaveLength(3); w.unmount()
  })
  it('distinguishes an empty bucket from an empty account', async () => {
    const w = mount(EquityView, options(fixtureTransport())); await flushPromises()
    await w.get('select[aria-label="基金类别"]').setValue('nasdaq100')
    expect(w.text()).toContain('该基金类别暂无持仓')
    expect(rows(w)).toHaveLength(0); w.unmount()
  })
})
