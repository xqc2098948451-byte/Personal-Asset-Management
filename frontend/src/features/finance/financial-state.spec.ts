import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi } from 'vitest'
import FinancialState from './FinancialState.vue'

describe('personal financial assumptions', () => {
  it('keeps unknown distinct from explicitly debt free and never saves on read', async () => {
    const request=vi.fn().mockResolvedValue({ data:null,data_generation:2 })
    const wrapper=mount(FinancialState,{props:{transport:{request}}})
    await flushPromises()
    expect(wrapper.text()).toContain('尚未设置')
    expect(wrapper.find('[data-test="debts-confirmed"]').element).toHaveProperty('checked',false)
    expect(request.mock.calls.every(c=>c[1]===undefined)).toBe(true)
    wrapper.unmount()
  })
  it('does not create cash entries and requires a confirmation before saving assumptions',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const wrapper=mount(FinancialState,{props:{transport:{request}}})
    await flushPromises()
    expect(wrapper.get('[data-test="save-finance"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-test="accept-finance"]').setValue(true)
    request.mockImplementationOnce(async (_url,options)=>({data:{id:'synthetic',payload:options.body.payload,content_hash:'a',base_generation:3},data_generation:3}))
    await wrapper.get('[data-test="save-finance"]').trigger('click')
    await flushPromises()
    expect(request.mock.calls[1]?.[0]).toBe('/api/v1/finance/state/')
    expect(JSON.stringify(request.mock.calls)).not.toContain('cash/commands')
    expect(wrapper.text()).toContain('预测设置已保存')
    wrapper.unmount()
  })
})
