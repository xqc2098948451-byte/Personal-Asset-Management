import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { privacyMode } from '../theme/privacy'
import { ApiClient } from '../../api/client'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import { comparisonFixture, planFixture } from '../../../tests/fixtures/trial-plan'
import { coverageComparison, decodePlan, planPath, positiveMinor } from './trialPlan'
import { assets, distances } from './allocation'
import PortfolioTrial from './PortfolioTrial.vue'
import StrategyView from '../../views/StrategyView.vue'
import RiskTimeline from '../risk/RiskTimeline.vue'
import AllocationWorkbench from './AllocationWorkbench.vue'
import { parseVersion } from './model'
import contract from '../../../tests/fixtures/strategy-contract.json'
import template from '../../../tests/fixtures/strategy-v4.json'

it('keeps signed gaps at both boundaries and rounds only for display',()=>{
  expect(distances('1000','0.45','0.5','0.6')).toEqual({amount:'450.00',gap:'50.00',mid:'100.00',pp:'-5.00'})
  expect(distances('1000','0.61','0.5','0.6').gap).toBe('-10.00')
  expect(distances('1000','0.5','0.5','0.6').gap).toBe('0.00')
})

it('renders all seven allocation rows without a capital plan',async()=>{
  const client = fixtureTransport()
  const version = {...parseVersion(contract.current.data),id:wire.assets.overview.strategy_version_id}
  const view = mount(AllocationWorkbench,{props:{version,client:client as unknown as ApiClient}})
  await flushPromises()
  expect(view.findAll('tbody tr')).toHaveLength(7)
  expect(view.text()).toContain('75%')
  view.unmount()
})

it('submits signed decimal text only on demand and invalidates edited results',async()=>{
  const rows = Object.fromEntries(assets.map(k=>[k,{weight:'0.1'}]))
  const before = {personal_total:'100',strategic_base:'70',floor_shortfall:'0',us_share:'0.7',over_cap:false,rows}
  const path = '/api/v1/portfolio/trial/'
  const client = fixtureTransport({[path]:{...wire.assets.overview,data:{before,after:{...before,over_cap:true},floor_delta:'0'}}})
  const view = mount(PortfolioTrial,{props:{client:client as unknown as ApiClient,version:wire.assets.overview.strategy_version_id,
    runId:wire.assets.overview.run_id,dataGeneration:wire.assets.overview.data_generation}})
  const amount = view.get<HTMLInputElement>('.trial-inputs input')
  const previous = privacyMode.value
  try {
    privacyMode.value = true
    await amount.trigger('focus')
    await amount.setValue('-1.05')
    await amount.trigger('blur')
    expect(amount.element.type).toBe('text')
    expect(amount.element.value).toBe('****')
    await amount.trigger('focus')
    expect(amount.element.value).toBe('-1.05')
  } finally { privacyMode.value = previous }
  expect(client.calls).toHaveLength(0)
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(client.calls[0]).toMatchObject({path, options:{method:'POST',body:{bond:'-1.05'}}})
  expect(view.text()).toContain('超过 75%')
  await view.get('input').setValue('1')
  expect(view.find('.comparison').exists()).toBe(false)
  view.unmount()
})

it('离开执行页后清除假设流入临时试算草稿', async () => {
  const overview = { ...wire.assets.overview, strategy_version_id: contract.current.data.id }
  const plan = { ...planFixture(), strategy_version_id: contract.current.data.id, run_id: overview.run_id, data_generation: overview.data_generation }
  const current = { ...contract.current, data: { ...contract.current.data, schema_version: 4, configuration: template } }
  const routes: Record<string, unknown> = {
    '/api/v1/strategies/current/': current,
    '/api/v1/overview/': overview,
    [planPath]: { ...overview, data: plan },
  }
  const client = new ApiClient(async path => {
    const url = String(path)
    const body = url in routes ? routes[url] : url.includes('?') ? contract.history : {}
    return new Response(JSON.stringify(body), { status: url in routes || url.includes('?') ? 200 : 404 })
  })
  const version = { ...parseVersion(contract.current.data), id: contract.current.data.id, schema_version: 4 as const }
  const strategyView = mount(StrategyView, { props: { client } })
  await flushPromises()
  await strategyView.get('[data-strategy-tab="execution"]').trigger('click')
  await flushPromises()
  expect(strategyView.find('.workbench').exists()).toBe(false)
  strategyView.unmount()

  const view = mount(AllocationWorkbench, { props: { client, version, visible: true } })
  await flushPromises()
  await view.get('.plan-controls select').setValue('HYPOTHETICAL_INFLOW')
  await view.get('.plan-controls input').setValue('1000')
  await view.setProps({ visible: false })
  await view.setProps({ visible: true })
  await flushPromises()
  expect((view.get('.plan-controls select').element as HTMLSelectElement).value).toBe('EXISTING_CASH')
  expect(view.text()).not.toContain('假设流入 H')
  expect(view.get<HTMLInputElement>('.plan-controls input').element.value).toBe('3.00')
  await view.get('.plan-controls select').setValue('HYPOTHETICAL_INFLOW')
  expect(view.get<HTMLInputElement>('.plan-controls input').element.value).toBe('')
  view.unmount()
})

