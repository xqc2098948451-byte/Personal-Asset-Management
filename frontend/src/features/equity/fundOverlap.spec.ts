import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { expect, it } from 'vitest'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { overlap } from '../../../tests/fixtures/stress'
import FundOverlapPanel from './FundOverlapPanel.vue'
import { decodeOverlap, disclosureBody } from './fundOverlap'

const path='/api/v1/equity/overlap/', valuationDate='2026-01-01'
it('keeps decimals exact, blocks large, unsafe or off-date previews',()=>{
  expect(disclosureBody('{"funds":[{"portfolio_weight":0.1234567890123456789}]}',valuationDate))
    .toEqual({valuation_date:valuationDate,funds:[{portfolio_weight:'0.1234567890123456789'}]})
  for(const source of ['{"funds":[],"valuation_date":"2026-01-02"}','{"funds":[9007199254740993]}',
    JSON.stringify({funds:['重'.repeat(180000)]}),'[]','{']) expect(()=>disclosureBody(source,valuationDate)).toThrow()
  expect(decodeOverlap({status:'READY',unknown_weight:'1E-8'}).unknown_weight).toBe('0.00000001')
  expect(()=>decodeOverlap({status:'READY',unknown_weight:'1.2'})).toThrow()
})
it.each(['DISCLOSURES_MISSING','REJECTED_FUTURE_DISCLOSURE','MANUAL_REVIEW_REQUIRED'])('suppresses unsupported percentages for %s',async status=>{
  const client=fixtureTransport({[path]:{data:{status,unknown_weight:null,disclosed_coverage:'0'}}})
  const w=mount(FundOverlapPanel,{props:{client,valuationDate}})
  await flushPromises()
  expect(w.text()).not.toContain('%')
  expect(client.calls).toEqual([{path,options:{method:'POST',body:{valuation_date:valuationDate}}}])
  w.unmount()
})
it('previews pasted JSON and clears it when the owner changes',async()=>{
  const state=reactive({accountId:1,authenticated:true})
  const client={...fixtureTransport({[path]:{data:overlap}}),state}
  const w=mount(FundOverlapPanel,{props:{client,valuationDate}})
  await flushPromises()
  await w.get('textarea').setValue('{"funds":[]}')
  expect(w.find('table').exists()).toBe(false)
  await w.get('button').trigger('click')
  await flushPromises()
  expect(w.findAll('tbody tr')).toHaveLength(10)
  expect(w.text()).toContain('重合下限 12.00%')
  state.accountId++
  await flushPromises()
  expect(w.get('textarea').element.value).toBe('')
  expect(client.calls.at(-1)?.options).toEqual({method:'POST',body:{valuation_date:valuationDate}})
  w.unmount()
})
