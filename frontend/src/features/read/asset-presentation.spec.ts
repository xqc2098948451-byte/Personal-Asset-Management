import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import CashView from '../../views/CashView.vue'
import RiskView from '../../views/RiskView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const cases = [{ view: EquityView, key: 'equity', metric: 'market_value' }, { view: BondsView, key: 'bonds', metric: 'market_value' },
  { view: GoldView, key: 'gold', metric: 'market_value' }, { view: CashView, key: 'cash', metric: 'total_cash' }] as const
const stubs = { ChartPanel: true, ManualConfirmationDrawer: true }
describe('asset pages use compact presentation', () => {
  for (const item of cases) {
    it(`${item.key}: removes technical entrances and fallback tags, retaining facts, dates and manual controls`, async () => {
      const w = mount(item.view, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
      expect(w.findAll('summary').some(s => /估值与策略口径|^数据依据$|^技术依据$/.test(s.text()))).toBe(false)
      expect(w.text()).not.toContain('字段状态未提供')
      expect(w.findAll('.metric-value details, .holdings-table details')).toHaveLength(0)
      expect(w.text()).toContain('2026-10-12')
      expect(w.findAll('[data-metric-value]').some(n => n.text() === '—')).toBe(true)
      expect(w.text()).toContain('无法可靠评估')
      if (item.key === 'cash') {
        expect(w.findAll('button').some(b => b.text() === '人工确认')).toBe(true)
        expect(w.find('input[type="date"]').exists()).toBe(true)
      } else {
        expect(w.findAll('button').some(b => b.text() === '人工确认')).toBe(false)
        expect(w.findAll('button').some(b => b.text() === '添加')).toBe(true)
      }
      w.unmount()
    })
    it.each([['STALE', '数据陈旧'], ['MISSING', '数据缺失'], ['CONFLICT', '数据冲突']] as const)(`${item.key}: retains explicit %s metric status and original business date`, async (status, label) => {
      const data = clone(wire.assets[item.key])
      const metric = (data.data as { market_value?: object; total_cash?: object })[item.metric]
      Object.assign(metric!, { data_status: status })
      const w = mount(item.view, { props: { transport: fixtureTransport({ [`/api/v1/${item.key}/`]: data }) }, global: { stubs } }); await flushPromises()
      expect(w.findAll('.metric-value .status-badge').some(n => n.text().includes(label))).toBe(true)
      expect(w.text()).toContain('数据日期 2026-10-12')
      w.unmount()
    })
  }
  it('keeps technical context and risk details on the unselected risk page', async () => {
    const w = mount(RiskView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(w.find('.run-context').exists()).toBe(true)
    expect(w.findAll('summary').some(s => s.text() === '技术依据')).toBe(true)
    w.unmount()
  })
})
