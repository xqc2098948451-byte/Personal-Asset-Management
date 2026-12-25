import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'

describe('fund pool readable rows', () => {
  it('shows ten rows, one share code and a fund name without candidate calculation data', async () => {
    const transport = fixtureTransport(), w = mount(EquityView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } }); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    const rows = () => w.findAll('.pool-table tbody tr')
    expect(rows()).toHaveLength(10)
    expect(w.get('.pool-table thead').text()).not.toContain('候选净值')
    expect(rows()[0]!.get('th[scope="row"]').text()).toContain('博时标普500ETF联接C')
    expect(rows()[0]!.get('th small').text()).toBe('006075')
    expect(rows().some(r => /主基金 \d{6}/.test(r.find('th').text()))).toBe(false)
    const first = rows()[0]!.find('th').text(), reads = transport.calls.length
    await w.get('[aria-label="基金池分页"]').findAll('button')[1]!.trigger('click')
    expect(rows()).toHaveLength(4); expect(rows()[0]!.find('th').text()).not.toBe(first)
    expect(w.get('[aria-label="基金池分页"]').findAll('button')[1]!.attributes('disabled')).toBeDefined()
    expect(transport.calls).toHaveLength(reads)
    await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
    expect(w.text()).toContain('第 1 页')
    const limited = rows().find(r => r.get('th small').text() === '000834')!
    expect(limited.text()).toContain('申购限额：100元（人民币）')
    expect(w.get('.pool-table').text()).not.toContain('CURRENCY_AMOUNT')
    w.unmount()
  })
})
