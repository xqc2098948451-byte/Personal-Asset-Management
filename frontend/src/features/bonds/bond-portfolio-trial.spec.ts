import { describe,it,expect,vi } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import BondPortfolioTrial from './BondPortfolioTrial.vue'
const context={context_hash:'frozen',run_id:'run',as_of:'2026-11-08',benchmark:'0.02',missing_holdings:[],holdings:[{code:'T',units:'1'}],instruments:[{code:'T',name:'合成债券',buy:'100.5',sell:'99.5'}],basis:'QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY'}
const rollingCandidate = { code: 'T', name: '合成短端国债', bond_type: 'TREASURY', buy_price: '100.5', maturity_date: '2028-04-30',
  remaining_years: '1.48', buy_ytm: '0.022', modified_duration: '1.42', same_quarter_overlap: false }
const overlappingCandidate = { ...rollingCandidate, code: 'O', name: '合成短端国开债', bond_type: 'CDB', same_quarter_overlap: true }
const ridingCandidate = { code: 'R', name: '合成骑乘国开债', bond_type: 'CDB', buy_price: '101.25', maturity_date: '2030-11-08',
  remaining_years: '4', buy_ytm: '0.024', modified_duration: '3.6', curve_roll_yield: '0.001', estimated_roll_return: '0.0036', estimated_1y_total_return: '0.0276' }
const recommendations = { curve_date: '2026-11-06', curve_basis: 'PREVIOUS_CLOSE_SHAPE', rolling: [rollingCandidate, overlappingCandidate],
  riding: [ridingCandidate], riding_status: 'READY', riding_reason: null,
  steepest_segments: [{ curve_id: 'CYCC021', from_years: '3', to_years: '5', annual_slope: '0.001' }] }
const contextWithRecommendations = { ...context, curve_date: recommendations.curve_date, curve_basis: recommendations.curve_basis,
  instruments: [...context.instruments, {code:'R',name:ridingCandidate.name,buy:ridingCandidate.buy_price,sell:'100.25'}], recommendations }
