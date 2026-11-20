import { describe,it,expect,vi } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import BondPortfolioTrial from './BondPortfolioTrial.vue'
const context={context_hash:'frozen',run_id:'run',as_of:'2026-11-08',benchmark:'0.02',missing_holdings:[],holdings:[{code:'T',units:'1'}],instruments:[{code:'T',name:'合成债券',buy:'100.5',sell:'99.5'}],basis:'QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY'}
describe('temporary bond portfolio trial',()=>{
 it('reads a trial context when the trial tab first opens and keeps the draft on return',async()=>{
  const request=vi.fn().mockResolvedValue({data:context})
  const wrapper=mount(BondPortfolioTrial,{props:{transport:{request},active:false}})
  await wrapper.setProps({active:true}); await flushPromises()
  expect(request.mock.calls).toEqual([['/api/v1/bonds/trial/context/']])
  await wrapper.get('[data-test="trial-mode"]').setValue('EMPTY')
  await wrapper.setProps({active:false}); await wrapper.setProps({active:true})
  expect(request).toHaveBeenCalledTimes(1)
  expect((wrapper.get('[data-test="trial-mode"]').element as HTMLSelectElement).value).toBe('EMPTY')
  wrapper.unmount()
 })
 it('only loads on demand and offers three modes without writing positions',async()=>{
  const request=vi.fn().mockResolvedValue({data:context})
  const wrapper=mount(BondPortfolioTrial,{props:{transport:{request}}})
  expect(request).not.toHaveBeenCalled()
  await wrapper.get('[data-test="load-trial"]').trigger('click');await flushPromises()
  expect(wrapper.text()).toContain('五类债券加权基准')
  expect(wrapper.text()).toContain('报价已含交易费用')
  await wrapper.get('[data-test="trial-mode"]').setValue('EMPTY')
  await wrapper.get('[data-test="add-trial-buy"]').trigger('click')
  await wrapper.get('[data-test="trial-code"]').setValue('T')
  await wrapper.get('[data-test="trial-calculate"]').trigger('click');await flushPromises()
  const call=request.mock.calls[1]
  expect(call?.[0]).toBe('/api/v1/bonds/trial/')
  expect(JSON.stringify(call?.[1])).toContain('"context_hash":"frozen"')
  expect(JSON.stringify(request.mock.calls)).not.toContain('manual-confirmations/commit')
  wrapper.unmount()
 })
})
