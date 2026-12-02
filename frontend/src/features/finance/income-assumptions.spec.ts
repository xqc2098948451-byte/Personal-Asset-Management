import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import FinancialState from './FinancialState.vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import type { ManualTransport } from '../manual/types'

const payload = {as_of:'2026-11-09',liabilities_confirmed:false,liabilities:[],include_cash:true,include_bonds:true,
  salary_minor:100000,salary_day:10,salary_in_balance:null,salary_balance_month:null,
  monthly_dca_minor:null,remaining_dca_minor:null,remaining_dca_month:'2026-11'}
const row = (value:unknown=payload,id='initial')=>({data:{id,payload:value,content_hash:'synthetic',base_generation:2},data_generation:2})
const salary = (wrapper:ReturnType<typeof mount>)=>wrapper.findAll('input').find(input=>input.element.closest('label')?.textContent?.includes('预计月工资'))!
const salaryDay = (wrapper:ReturnType<typeof mount>)=>wrapper.findAll('input').find(input=>input.element.closest('label')?.textContent?.includes('每月发薪日'))!
const mountIncome = (request:ManualTransport['request'])=>mount(FinancialState,{props:{transport:{request},section:'assumptions'}})

beforeEach(()=>{draftMemory.clear();unresolvedMutations.clear()})
afterEach(()=>{vi.useRealTimers()})

describe('global income assumptions placement',()=>{
  it('shows the current published budget beside the income assumptions and distinguishes salary arrival from its plan',async()=>{
    vi.useFakeTimers(); vi.setSystemTime(new Date('2026-11-10T00:00:00Z'))
    const request=vi.fn().mockResolvedValue({...row(),monthly_fixed_expense_minor:10000,published_budget:{
      month:'2026-11',salary_in_balance:false,total_minor:10000,remaining_dca_minor:4000,accrued_dca_minor:7000,application_dca_minor:5000,
    }})
    const w=mountIncome(request);await flushPromises()
    const summary=w.get('[aria-label="本月收支预测"]')
    expect(summary.text()).toContain('预计，尚未到账')
    expect(summary.text()).toContain('860.00 元')
    expect(summary.text()).toContain('40.00 元')
    expect(w.get('a[href*="fixed-expenses"]').text()).toContain('固定支出明细')
    w.unmount()
  })
  it.each([[0, '900.00 元'],[null, '待核验']] as const)('keeps a zero or missing remaining DCA amount distinct',async(remaining, expected)=>{
    const request=vi.fn().mockResolvedValue({...row(),business_date:'2026-02-18',published_budget:{
      month:'2026-02',salary_in_balance:false,total_minor:10000,remaining_dca_minor:remaining,application_dca_minor:5000,
    }})
    const w=mountIncome(request);await flushPromises()
    expect(w.get('[aria-label="本月收支预测"] dl>div:last-child dd').text()).toBe(expected)
    await salaryDay(w).setValue('31')
    expect(w.get('[aria-label="本月收支预测"]').text()).toContain('2 月 28 日')
    w.unmount()
  })
  it('shows salary only in assumptions and never accepts manual DCA budget',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const liability=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    expect(liability.text()).not.toContain('预计月工资')
    const assumptions=mount(FinancialState,{props:{transport:{request},section:'assumptions'}});await flushPromises()
    expect(assumptions.text()).toContain('预计月工资')
    expect(assumptions.text()).not.toContain('预算与到账口径')
    expect(assumptions.text()).not.toContain('添加负债')
    expect(assumptions.text()).not.toContain('常规月定投预算（元）')
    liability.unmount();assumptions.unmount()
  })
})

