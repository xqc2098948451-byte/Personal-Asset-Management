import { flushPromises, mount } from '@vue/test-utils'
import type { DOMWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import ManualControls from './ManualControls.vue'
import { holding } from './assets'
import { draftMemory, unresolvedMutations } from '../../api/client'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ManualConfirmationDrawer: true }
const pages = [
  { view: EquityView, title: '持仓基金', holding: wire.assets.equity.data.holdings[0]! },
  { view: BondsView, title: '持仓债券', holding: wire.assets.bonds.data.holdings[0]! },
  { view: GoldView, title: '持仓黄金', holding: wire.assets.gold.data.funds[0]! },
] as const

function card(wrapper: ReturnType<typeof mount>, title: string) {
  const found = title === '定投计划'
    ? wrapper.find('[data-panel="dca"] > section.common-card')
    : wrapper.findAll('section.common-card').find(section => section.find('.holding-list').exists())
  expect(found, `Missing card ${title}`).toBeDefined()
  return found!
}

function button(wrapper: Pick<DOMWrapper<Element>, 'findAll'>, name: string) {
  const found = wrapper.findAll('button').find(item => item.text().includes(name))
  expect(found, `Missing button ${name}`).toBeDefined()
  return found!
}

describe('contextual asset actions', () => {
  it('offers bond settlement actions before supplementary details are expanded', async () => {
    const wrapper = mount(BondsView, { props: { transport: fixtureTransport() }, global: { stubs } })
    await flushPromises()
    const holdings = card(wrapper, '持仓债券').get('.holding-list')
    const toggle = holdings.get('button[aria-expanded="false"]')
    expect(button(holdings, '管理持仓').isVisible()).toBe(true)
    expect(holdings.text()).toContain('成本年化回报 XIRR')
    expect(holdings.text()).not.toContain('买入成本（元）')
    await toggle.trigger('click')
    expect(holdings.text()).toContain('买入成本（元）')
    expect(button(holdings, '管理持仓').isVisible()).toBe(true)
    expect(holdings.text()).not.toContain('归档需要预览和确认')
    wrapper.unmount()
  })

  for (const page of pages) it(`${page.title}: add and row edit open the matching holding draft`, async () => {
    const wrapper = mount(page.view, { props: { transport: fixtureTransport() }, global: { stubs } })
    await flushPromises()
    const tabs = wrapper.findAll('.asset-tabs [role="tab"]')
    expect(tabs).toHaveLength(page.view === GoldView ? 3 : 4)
    for (const tab of tabs) {
      const panel = wrapper.get('#' + tab.attributes('aria-controls'))
      expect(panel.attributes('role')).toBe('tabpanel')
      expect(panel.attributes('aria-labelledby')).toBe(tab.attributes('id'))
    }
    expect(wrapper.findAll('button').some(item => item.text() === '人工确认')).toBe(false)
    const holdings = card(wrapper, page.title)
    await button(holdings, '添加持仓').trigger('click')
    expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'holding-add' })
    await wrapper.getComponent(ManualConfirmationDrawer).vm.$emit('update:modelValue', false)
    const manage = button(holdings, '管理持仓')
    expect(manage.attributes('aria-label')).toBe('管理持仓，' + page.holding.asset_code)
    await manage.trigger('click')
    expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'holding-edit', holdingId: page.holding.holding_id })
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
        await row.get('td.dca-actions-column button[aria-label="删除计划"]').trigger('click')
        expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({
          kind: 'dca-remove', planId: wire.assets.equity.data.dca_plans[0]!.plan_id,
        })
      }
      wrapper.unmount()
    }
  })

  it('blocks a new close while a cash confirmation is uncertain and exposes a saved close lookup reactively', async () => {
    const wrapper = mount(ManualControls, { props: { module: 'equity', contextual: true, transport: fixtureTransport() },
      global: { stubs: { ManualConfirmationDrawer: {
        props: ['initialAction'], template: '<div><slot name="actions" :disabled="false" /></div>',
      } } } })
    const row = holding(wire.assets.equity.data.holdings[0])
    expect(wrapper.text()).not.toContain('查询未确认的清仓结果')
    draftMemory.set('manual:cash:2026-11:holding-add:new', { pending: true })
    wrapper.vm.manageHolding(row)
    await flushPromises()
    await button(wrapper.get('[aria-label="持仓操作"]'), '清仓并删除').trigger('click')
    expect(wrapper.text()).toContain('此前的人工确认结果')
    expect(wrapper.findComponent({ name: 'InvestmentSettlementForm' }).exists()).toBe(false)
    draftMemory.delete('manual:cash:2026-11:holding-add:new')
    draftMemory.set('investment-close:equity', { pending: { body: { candidate: { changes: [{ holding_id: 'other-fund' }] } } } })
    unresolvedMutations.add('close-lost-reply')
    wrapper.vm.manageHolding(row)
    await flushPromises()
    expect(wrapper.text()).toContain('查询未确认的清仓结果')
    expect(wrapper.getComponent(ManualConfirmationDrawer).props('initialAction')).toEqual({ kind: 'holding-edit', holdingId: row.holding_id })
    expect(button(wrapper.get('[aria-label="持仓操作"]'), '清仓并删除').attributes('disabled')).toBeDefined()
    draftMemory.delete('investment-close:equity')
    unresolvedMutations.delete('close-lost-reply')
    wrapper.unmount()
  })

  it('labels holding figures and aligns the DCA numeric header with its numeric values', async () => {
    const wrapper = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs } })
    await flushPromises()
    const holdings = card(wrapper, '持仓基金')
    for (const title of ['份额', '总成本', '当前市值', '浮动盈亏', '浮动收益率']) {
      const label = holdings.findAll('.holding-row dt').find(item => item.text() === title)
      expect(label?.element.nextElementSibling?.matches('dd')).toBe(true)
    }
    await wrapper.get('[data-tab="dca"]').trigger('click')
    const dca = card(wrapper, '定投计划')
    expect(dca.findAll('thead th').find(item => item.text() === '每期金额')?.classes()).toContain('numeric')
    wrapper.unmount()
  })
})
