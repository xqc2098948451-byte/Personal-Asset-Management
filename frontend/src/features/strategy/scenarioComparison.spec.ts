import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { reactive } from 'vue'
import { expect, it, vi } from 'vitest'
import type { ApiClient } from '../../api/client'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import { comparison } from '../../../tests/fixtures/stress'
import { planFixture } from '../../../tests/fixtures/trial-plan'
import contract from '../../../tests/fixtures/strategy-contract.json'
import OverviewView from '../../views/OverviewView.vue'
import { parseVersion } from './model'
import { planPath } from './trialPlan'
import { decodeScenarios } from './scenarioComparison'
import ScenarioComparison from './ScenarioComparison.vue'
import PortfolioTrial from './PortfolioTrial.vue'
import AllocationWorkbench from './AllocationWorkbench.vue'

const overview=wire.assets.overview
const context={version:overview.strategy_version_id,runId:overview.run_id,dataGeneration:overview.data_generation}
const response={...overview,data:comparison}
it('requires all six distinct scenarios and exact minor values',()=>{
  expect(decodeScenarios(comparison).scenarios[0]?.personal_total_minor).toBe('9007199254740993')
  expect(()=>decodeScenarios({...comparison,scenarios:comparison.scenarios.slice(1)})).toThrow()
  expect(()=>decodeScenarios({...comparison,scenarios:comparison.scenarios.map(row=>({...row,personal_total_minor:1.1}))})).toThrow()
})
it('drops late results and checks returned publication before rendering',async()=>{
  const state=reactive({accountId:1,authenticated:true})
  let finish!:(r:unknown)=>void
  const request=vi.fn().mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve}))
    .mockResolvedValueOnce({...response,run_id:'old'}).mockResolvedValue(response)
  const client={state,request} as unknown as ApiClient
  const w=mount(ScenarioComparison,{props:{...context,client}})
  expect(request).not.toHaveBeenCalled()
  await w.get('button').trigger('click')
  state.accountId++
  finish(response)
  await flushPromises()
  expect(w.find('article').exists()).toBe(false)
  await w.get('button').trigger('click')
  await flushPromises()
  expect(w.text()).toContain('无法核对同批情景')
  await w.get('button').trigger('click')
  await flushPromises()
  expect(w.findAll('article')).toHaveLength(6)
  await w.setProps({dataGeneration:context.dataGeneration+1})
  expect(w.find('article').exists()).toBe(false)
  state.authenticated=false
  await flushPromises()
  expect(w.get('button').attributes('disabled')).toBeDefined()
  w.unmount()
})
it('clears manual, automatic and hypothetical drafts on account changes and logout',async()=>{
  const state=reactive({accountId:1,authenticated:true})
  const client={state,...fixtureTransport({[planPath]:{...overview,data:planFixture()}})} as unknown as ApiClient
  const version={...parseVersion(contract.current.data),id:context.version,schema_version:4 as const}
  const work=mount(AllocationWorkbench,{props:{client,version}})
  const w=mount(PortfolioTrial,{props:{...context,client}})
  await flushPromises()
  for(const change of [()=>state.accountId++,()=>state.authenticated=false]){
    w.vm.applyPlan({bond:'12'})
    await work.get('select').setValue('HYPOTHETICAL_INFLOW')
    await work.get('.plan-controls input').setValue('123')
    change()
    await flushPromises()
    expect(work.find('div.plan-controls input').exists()).toBe(false)
    expect(w.get<HTMLInputElement>('[type=checkbox]').element.checked).toBe(false)
    expect(w.findAll<HTMLInputElement>('.trial-inputs input').every(input=>input.element.value==='')).toBe(true)
  }
  work.unmount()
  w.unmount()
})
it.each(['PARTIAL','UNKNOWN','UNAVAILABLE','UNREPRODUCED','READY'])('guards repayment state %s',async state=>{
  const transport=fixtureTransport({
    '/api/v1/overview/':{...overview,data:{...overview.data,data_status:'FRESH'}},
    '/api/v1/finance/coverage/':{...overview,data:{net_assets:overview.data.personal_total,forecast:{state:state==='UNREPRODUCED'?'READY':state,calculation_reproduced:state!=='UNREPRODUCED',reason:null,payments:[]}}},
  })
  const w=mount(OverviewView,{props:{transport},global:{stubs:{RouterLink:RouterLinkStub,ChartPanel:true}}})
  await flushPromises()
  expect(w.get('.issue-list article:last-child').attributes('data-issue-state')).toBe(state==='READY'?'GREEN':'')
  w.unmount()
})