it('折叠标题区分配置范围和单笔持仓', async () => {
  const client = fixtureTransport({ '/api/v1/risk/?current_or_resolved=current': wire.assets.risk })
  const view = mount(RiskTimeline, { props: { client, open: true } })
  await flushPromises()
  const titles = view.findAll('details summary').map(row => row.text())
  for (const asset of ['债券', '股票', '黄金', 'S&P 500', 'Nasdaq 100']) {
    expect(titles.some(title => title.startsWith(asset))).toBe(true)
  }
  expect(titles.filter(title => /^持仓 · [a-f0-9]{6}/.test(title))).toHaveLength(2)
  view.unmount()
})

it('limits risk reads to the two owner endpoints and isolates seen markers',async()=>{
  const root='/api/v1/risk/?current_or_resolved='
  const transport=fixtureTransport({[root+'current']:wire.assets.risk,[root+'resolved']:wire.assets.resolved})
  const client=new ApiClient()
  client.request=transport.request
  client.state.accountId=101
  const view=mount(RiskTimeline,{props:{client}})
  await flushPromises()
  expect(transport.calls.map(c=>c.path)).toEqual([root+'current'])
  expect(view.text()).toContain('未读')
  await view.get('button').trigger('click')
  await flushPromises()
  expect(transport.calls.map(c=>c.path)).toEqual([root+'current',root+'resolved'])
  expect(view.text()).not.toContain('未读')
  client.state.accountId=102
  await flushPromises()
  expect(view.text()).toContain('未读')
  expect(view.find('ol').exists()).toBe(false)
  view.unmount()
  localStorage.removeItem('pam:risk:last-seen:101')
})

it('balances only executable purchases and invalidates the result but retains the draft on a new generation',async()=>{
  const snapshot = wire.assets.overview
  const version = {...parseVersion(contract.current.data),id:snapshot.strategy_version_id,schema_version:4 as const}
  const plan = {buy_minor:{equity:300,bond:50,gold:1},equity_minor:{sp500:200,nasdaq100:80,china_low_vol_dividend:20},
    q1_minor:{sp500:55},unallocated_minor:94}
  const capital = {...snapshot,data:{assessment_id:'assessment',current:true,can_confirm:false,phase:'ACTIVE',
    report:{floor:{state:'UNKNOWN'},plan,tactical_reserved_minor:0}}}
  const rows = Object.fromEntries(assets.map(k=>[k,{weight:'0.1',boundary_gap:'1.23'}]))
  const before = {personal_total:'100',strategic_base:'70',floor_shortfall:'0',us_share:'0.7',over_cap:false,rows}
  const path = '/api/v1/portfolio/trial/'
  const transport = fixtureTransport({'/api/v1/strategies/capital/':capital,[path]:{...snapshot,data:{before,after:before,floor_delta:'0'}}})
  const client = transport as unknown as ApiClient
  const workbench = mount(AllocationWorkbench,{props:{client,version}})
  await flushPromises()
  expect(workbench.findAll('.budget-tiles dd').map(tile=>tile.text())).toEqual(['5.00','3.51','0.55','0.94'])
  await workbench.get('.budget .action-primary').trigger('click')
  const values = workbench.emitted<[Record<string,string>]>('apply-plan')![0]![0]
  expect(values).toEqual({sp500:'2.00',nasdaq100:'0.80',china_low_vol_dividend:'0.20',bond:'0.50',gold:'0.01',cash:'-3.51'})
  const trial = mount(PortfolioTrial,{attachTo:document.body,props:{client,version:version.id,runId:snapshot.run_id,dataGeneration:snapshot.data_generation}})
  expect(trial.get('form').isVisible()).toBe(false)
  trial.vm.applyPlan(values)
  await flushPromises()
  expect(trial.get('form').isVisible()).toBe(true)
  expect(trial.get('.prompt').text()).toContain('尚未计算')
  expect(transport.calls.some(call=>call.path===path)).toBe(false)
  await trial.get('input').setValue('-0.01')
  await trial.get('form').trigger('submit')
  await flushPromises()
  expect(transport.calls.at(-1)).toMatchObject({path,options:{body:{cash:'-3.00'}}})
  expect(trial.text()).toContain('边界缺口 1.23')
  expect(trial.text()).toContain('净外部变动 0.00')
  await trial.setProps({dataGeneration:snapshot.data_generation+1})
  expect(trial.find('.comparison').exists()).toBe(false)
  expect(trial.text()).toContain('估值基线已更新，已保留试算草稿，请核对后重新计算')
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('-0.01')
  expect(trial.get<HTMLInputElement>('input[type=checkbox]').element.checked).toBe(true)
  await trial.setProps({version:'new',runId:null,dataGeneration:null})
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('')
  await trial.get('input').setValue('12')
  expect(trial.get('button.action-primary').attributes('disabled')).toBeDefined()
  await trial.setProps({runId:'next',dataGeneration:snapshot.data_generation+1})
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('')
  expect(trial.get<HTMLInputElement>('input[type=checkbox]').element.checked).toBe(false)
  await trial.get('form').trigger('submit')
  await flushPromises()
  expect(trial.text()).toContain('估值批次已变化')
  await trial.get('.actions button[type=button]').trigger('click')
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('')
  expect(trial.text()).not.toContain('已保留试算草稿')
  workbench.unmount()
  trial.unmount()
})

