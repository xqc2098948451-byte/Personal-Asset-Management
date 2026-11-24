import { flushPromises, mount } from '@vue/test-utils'
import type { DOMWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import ManualControls from './ManualControls.vue'
import { draftMemory, unresolvedMutations } from '../../api/client'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ManualConfirmationDrawer: true }
const pages = [
  { view: EquityView, title: '持仓基金', id: wire.assets.equity.data.holdings[0]!.holding_id },
  { view: BondsView, title: '持仓债券', id: wire.assets.bonds.data.holdings[0]!.holding_id },
  { view: GoldView, title: '持仓黄金', id: wire.assets.gold.data.funds[0]!.holding_id },
] as const

function card(wrapper: ReturnType<typeof mount>, title: string) {
  const found = title === '定投计划'
    ? wrapper.find('[data-panel="dca"] > section.common-card')
    : wrapper.findAll('section.common-card').find(section => section.find('table.holdings-table').exists())
  expect(found, `Missing card ${title}`).toBeDefined()
  return found!
}

function button(wrapper: ReturnType<typeof mount> | DOMWrapper<Element>, name: string) {
  const found = wrapper.findAll('button').find(item => item.text().includes(name))
  expect(found, `Missing button ${name}`).toBeDefined()
  return found!
}

describe('contextual asset actions', () => {
  it('offers a settlement action for a bond holding with positive face amount', async () => {
    const wrapper = mount(BondsView, { props: { transport: fixtureTransport() }, global: { stubs } })
    await flushPromises()
    const holdings = card(wrapper, '持仓债券')
    await holdings.get('tbody th button').trigger('click')
    expect(holdings.get('.bond-holding-details').findAll('button').map(item => item.text())).toEqual(['修改', '减仓', '清仓并删除'])
    expect(holdings.text()).not.toContain('归档需要预览和确认')
    wrapper.unmount()
  })

  for (const page of pages) it(`${page.title}: add and row edit open the matching holding draft`, async () => {
    const wrapper = mount(page.view, { props: { transport: fixtureTransport() }, global: { stubs } })
    await flushPromises()
    expect(wrapper.findAll('button').some(item => item.text() === '人工确认')).toBe(false)
    const holdings = card(wrapper, page.title)
    await button(holdings, '添加持仓').trigger('click')
    expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'holding-add' })
    if (page.view === BondsView) await holdings.get('tbody th button').trigger('click')
    await button(holdings, page.view === BondsView ? '修改' : '校对').trigger('click')
    expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'holding-edit', holdingId: page.id })
    await button(holdings, '减仓').trigger('click')
    expect(wrapper.getComponent({ name: 'InvestmentSettlementForm' }).props('reduceHolding')).toBe(page.id)
    wrapper.unmount()
  })

  it('equity and gold expose DCA add, while existing plans expose row edit', async () => {
    for (const [view, title] of [[EquityView, '定投计划'], [GoldView, '定投计划']] as const) {
      const wrapper = mount(view, { props: { transport: fixtureTransport() }, global: { stubs } })
      await flushPromises()
      await wrapper.get('[data-tab="dca"]').trigger('click')
      const plans = card(wrapper, title)
      await button(plans, '添加').trigger('click')
      expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'dca-add' })
      const row = plans.find('tbody tr')
      if (row.exists()) {
        await button(row, '修改').trigger('click')
        expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({
          kind: 'dca-edit', holdingId: wire.assets.equity.data.dca_plans[0]!.holding_id,
        })
        await button(row, '删除计划').trigger('click')
        expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({
          kind: 'dca-remove', planId: wire.assets.equity.data.dca_plans[0]!.plan_id,
        })
      }
      wrapper.unmount()
    }
  })

  it('blocks a new close while a cash confirmation is uncertain and exposes a saved close lookup reactively', async () => {
    const wrapper = mount(ManualControls, { props: { module: 'equity', contextual: true, transport: fixtureTransport() },
      global: { stubs: { ...stubs, InvestmentSettlementForm: true, ElDrawer: true } } })
    expect(wrapper.text()).not.toContain('查询未确认的清仓结果')
    draftMemory.set('manual:cash:2026-11:holding-add:new', { pending: true })
    wrapper.vm.closePosition('fund-1')
    await flushPromises()
    expect(wrapper.text()).toContain('此前的人工确认结果')
    expect(wrapper.findComponent({ name: 'InvestmentSettlementForm' }).exists()).toBe(false)
    draftMemory.delete('manual:cash:2026-11:holding-add:new')
    draftMemory.set('investment-close:equity', { pending: { body: { candidate: { changes: [{ holding_id: 'fund-1' }] } } } })
    unresolvedMutations.add('close-lost-reply')
    await flushPromises()
    expect(wrapper.text()).toContain('查询未确认的清仓结果')
    draftMemory.delete('investment-close:equity')
    unresolvedMutations.delete('close-lost-reply')
    wrapper.unmount()
  })

  it('aligns holdings and DCA numeric headers with their numeric values', async () => {
    const wrapper = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs } })
    await flushPromises()
    const holdings = card(wrapper, '持仓基金')
    for (const title of ['份额', '总成本', '当前市值', '浮动盈亏', '浮动收益率']) {
      const header = holdings.findAll('thead th').find(item => item.text() === title)
      expect(header?.classes()).toContain('numeric')
    }
    await wrapper.get('[data-tab="dca"]').trigger('click')
    const dca = card(wrapper, '定投计划')
    expect(dca.findAll('thead th').find(item => item.text() === '每期金额')?.classes()).toContain('numeric')
    wrapper.unmount()
  })
})
