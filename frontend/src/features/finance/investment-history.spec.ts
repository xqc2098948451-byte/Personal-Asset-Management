import { mount, flushPromises } from '@vue/test-utils'
import { expect, it } from 'vitest'
import InvestmentHistory from './InvestmentHistory.vue'
import type { ReadTransport } from '../read/resource'

it('distinguishes sale cash received, removed principal cost and realized gain', async () => {
  const request = async () => ({ data: { lookup: null, records: [{ id: 'receipt', preview_id: 'preview', content_hash: 'hash',
    module: 'equity', instrument_code: '017641', as_of_date: '2026-11-03', kind: 'SELL', amount: '600',
    removed_cost: '500', realized_pl: '100', interest: '0' }] } })
  const w = mount(InvestmentHistory, { props: { transport: { request } as ReadTransport } })
  await flushPromises()
  expect(w.text()).toContain('017641')
  expect(w.text()).toContain('600.00')
  expect(w.text()).toContain('500.00')
  expect(w.text()).toContain('100.00')
  expect(w.text()).toContain('本金回收不等于收益')
  w.unmount()
})