it('checks exact cents, strips unknown fields and rejects inconsistent handoffs',()=>{
  expect(positiveMinor('90071992547409.93')).toBe(9007199254740993n)
  for (const v of ['0','-1','0.001','1e2','']) expect(positiveMinor(v)).toBeNull()
  expect(decodePlan({...planFixture(),extra:1})).not.toHaveProperty('extra')
  expect(()=>decodePlan({...planFixture(),executable_minor:299})).toThrow()
  expect(()=>decodePlan({...planFixture(),hypothetical_inflow_minor:9007199254740992})).toThrow()
  expect(coverageComparison(undefined)).toBeNull()
  expect(coverageComparison(comparisonFixture)?.baseline.earliest_shortfall_minor).toBeNull()
  expect(()=>coverageComparison({...comparisonFixture,after:{...comparisonFixture.after,state:'MAYBE'}})).toThrow()
})

it('uses the returned partial legs and retains the hypothetical cash remainder for coverage',async()=>{
  const overview=wire.assets.overview
  const version={...parseVersion(contract.current.data),id:overview.strategy_version_id,schema_version:4 as const}
  const rows=Object.fromEntries(assets.map(key=>[key,{weight:null}]))
  const before={personal_total:'10',strategic_base:'5',us_share:null,over_cap:null,floor_shortfall:null,rows}
  const path='/api/v1/portfolio/trial/'
  const plan={...overview,data:planFixture()}
  const result={...overview,data:{before,after:before,floor_delta:null,coverage_comparison:{...comparisonFixture}}}
  const transport=fixtureTransport({[planPath]:plan,[path]:result})
  const client=transport as unknown as ApiClient
  const workbench=mount(AllocationWorkbench,{props:{client,version}})
  await flushPromises()
  expect(workbench.text()).toContain('限额归属冲突')
  expect(workbench.get<HTMLInputElement>('.budget input').element.value).toBe('3.00')
  for (const amount of ['0','3.01','1.234']) {
    await workbench.get('.budget input').setValue(amount)
    expect(workbench.get('.budget button').attributes('disabled')).toBeDefined()
  }
  await workbench.get('select').setValue('HYPOTHETICAL_INFLOW')
  const previous = privacyMode.value
  try {
    privacyMode.value = true
    const input = workbench.get<HTMLInputElement>('.plan-controls input')
    await input.trigger('focus')
    await input.setValue('25')
    expect(input.element.type).toBe('text')
    await input.trigger('blur')
    expect(input.element.value).toBe('****')
    await input.trigger('focus')
    expect(input.element.value).toBe('25')
    await workbench.get('select').setValue('EXISTING_CASH')
    const handoff = workbench.get<HTMLInputElement>('.budget input')
    expect(handoff.element.type).toBe('text')
    expect(handoff.element.value).toBe('****')
    await handoff.trigger('focus')
    expect(handoff.element.value).toBe('3.00')
    await workbench.get('select').setValue('HYPOTHETICAL_INFLOW')
    expect(workbench.get<HTMLInputElement>('.plan-controls input').element.value).toBe('')
  } finally { privacyMode.value = previous }
  await workbench.get('.plan-controls input').setValue('10')
  plan.data=planFixture(1000)
  await workbench.get('.plan-controls button').trigger('click')
  await flushPromises()
  await workbench.get('.budget input').setValue('1')
  plan.data=planFixture(1000,100)
  await workbench.get('.budget button').trigger('click')
  await flushPromises()
  expect(transport.calls.at(-1)).toMatchObject({options:{method:'POST',body:{hypothetical_inflow:'10',handoff_amount:'1'}}})
  const trial=mount(PortfolioTrial,{props:{client,version:version.id,runId:overview.run_id,dataGeneration:overview.data_generation}})
  const args=workbench.emitted<Parameters<typeof trial.vm.applyPlan>>('apply-plan')![0]!
  expect(args[0]).toMatchObject({cash:'9.00',sp500:'0.33',bond:'0.67'})
  trial.vm.applyPlan(...args)
  await trial.get('form').trigger('submit')
  await flushPromises()
  expect(transport.calls.at(-1)).toMatchObject({options:{body:{cash:'9.00',include_coverage:true}}})
  expect(trial.text()).toContain('90071992547409.93')
  expect(trial.text()).toContain('2027-02')
  expect(trial.text()).toContain('BOND_BUY_CASHFLOWS_EXCLUDED')
  Object.assign(result.data.coverage_comparison,{after:{state:'UNAVAILABLE',reason:'BOND_SELL_CONTRACTS_UNSPECIFIED',exclusions:[]}})
  await trial.get('input').setValue('-1')
  await trial.get('form').trigger('submit')
  await flushPromises()
  expect(trial.text()).toContain('BOND_SELL_CONTRACTS_UNSPECIFIED')

  trial.unmount()
  workbench.unmount()
})
