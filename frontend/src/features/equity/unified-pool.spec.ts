import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'

const mountPage = () => mount(EquityView, { props: { transport: fixtureTransport() },
  global: { stubs: { ManualConfirmationDrawer: true } } })

describe('unified fund pool', () => {
  it('shows only five US columns and one shared latest-period filter bar', async () => {
    const view = mountPage()
    await flushPromises()
    expect(view.get('.pool-table thead').findAll('th').map(node => node.text().replace(/[↕↑↓]/g, '').trim()))
      .toEqual(['基金代码 / 基金名称', '管理人', '基金运作综合费率% / 年', '收益偏差百分点', '当前申购状态 / 限额'])
    expect(view.findAll('[aria-label="基金池筛选"]')).toHaveLength(1)
    expect(view.get('[aria-label="基金池偏差数据"]').findAll('option').map(node => node.text()))
      .toEqual(['最近完整季度', '最近完整年度'])
    expect(view.find('[aria-label="收益对比报告期"]').exists()).toBe(false)
    for (const text of ['官方直销资格', '业务可购状态', '当前可申购证据']) expect(view.text()).not.toContain(text)
    view.unmount()
  })

  it('places the dividend direction in the same pool instead of a second research section', async () => {
    const view = mountPage()
    await flushPromises()
    expect(view.get('[aria-label="基金池指数范围"]').findAll('button').map(button => button.text()))
      .toEqual(['标普500', '纳斯达克100', 'A股红利'])
    expect(view.findAll('h2').map(node => node.text())).not.toContain('A 股红利指数候选')
    view.unmount()
  })
})
