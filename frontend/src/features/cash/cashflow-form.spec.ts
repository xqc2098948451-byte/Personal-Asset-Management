import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi, afterEach } from 'vitest'
import CashflowForm from './CashflowForm.vue'
import { draftMemory, unresolvedMutations } from '../../api/client'
import type { ReadTransport } from '../read/resource'

afterEach(() => { unresolvedMutations.clear(); draftMemory.clear() })
const context = (generation = 7, configured = false) => ({ schema_version: 'cashflow-command-context-v1',
  data_generation: generation, data: { configured, available_plans: [], enabled_plan_ids: [], pending_simulation_ids: [] } })

describe('UDR015 explicit cash input', () => {
  it('records baseline then income with current command generation before a valuation refresh', async () => {
    let generation = 11, configured = false
    const request = vi.fn(async (path: string, options?: { body?: Record<string, unknown> }) => {
      if (path.endsWith('/command-context/')) return { schema_version: 'cashflow-command-context-v1',
        data_generation: generation, data: { configured, available_plans: [], enabled_plan_ids: [], pending_simulation_ids: [] } }
      const body = options!.body!
      expect(body.base_generation).toBe(generation)
      generation++; configured = true
      return { schema_version: 'cashflow-command-v1', data: { id: 'saved', kind: body.kind }, data_generation: generation }
    })
    const w = mount(CashflowForm, { props: { transport: { request } as ReadTransport } })
    await flushPromises()
    await w.get('[aria-label="业务日期"]').setValue('2026-11-03')
    await w.get('[aria-label="金额（元）"]').setValue('1000')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(w.get('option[value="INCOME"]').attributes('disabled')).toBeUndefined()
    await w.get('[aria-label="现金记录类型"]').setValue('INCOME')
    await w.get('[aria-label="金额（元）"]').setValue('100')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(w.emitted('saved')).toHaveLength(2)
    expect(generation).toBe(13)
    w.unmount()
  })
  it('keeps blank personal inputs and retains a draft across publication refresh', async () => {
    const request = vi.fn(async () => context())
    const w = mount(CashflowForm, { props: { transport: { request } as ReadTransport } })
    await flushPromises()
    expect(w.get<HTMLInputElement>('[aria-label="业务日期"]').element.value).toBe('')
    expect(w.get<HTMLInputElement>('[aria-label="金额（元）"]').element.value).toBe('')
    await w.get('[aria-label="金额（元）"]').setValue('123.45')
    await w.get('[data-cash-context-refresh]').trigger('click'); await flushPromises()
    expect(w.get<HTMLInputElement>('[aria-label="金额（元）"]').element.value).toBe('123.45')
    expect(request.mock.calls).toHaveLength(2)
    expect(w.get('option[value="SIMULATED_INVESTMENT"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })
  it('sends one explicit dated baseline and preserves the exact request on unknown transport result', async () => {
    let attempts = 0, generation = 7
    const request = vi.fn(async (path: string) => {
      if (path.endsWith('/command-context/')) return context(generation, attempts > 1)
      if (++attempts === 1) throw new Error('network')
      return { schema_version: 'cashflow-command-v1', data: { id: 'saved', kind: 'BASELINE', generation: 8 }, data_generation: 8 }
    })
    const w = mount(CashflowForm, { props: { transport: { request } as ReadTransport } })
    await flushPromises()
    await w.get('[aria-label="业务日期"]').setValue('2026-11-03')
    await w.get('[aria-label="金额（元）"]').setValue('123.45')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(w.text()).toContain('重试原请求')
    generation = 9
    await w.get('[data-cash-context-refresh]').trigger('click'); await flushPromises()
    await w.get('form').trigger('submit'); await flushPromises()
    const posts = (request.mock.calls as unknown as [string, { body: unknown }][]).filter(([path]) => path.endsWith('/events/'))
    expect(posts[0]).toEqual(posts[1])
    expect(posts[0]![1].body).toMatchObject({ kind: 'BASELINE', as_of_date: '2026-11-03',
      amount: { value: '123.45', unit: 'CNY', scale: 2 }, base_generation: 7 })
    expect(w.emitted('saved')).toHaveLength(1)
    expect(unresolvedMutations.size).toBe(0)
    w.unmount()
  })
})