describe('temporary bond portfolio trial',()=>{
 it('shows the intraday curve basis, short-end ranking and one-year riding estimates, and fills the first blank row', async () => {
  const request = vi.fn().mockResolvedValue({ data: contextWithRecommendations })
  const rolloverDraft = { code: 'OLD', name: '合成到期券', amount: '90500.00', maturityDate: '2027-05-15' }
  const wrapper = mount(BondPortfolioTrial, { props: { transport: { request }, active: true, rolloverDraft } })
  await flushPromises()
  expect(wrapper.get('.trial-curve-basis').text()).toBe('盘中估算：锚定今日报价，骑乘斜率暂用上一交易日收盘曲线（2026-11-06），18:00 后自动切当日曲线。')
  const panel = wrapper.get('[aria-label="滚动与骑乘候选推荐"]')
  expect(panel.get('[data-tab=rolling]').text()).toBe('短端滚动（≤1.5 年）')
  const rolling = panel.findAll('tbody tr')
  expect(rolling[0]!.get('.bond-identity').findAll('strong,small').map(node => node.text())).toEqual(['合成短端国债', 'T'])
  expect(rolling[0]!.get('th > small').text()).toBe('国债')
  expect(rolling[0]!.findAll('td').map(node => node.text())).toEqual(['1.48 年2028-04-30', '2.20 %', '1.42 年', '错峰', '填入试算'])
  expect(rolling[1]!.text()).toContain('同季重叠')
  await rolling[0]!.get('button').trigger('click')
  expect(wrapper.findAll<HTMLInputElement>('.buy-order input').map(node => node.element.value)).toEqual(['T', '900', ''])

  await panel.get('[data-tab=riding]').trigger('click')
  expect(panel.get('[data-tab=riding]').text()).toBe('曲线骑乘甜点')
  expect(panel.get('.read-note').text()).toBe('曲线最陡区间：国开债 3–5 年')
  expect(panel.get('tbody th').text()).toContain(ridingCandidate.name)
  expect(panel.findAll('tbody td').map(node => node.text())).toEqual(['4.00 年2030-11-08', '2.40 %', '+0.36% / +36.0 bp', '2.76 %', '3.60 年', '填入试算'])
  await panel.get('tbody button').trigger('click')
  expect(wrapper.findAll<HTMLInputElement>('.buy-order input').map(node => node.element.value)).toEqual(['T', '900', ''])
  expect(wrapper.get('.trial-budget [role=status]').text()).toContain('不足一份')

  await wrapper.get('.trial-budget button').trigger('click')
  expect(wrapper.emitted('clearRollover')).toHaveLength(1)
  await wrapper.setProps({ rolloverDraft: null })
  await wrapper.get('[data-test=add-trial-buy]').trigger('click')
  await panel.get('tbody button').trigger('click')
  expect(wrapper.findAll<HTMLInputElement>('.buy-order input').slice(-3).map(node => node.element.value)).toEqual(['R', '10', ''])
  wrapper.unmount()
 })
 it.each([
  ['EMPTY', 'CURVE_FLAT_OR_INVERTED', '适用曲线平坦或倒挂'],
  ['UNAVAILABLE', 'CURVE_STALE', '收益率曲线已过期'],
  ['UNAVAILABLE', 'CURVE_UNAVAILABLE', '暂无可用收益率曲线'],
 ])('explains riding status %s and reason %s without hiding rolling candidates', async (riding_status, riding_reason, message) => {
  const request = vi.fn().mockResolvedValue({ data: { ...contextWithRecommendations,
    recommendations: { ...recommendations, riding: [], riding_status, riding_reason },
  } })
  const wrapper = mount(BondPortfolioTrial, { props: { transport: { request }, active: true } })
  await flushPromises()
  const panel = wrapper.get('.trial-recommendations')
  expect(panel.findAll('tbody tr')).toHaveLength(2)
  await panel.get('[data-tab=riding]').trigger('click')
  expect(panel.get('.read-empty').text()).toContain(message)
  expect(panel.find('table').exists()).toBe(false)
  wrapper.unmount()
 })
 it('refreshes an open intraday context once the Beijing close window starts', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date('2026-11-08T09:58:00Z'))
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  const curve = { curve_basis: 'SAME_DAY_CLOSE', curve_date: context.as_of }
  const request = vi.fn().mockResolvedValueOnce({ data: contextWithRecommendations })
    .mockResolvedValueOnce({ data: { ...contextWithRecommendations, ...curve, recommendations: { ...recommendations, ...curve } } })
  const wrapper = mount(BondPortfolioTrial, { props: { transport: { request }, active: true } })
  try {
    await vi.advanceTimersByTimeAsync(60_000)
    expect(request).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(wrapper.get('.trial-curve-basis').text()).toBe('曲线基准：当日收盘 2026-11-08')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(request).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
    visibility.mockRestore()
    vi.useRealTimers()
  }
 })
 it('shows the same-day curve date returned for context and scenario', async () => {
  const curve = { curve_basis: 'SAME_DAY_CLOSE', curve_date: context.as_of }
  const metrics = { cost: '100', market_value: '100', cost_xirr: null, cost_reason: null, duration: '1', dv01: '0.01' }
  const request = vi.fn().mockResolvedValueOnce({ data: { ...context, ...curve } }).mockResolvedValueOnce({ data: {
    mode: 'RIDE', as_of: context.as_of, benchmark: context.benchmark, before: metrics, after: metrics,
    purchase_total: '0', sale_total: '0', cash_after: '0', basis: context.basis,
    scenario: { ...curve, state: 'NOT_EVALUATED', reason: 'CURVE_TENOR_OUTSIDE', end: '2027-05-08' },
  } })
  const wrapper = mount(BondPortfolioTrial, { props: { transport: { request }, active: true } })
  await flushPromises()
  expect(wrapper.get('.trial-curve-basis').text()).toBe('曲线基准：当日收盘 2026-11-08')
  await wrapper.get('[data-test=trial-mode]').setValue('RIDE')
  await wrapper.get('[data-test=trial-calculate]').trigger('click')
  await flushPromises()
  expect(wrapper.get('.trial-result .read-note').text()).toBe('曲线基准：当日收盘 2026-11-08')
  wrapper.unmount()
 })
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
