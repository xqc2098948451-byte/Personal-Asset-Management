import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { ApiClient } from '../../api/client'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import { assets, distances } from './allocation'
import PortfolioTrial from './PortfolioTrial.vue'
import RiskTimeline from '../risk/RiskTimeline.vue'
import AllocationWorkbench from './AllocationWorkbench.vue'
import { parseVersion } from './model'
import contract from '../../../tests/fixtures/strategy-contract.json'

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
  await view.get('input').setValue('-1.05')
  expect(client.calls).toHaveLength(0)
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(client.calls[0]).toMatchObject({path, options:{method:'POST',body:{bond:'-1.05'}}})
  expect(view.text()).toContain('超过 75%')
  await view.get('input').setValue('1')
  expect(view.find('.comparison').exists()).toBe(false)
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
  await trial.setProps({version:'new',runId:null,dataGeneration:null})
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('-0.01')
  expect(trial.get('button.action-primary').attributes('disabled')).toBeDefined()
  await trial.setProps({runId:'next',dataGeneration:snapshot.data_generation+1})
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('-0.01')
  expect(trial.get<HTMLInputElement>('input[type=checkbox]').element.checked).toBe(true)
  await trial.get('form').trigger('submit')
  await flushPromises()
  expect(trial.text()).toContain('估值批次已变化')
  await trial.get('.actions button[type=button]').trigger('click')
  expect(trial.get<HTMLInputElement>('input').element.value).toBe('')
  expect(trial.text()).not.toContain('已保留试算草稿')
  workbench.unmount()
  trial.unmount()
})
