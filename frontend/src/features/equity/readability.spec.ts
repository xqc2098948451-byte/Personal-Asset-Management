import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'

describe('fund pool readable rows', () => {
  it('shows ten rows, one share code and a fund name without candidate calculation data', async () => {
    const transport = fixtureTransport(), w = mount(EquityView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } }); await flushPromises()
    const rows = () => w.findAll('.pool-table tbody tr')
    expect(rows()).toHaveLength(10)
    expect(w.get('.pool-table thead').text()).not.toContain('候选净值')
    expect(rows()[0]!.find('th').find('.fund-name').exists()).toBe(true)
    expect(rows().some(r => /主基金 \d{6}/.test(r.find('th').text()))).toBe(false)
    const first = rows()[0]!.find('th').text(), reads = transport.calls.length
    await w.findAll('button').find(b => b.text() === '下一页')!.trigger('click')
    expect(rows()).toHaveLength(10); expect(rows()[0]!.find('th').text()).not.toBe(first)
    await w.findAll('button').find(b => b.text() === '下一页')!.trigger('click')
    expect(rows()).toHaveLength(1)
    expect(w.findAll('button').find(b => b.text() === '下一页')!.attributes('disabled')).toBeDefined()
    expect(transport.calls).toHaveLength(reads)
    await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
    expect(w.text()).toContain('第 1 页')
    const limited = rows().find(r => r.find('th').text().startsWith('000834'))!
    expect(limited.text()).toContain('申购限额：100元（人民币）')
    expect(w.get('.pool-table').text()).not.toContain('CURRENCY_AMOUNT')
    w.unmount()
  })
})
