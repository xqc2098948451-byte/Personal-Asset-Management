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
  const view = mount(PortfolioTrial,{props:{client:client as unknown as ApiClient,version:wire.assets.overview.strategy_version_id}})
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
  expect(transport.calls.map(c=>c.path)).toEqual([root+'current',root+'resolved'])
  expect(view.text()).toContain('未读')
  await view.get('button').trigger('click')
  expect(view.text()).not.toContain('未读')
  client.state.accountId=102
  await flushPromises()
  expect(view.text()).toContain('未读')
  expect(view.find('ol').exists()).toBe(false)
  view.unmount()
  localStorage.removeItem('pam:risk:last-seen:101')
})
