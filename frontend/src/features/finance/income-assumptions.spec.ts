import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi } from 'vitest'
import FinancialState from './FinancialState.vue'

describe('global income assumptions placement',()=>{
  it('shows salary only in assumptions and never accepts manual DCA budget',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const liability=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    expect(liability.text()).not.toContain('预计月工资')
    const assumptions=mount(FinancialState,{props:{transport:{request},section:'assumptions'}});await flushPromises()
    expect(assumptions.text()).toContain('预计月工资')
    expect(assumptions.text()).toContain('按已启用定投计划')
    expect(assumptions.text()).not.toContain('添加负债')
    expect(assumptions.text()).not.toContain('常规月定投预算（元）')
    liability.unmount();assumptions.unmount()
  })
})
