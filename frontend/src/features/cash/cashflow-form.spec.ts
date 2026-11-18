import { mount,flushPromises } from '@vue/test-utils'
import { describe,it,expect,vi,afterEach } from 'vitest'
import CashflowForm from './CashflowForm.vue'
import type { ReadTransport } from '../read/resource'
import { ApiError,draftMemory,unresolvedMutations } from '../../api/client'
const context=(generation=7)=>({schema_version:'cashflow-command-context-v1',data_generation:generation,data:{configured:true,available_plans:[{plan_id:'p',revision_id:'r',fund_code:'017641',amount:'100',active:true,frequency_kind:'DAILY',effective_date:'2026-11-01'}],enabled_plan_ids:['p'],pending_simulation_ids:[]}})
afterEach(()=>{draftMemory.clear();unresolvedMutations.clear()})
describe('formal cash simulation commands',()=>{
 it('retains enable/disable/link/cancel but exposes no manual income or expense inputs',async()=>{
  const w=mount(CashflowForm,{props:{transport:{request:vi.fn().mockResolvedValue(context())}}});await flushPromises()
  for(const kind of ['INCOME','EXPENSE','BASELINE','SALARY','BALANCE_CHECK'])expect(w.find(`option[value="${kind}"]`).exists()).toBe(false)
  for(const kind of ['SIMULATION_PLAN','DISABLE_SIMULATION_PLAN','RECONCILE_INVESTMENT','CANCEL_SIMULATION'])expect(w.find(`option[value="${kind}"]`).exists()).toBe(true)
  expect(w.find('[aria-label="金额（元）"]').exists()).toBe(false);w.unmount()
 })
 it('preserves the exact original request after an unknown result even if the generation changes',async()=>{
  let attempts=0,generation=7
  const request=vi.fn(async(path:string,options?:unknown)=>{void options;if(path.endsWith('/command-context/'))return context(generation);if(++attempts===1)throw new Error('network');return {schema_version:'cashflow-command-v1',data:{id:'saved',kind:'SIMULATED_INVESTMENT'},data_generation:8}})
  const w=mount(CashflowForm,{props:{transport:{request} as ReadTransport}});await flushPromises()
  await w.get('[aria-label="现金记录类型"]').setValue('SIMULATED_INVESTMENT');await w.get('[aria-label="既有定投计划"]').setValue('p');await w.get('[aria-label="业务日期"]').setValue('2026-11-03')
  await w.get('form').trigger('submit');await flushPromises();expect(w.text()).toContain('重试原请求')
  generation=9;await w.get('[data-cash-context-refresh]').trigger('click');await flushPromises();await w.get('form').trigger('submit');await flushPromises()
  const posts=request.mock.calls.filter(([path])=>path.endsWith('/events/'));expect(posts[0]).toEqual(posts[1]);expect(w.emitted('saved')).toHaveLength(1);w.unmount()
 })
 it('retains the dated note draft while command metadata refreshes',async()=>{
  const w=mount(CashflowForm,{props:{transport:{request:vi.fn().mockResolvedValue(context())}}});await flushPromises()
  await w.get('[aria-label="现金记录备注"]').setValue('核对草稿');await w.get('[data-cash-context-refresh]').trigger('click');await flushPromises()
  expect(w.get<HTMLInputElement>('[aria-label="现金记录备注"]').element.value).toBe('核对草稿');w.unmount()
 })
 it('retains the original command when a retry is rejected before reaching the cash ledger', async () => {
  let attempts = 0
  const request = vi.fn(async (path: string, options?: unknown) => {
   void options
   if (path.endsWith('/command-context/')) return context()
   if (++attempts === 1) throw new Error('response lost')
   if (attempts === 2) throw new ApiError(403, 'CSRF_FAILED')
   return {schema_version:'cashflow-command-v1',data:{id:'saved',kind:'SIMULATED_INVESTMENT'},data_generation:8}
  })
  const wrapper = mount(CashflowForm, { props: { transport: { request } as ReadTransport } })
  try {
   await flushPromises()
   await wrapper.get('[aria-label="现金记录类型"]').setValue('SIMULATED_INVESTMENT')
   await wrapper.get('[aria-label="既有定投计划"]').setValue('p')
   for (let i = 0; i < 3; i++) {
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    if (i < 2) expect(wrapper.text()).toContain('重试原请求')
   }
   const posts = request.mock.calls.filter(([path]) => path.endsWith('/events/'))
   expect(posts).toEqual([posts[0], posts[0], posts[0]])
   expect(wrapper.emitted('saved')).toHaveLength(1)
  } finally { wrapper.unmount() }
 })
})
