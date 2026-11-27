import { describe,it,expect,vi } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import BondPortfolioTrial from './BondPortfolioTrial.vue'
const context={context_hash:'frozen',run_id:'run',as_of:'2026-11-08',benchmark:'0.02',missing_holdings:[],holdings:[{code:'T',units:'1'}],instruments:[{code:'T',name:'合成债券',buy:'100.5',sell:'99.5'}],basis:'QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY'}
describe('temporary bond portfolio trial',()=>{
 it('condenses repeated quote and contract gaps into one note counted by bond', async () => {
  const holdings = ['2604103', '2604104', '2604105', '2604106'].map(code => ({ code, units: '1' }))
  const missing_holdings = holdings.flatMap(({ code }) => [code, `CAPTURED_CONTRACT_MISSING:${code}`])
  const request = vi.fn().mockResolvedValue({ data: { ...context, holdings, missing_holdings } })
  const wrapper = mount(BondPortfolioTrial, { props: { transport: { request }, active: true } })
  await flushPromises()
  expect(wrapper.findAll('p').map(note => note.text()).filter(note => note.includes('空组合'))).toEqual([
    '当前 4 只持仓的有效报价或合同资料待核实，可先从空组合选择资料齐全的债券试算。',
  ])
  expect(wrapper.text()).not.toContain('2604103')
  expect(wrapper.get('[data-test="trial-mode"]').isVisible()).toBe(true)
  wrapper.unmount()
 })
 it('shows the missing-holding guidance without exposing the technical diagnostic',async()=>{
  const request=vi.fn().mockResolvedValue({data:{...context, missing_holdings:['UNKNOWN_REASON:260000']}})
  const wrapper=mount(BondPortfolioTrial,{props:{transport:{request},active:true}})
  await flushPromises()
  expect(wrapper.text()).toContain('可先从空组合选择资料齐全的债券试算')
  expect(wrapper.findAll('summary').map(row=>row.text())).not.toContain('技术依据')
  expect(wrapper.text()).not.toContain('UNKNOWN_REASON')
  wrapper.unmount()
 })
 it('reads a trial context when the trial tab first opens and keeps the draft on return',async()=>{
  const request=vi.fn().mockResolvedValue({data:context})
  const wrapper=mount(BondPortfolioTrial,{props:{transport:{request},active:false}})
  await wrapper.setProps({active:true}); await flushPromises()
  expect(request.mock.calls).toEqual([['/api/v1/bonds/trial/context/']])
  const first = wrapper.get('.read-controls')
  const code = first.get('[data-test="trial-code"]')
  const options = wrapper.findAll('datalist').find(list => list.attributes('id') === code.attributes('list'))!
  expect(options.get('option').attributes('label')).toContain('合成债券 · 买入 100.5 / 卖出 99.5')
  expect(first.findAll('input').map(input => input.element.value)).toEqual(['', '', ''])
  await code.setValue(options.get('option').attributes('value'))
  expect(first.text()).toContain('合成债券')
  await first.get('input[inputmode="decimal"]').setValue('2')
  await wrapper.get('[data-test="add-trial-buy"]').trigger('click')
  expect(wrapper.findAll('[data-test="trial-code"]')).toHaveLength(2)
  await wrapper.findAll('.read-controls')[1]!.get('button').trigger('click')
  expect(wrapper.findAll('[data-test="trial-code"]')).toHaveLength(1)
  await wrapper.get('[data-test="trial-mode"]').setValue('EMPTY')
  await wrapper.setProps({active:false}); await wrapper.setProps({active:true})
  expect(request).toHaveBeenCalledTimes(1)
  expect((wrapper.get('[data-test="trial-mode"]').element as HTMLSelectElement).value).toBe('EMPTY')
  wrapper.unmount()
 })
 it('shows returned portfolio metrics above the detailed before-and-after table', async () => {
  const baseline = { cost: '1000', market_value: '998', cost_xirr: '0.018', cost_reason: null, duration: '3', dv01: '9' }
  const after = { ...baseline, cost_xirr: null, cost_reason: 'SETTLEMENT_DATE_MISSING', duration: '3.54', dv01: '12.34' }
  const request = vi.fn().mockResolvedValueOnce({ data: context }).mockResolvedValueOnce({ data: {
    mode: 'EMPTY', as_of: context.as_of, benchmark: '0.0208', before: baseline, after, purchase_total: '100',
    sale_total: '0', cash_after: '0', basis: context.basis, scenario: null,
  } })
  const wrapper = mount(BondPortfolioTrial, { props: { transport: { request }, active: true } })
  await flushPromises()
  await wrapper.get('[data-test="trial-mode"]').setValue('EMPTY')
  await wrapper.get('[data-test="trial-code"]').setValue('T')
  await wrapper.get('.read-controls input[inputmode="decimal"]').setValue('1')
  await wrapper.get('[data-test="trial-calculate"]').trigger('click'); await flushPromises()
  const result = wrapper.get('.trial-result')
  expect(result.findAll('dl dd').map(row => row.text())).toEqual(['未提供', '2.08 %', '3.54 年', '12.34 元 / 1bp'])
  expect(result.text()).toContain('成本收益率不可评估')
  expect(result.get('details').text()).toContain('1.80 %')
  wrapper.unmount()
 })
 it('resolves a manually entered sale against held and quoted codes', async () => {
  const request = vi.fn().mockResolvedValue({data: {...context, holdings: [...context.holdings, {code:'STALE',units:'2'}]}})
  const wrapper = mount(BondPortfolioTrial, {props:{transport:{request},active:true}})
  await flushPromises()
  await wrapper.get('[data-test="trial-mode"]').setValue('RIDE')
  await wrapper.findAll('button').find(button => button.text() === '添加拟卖出旧券')!.trigger('click')
  const input = wrapper.get('[data-test="trial-sell-code"]'), calculate = wrapper.get('[data-test="trial-calculate"]')
  for (const code of ['UNKNOWN', 'STALE']) {
    await input.setValue(code)
    expect(calculate.element).toHaveProperty('disabled',true)
  }
  await input.setValue('T')
  expect(calculate.element).toHaveProperty('disabled',false)
  await calculate.trigger('click')
  expect(request.mock.calls[1]?.[1].body.trial.sells).toEqual([{code:'T',units:'1'}])
  wrapper.unmount()
 })
 it('only loads on demand and offers three modes without writing positions',async()=>{
  const request=vi.fn().mockResolvedValue({data:context})
  const wrapper=mount(BondPortfolioTrial,{props:{transport:{request}}})
  expect(request).not.toHaveBeenCalled()
  await wrapper.get('[data-test="load-trial"]').trigger('click');await flushPromises()
  expect(wrapper.text()).toContain('五类债券加权基准')
  expect(wrapper.text()).not.toContain('不保存真实持仓')
  await wrapper.get('[data-test="trial-mode"]').setValue('EMPTY')
  const code = wrapper.get('[data-test="trial-code"]')
  await code.setValue('404')
  expect(wrapper.get('[data-test="trial-calculate"]').element).toHaveProperty('disabled', true)
  expect(wrapper.text()).toContain('具有本期买卖报价和合同资料')
  await code.setValue(' T ')
  expect(wrapper.get('[data-test="trial-code"]').element).toHaveProperty('value', 'T')
  await wrapper.get('.read-controls input[inputmode="decimal"]').setValue('2')
  await wrapper.get('[data-test="add-trial-buy"]').trigger('click')
  expect(request).toHaveBeenCalledTimes(1)
  await wrapper.get('[data-test="trial-calculate"]').trigger('click');await flushPromises()
  const call=request.mock.calls[1]
  expect(call?.[0]).toBe('/api/v1/bonds/trial/')
  expect(JSON.stringify(call?.[1])).toContain('"context_hash":"frozen"')
  expect(call?.[1].body.trial.buys).toEqual([{code:'T',units:'2',total:''}])
  expect(JSON.stringify(request.mock.calls)).not.toContain('manual-confirmations/commit')
  wrapper.unmount()
 })
})