describe('income assumption autosave and recovery',()=>{
  it('saves the selected salary account before confirming credit against that revision',async()=>{
    vi.useFakeTimers(); vi.setSystemTime(new Date('2026-11-10T00:00:00Z'))
    let state = row()
    const request = vi.fn(async (path: string, options?: { method?: string; body?: unknown }) => {
      if (path.includes('calibration-context')) return { data_generation: state.data_generation, data: { cash_positions: [
        { position_id: 'account', revision_id: 'cash-rev', cash_kind: 'INVESTMENT', storage_label: '工资卡',
          amount: { value: '1000', unit: 'CNY', scale: 2 } },
      ] } }
      if (path.includes('/finance/state/')) {
        if (options?.method === 'POST') state = { ...row((options.body as { payload: unknown }).payload, 'saved'), data_generation: 3 }
        return { ...state, business_date: '2026-11-10' }
      }
      return { data_generation: 4, data: { id: 'payment', amount_minor: 100000, as_of_date: '2026-11-10', kind: 'SALARY',
        generation: 4, financial_revision_id: 'credited', cash_position_revision_id: 'credited-cash' } }
    })
    const w = mountIncome(request as ManualTransport['request']); await flushPromises()
    const account = w.get('select[aria-label="入账现金账户"]')
    expect(w.get('[data-open-payment]').attributes('disabled')).toBeDefined()
    await account.trigger('focusin'); await flushPromises()
    await account.setValue('account')
    await vi.advanceTimersByTimeAsync(900); await flushPromises()
    expect(state.data.payload).toMatchObject({ salary_cash_position_id: 'account' })
    await w.get('[data-open-payment]').trigger('click')
    await w.get('form').trigger('submit'); await flushPromises()
    const credit = request.mock.calls.find(([path]) => path.includes('/salary/credit/'))
    expect(credit?.[1]?.body).toMatchObject({ base_revision: 'saved', base_generation: 3, cash_revision_id: 'cash-rev' })
    expect(w.emitted('saved')?.at(-1)).toEqual([4])
    w.unmount()
  })

  it('waits 900ms after a valid salary edit and saves without confirming liabilities',async()=>{
    vi.useFakeTimers()
    const submitted:unknown[]=[]
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){submitted.push(options.body);return row((options.body as {payload:unknown}).payload,'saved') as never}
      return row() as never
    }
    const wrapper=mountIncome(request);await flushPromises()
    expect(submitted).toEqual([])
    await salary(wrapper).setValue('2345.67')
    await vi.advanceTimersByTimeAsync(899)
    expect(submitted).toEqual([])
    await vi.advanceTimersByTimeAsync(1);await flushPromises()
    expect(submitted).toMatchObject([{payload:{salary_minor:234567,salary_day:10,liabilities_confirmed:false},base_revision:'initial',base_generation:2}])
    expect(wrapper.text()).toContain('收入假设已自动保存')
    expect(wrapper.find('[data-test="accept-finance"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('restores an unsent draft after leaving the page and resumes its save',async()=>{
    vi.useFakeTimers()
    const submitted:unknown[]=[]
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){submitted.push(options.body);return row((options.body as {payload:unknown}).payload,'saved') as never}
      return row() as never
    }
    const first=mountIncome(request);await flushPromises()
    await salary(first).setValue('3210.09');first.unmount()
    await vi.advanceTimersByTimeAsync(1000)
    expect(submitted).toEqual([])
    const second=mountIncome(request);await flushPromises()
    expect(salary(second).element).toHaveProperty('value','3210.09')
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(submitted).toMatchObject([{payload:{salary_minor:321009}}])
    second.unmount()
  })

  it('retains an invalid amount draft and never sends the previous valid value',async()=>{
    vi.useFakeTimers()
    const submitted:unknown[]=[]
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){submitted.push(options.body);return row() as never}
      return row() as never
    }
    const first=mountIncome(request);await flushPromises()
    await salaryDay(first).setValue('20')
    await salary(first).setValue('12.345')
    await vi.advanceTimersByTimeAsync(900)
    expect(submitted).toEqual([])
    first.unmount()
    const second=mountIncome(request);await flushPromises()
    expect(salary(second).element).toHaveProperty('value','12.345')
    expect(second.text()).toContain('金额最多两位小数')
    second.unmount()
  })

  it('retains the exact unresolved request across leaving and retries it with its original key',async()=>{
    vi.useFakeTimers()
    const submitted:Array<{body:unknown;key:string|undefined}>=[]
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){
        submitted.push({body:structuredClone(options.body),key:options.idempotencyKey})
        if(submitted.length===1)throw new Error('response disconnected')
        return row((options.body as {payload:unknown}).payload,'saved') as never
      }
      return row() as never
    }
    const first=mountIncome(request);await flushPromises()
    await salary(first).setValue('3456.78')
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(first.text()).toContain('保存结果待确认')
    expect(unresolvedMutations.size).toBe(1)
    first.unmount()
    const second=mountIncome(request);await flushPromises()
    expect(salary(second).element.matches(':disabled')).toBe(true)
    expect(second.find('[data-test="rebase-finance"]').exists()).toBe(false)
    await second.get('[data-test="retry-income"]').trigger('click');await flushPromises()
    expect(submitted).toHaveLength(2)
    expect(submitted[1]).toEqual(submitted[0])
    expect(unresolvedMutations.size).toBe(0)
    expect(second.text()).toContain('收入假设已自动保存')
    second.unmount()
  })

  it('rebases only income fields after a liability conflict and requires review before a new request',async()=>{
    vi.useFakeTimers()
    const debt={id:'new-debt',name:'同期负债',principal_minor:50000,payment_minor:1000,first_due:'2026-11-15',count:50,paid_count:0}
    const current={...payload,liabilities_confirmed:true,liabilities:[debt],include_bonds:false,salary_in_balance:true,salary_balance_month:'2026-11'}
    const submitted:Array<{body:unknown;key:string|undefined}>=[]
    let reads=0
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){
        submitted.push({body:structuredClone(options.body),key:options.idempotencyKey})
        if(submitted.length===1)throw new ApiError(409,'STALE_FINANCIAL_REVISION')
        return row((options.body as {payload:unknown}).payload,'saved') as never
      }
      return (++reads===1?row():{...row(current,'concurrent'),data_generation:3}) as never
    }
    const wrapper=mountIncome(request);await flushPromises()
    await salary(wrapper).setValue('4567.89')
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(wrapper.text()).toContain('草稿已保留')
    expect(salary(wrapper).element).toHaveProperty('value','4567.89')
    await wrapper.get('[data-test="rebase-finance"]').trigger('click');await flushPromises()
    await vi.advanceTimersByTimeAsync(900)
    expect(submitted).toHaveLength(1)
    await wrapper.get('[data-test="retry-income"]').trigger('click');await flushPromises()
    expect(submitted[1]?.body).toMatchObject({base_revision:'concurrent',base_generation:3,payload:{salary_minor:456789,
      liabilities_confirmed:true,liabilities:[debt],include_bonds:false,salary_in_balance:true,salary_balance_month:'2026-11'}})
    expect(submitted[1]?.key).not.toBe(submitted[0]?.key)
    wrapper.unmount()
  })

  it('does not restore a cleared account draft from an old mounted page after the session changes',async()=>{
    vi.useFakeTimers()
    const request:ManualTransport['request']=async()=>row() as never
    const first=mountIncome(request);await flushPromises()
    await salary(first).setValue('9876.54')
    // ApiClient clears tab drafts before changing epoch when a different user logs in.
    draftMemory.clear();api.state.sessionEpoch+=1
    await flushPromises();first.unmount()
    const second=mountIncome(request);await flushPromises()
    expect(salary(second).element).toHaveProperty('value','1000.00')
    second.unmount()
  })

  it('revalidates the draft date against the latest revision before allowing a rebased save',async()=>{
    vi.useFakeTimers()
    let reads=0,posts=0
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){posts++;throw new ApiError(409,'STALE_FINANCIAL_REVISION')}
      return (++reads===1?row():{...row({...payload,as_of:'2026-11-10'},'later'),data_generation:3}) as never
    }
    const wrapper=mountIncome(request);await flushPromises()
    await salary(wrapper).setValue('2222.22')
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    await wrapper.get('[data-test="rebase-finance"]').trigger('click');await flushPromises()
    expect(wrapper.text()).toContain('资料日期不能早于当前设置')
    expect(wrapper.get('[data-test="retry-income"]').attributes('disabled')).toBeDefined()
    expect(posts).toBe(1)
    wrapper.unmount()
  })
})
