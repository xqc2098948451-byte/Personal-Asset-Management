import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi, afterEach } from 'vitest'
import CashflowForm from './CashflowForm.vue'
import { unresolvedMutations } from '../../api/client'

afterEach(() => unresolvedMutations.clear())
const props = { generation: 7, configured: false, plans: [], enabledPlanIds: [], pendingIds: [] }

describe('UDR015 explicit cash input', () => {
  it('keeps blank personal inputs and retains a draft across publication refresh', async () => {
    const request = vi.fn()
    const w = mount(CashflowForm, { props: { ...props, transport: { request } } })
    expect(w.get<HTMLInputElement>('[aria-label="业务日期"]').element.value).toBe('')
    expect(w.get<HTMLInputElement>('[aria-label="金额（元）"]').element.value).toBe('')
    await w.get('[aria-label="金额（元）"]').setValue('123.45')
    await w.setProps({ generation: 8 })
    expect(w.get<HTMLInputElement>('[aria-label="金额（元）"]').element.value).toBe('123.45')
    expect(request).not.toHaveBeenCalled()
    expect(w.get('option[value="SIMULATED_INVESTMENT"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })
  it('sends one explicit dated baseline and preserves the exact request on unknown transport result', async () => {
    const request = vi.fn().mockRejectedValueOnce(new Error('network')).mockResolvedValue({
      schema_version: 'cashflow-command-v1', data: { id: 'saved', kind: 'BASELINE', generation: 8 }, data_generation: 8,
    })
    const w = mount(CashflowForm, { props: { ...props, transport: { request } } })
    await w.get('[aria-label="业务日期"]').setValue('2026-11-03')
    await w.get('[aria-label="金额（元）"]').setValue('123.45')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(w.text()).toContain('重试原请求')
    await w.setProps({ generation: 9 })
    await w.get('form').trigger('submit'); await flushPromises()
    expect(request.mock.calls[0]).toEqual(request.mock.calls[1])
    expect(request.mock.calls[0]![1].body).toMatchObject({ kind: 'BASELINE', as_of_date: '2026-11-03',
      amount: { value: '123.45', unit: 'CNY', scale: 2 }, base_generation: 7 })
    expect(w.emitted('saved')).toHaveLength(1)
    expect(unresolvedMutations.size).toBe(0)
    w.unmount()
  })
})
