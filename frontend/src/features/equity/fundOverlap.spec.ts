import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { expect, it } from 'vitest'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { overlap } from '../../../tests/fixtures/stress'
import FundOverlapPanel from './FundOverlapPanel.vue'
import { decodeOverlap, disclosureBody, fundLabel, hasPositiveWeight, marketLabel, pendingLabel } from './fundOverlap'

const valuationDate='2026-01-01'
const disclosures='/api/v1/equity/portfolio-disclosures/'
const readPath=disclosures+'?valuation_date='+valuationDate

it('normalizes scientific zero without accepting out-of-range ratios',()=>{
  for(const raw of ['0E+6','0.0E+3','0e2','0.00E-8','0.000']) {
    const group={index_id:'X',index_name:'X',member_codes:[],market_value_minor:raw,portfolio_weight:raw,holdings:[]}
    const result=decodeOverlap({status:'READY',index_groups:[group]})
    expect(result.index_groups[0]).toMatchObject({market_value_minor:'0',portfolio_weight:'0'})
  }
  for(const raw of ['1E+6','2E-0','1.2','-0.1'])
    expect(()=>decodeOverlap({status:'READY',unknown_weight:raw})).toThrow()
})

it('loads the latest disclosures without a date',async()=>{
  const client=fixtureTransport({[disclosures]:{data:overlap}})
  const w=mount(FundOverlapPanel,{props:{client,valuationDate:null}})
  await flushPromises()
  expect(client.calls).toStrictEqual([{path:disclosures,options:undefined}])
  w.unmount()
})

it('rechecks each valuation run and discloses mixed periods and issuer totals',async()=>{
  const data={...overlap,run_id:'second',disclosures:[{share_code:'016453',
    disclosure:{report_end_date:'2025-09-30'},target_disclosure:{report_end_date:'2025-06-30'}}],
    issuer_groups:[{issuer_id:'alpha',issuer_name:'Alphabet (GOOGL/GOOG)',share_classes:['GOOGL','GOOG'],portfolio_weight:'0.1'}]}
  const client=fixtureTransport({[readPath]:{data}})
  const w=mount(FundOverlapPanel,{props:{client,valuationDate,runId:'first'}})
  await flushPromises()
  expect(w.text()).toContain('披露核验暂不可用')
  await w.setProps({runId:'second'})
  await flushPromises()
  expect(w.text()).toContain('跨期重合下限仅供参考')
  expect(w.text()).toContain('Alphabet (GOOGL/GOOG) 10.00%')
  await w.get('.heading button').trigger('click')
  await flushPromises()
  expect(client.calls).toHaveLength(3)
  w.unmount()
})

it('keeps decimals exact, blocks large, unsafe or off-date previews',()=>{
  expect(disclosureBody('{"funds":[{"portfolio_weight":0.1234567890123456789}]}',valuationDate))
    .toEqual({valuation_date:valuationDate,funds:[{portfolio_weight:'0.1234567890123456789'}]})
  for(const source of ['{"funds":[],"valuation_date":"2026-01-02"}','{"funds":[9007199254740993]}',
    JSON.stringify({funds:['重'.repeat(180000)]}),'[]','{']) expect(()=>disclosureBody(source,valuationDate)).toThrow()
  expect(decodeOverlap({status:'READY',unknown_weight:'1E-8'}).unknown_weight).toBe('0.00000001')
  expect(()=>decodeOverlap({status:'READY',unknown_weight:'1.2'})).toThrow()
})
it.each(['DISCLOSURES_MISSING','REJECTED_FUTURE_DISCLOSURE','MANUAL_REVIEW_REQUIRED'])('suppresses unsupported percentages for %s',async status=>{
  const client=fixtureTransport({[readPath]:{data:{status,unknown_weight:null,disclosed_coverage:'0'}}})
  const w=mount(FundOverlapPanel,{props:{client,valuationDate}})
  await flushPromises()
  expect(w.text()).not.toContain('%')
  expect(client.calls).toStrictEqual([{path:readPath,options:undefined}])
  w.unmount()
})
it('only reads disclosures and reloads when the owner changes',async()=>{
  const state=reactive({accountId:1,authenticated:true})
  const client={...fixtureTransport({[readPath]:{data:overlap}}),state}
  const w=mount(FundOverlapPanel,{props:{client,valuationDate}})
  await flushPromises()
  expect(w.find('.pending').exists()).toBe(false)
  expect(w.find('textarea,input[type=file]').exists()).toBe(false)
  expect(w.findAll('.holdings details')).toHaveLength(5)
  expect(w.get('.concentration').text()).toBe('20.00%')
  expect(w.text()).toContain('重合下限 12.00%')
  expect(w.text()).toContain('代理组（单列）')
  expect(w.text()).not.toContain('手动预览')
  expect(w.get('article h3').text()).toBe('基金重仓重合提醒')
  expect(w.find('.products').exists()).toBe(false)
  expect(w.text()).not.toMatch(/AUTO|MANUAL/)
  state.accountId++
  await flushPromises()
  expect(client.calls).toHaveLength(2)
  expect(client.calls.at(-1)).toStrictEqual({path:readPath,options:undefined})
  w.unmount()
})

it('labels markets, funds and pending states without exposing diagnostic codes',()=>{
  expect(['US','CN','HK','FUND'].map(marketLabel)).toEqual(['美股','A股','港股','基金'])
  expect(fundLabel('563020')).toBe('ETF 563020')
  expect(fundLabel('000307')).toBe('易方达黄金ETF联接A（000307）')
  const [row]=decodeOverlap({status:'PARTIAL', pending_holdings:[{share_code:'A', valuation_pending:false,
    collection_pending:true, coverage_kind:'TARGET_UNAVAILABLE',last_collection_status:'FAILED',
    last_collection_reason:'PORTFOLIO_FAILED'}]}).pending_holdings
  expect(pendingLabel(row!)).toBe('目标 ETF 待采集')
  expect([null,'0','0.000','0.'+'0'.repeat(350)+'1','1'].map(hasPositiveWeight)).toEqual([false,false,false,true,true])
})

it('decodes index baskets and proxy pairs losslessly and rejects malformed evidence',()=>{
  const security={market:'US',security_id:'X'}
  const basket={index_id:'A',index_name:'甲',member_codes:['a'],market_value_minor:'9007199254740993.01',
    portfolio_weight:'0.123456789012345678901',disclosed_coverage:'1E-8',unknown_weight:'0.99999999',
    holdings:[{...security,weight_of_nav:'1E-8'}]}
  const pair={index_a:'A',index_b:'B',overlap_lower_bound:'1E-8',portfolio_common_exposure_lower_bound:'1.23E-10',
    common_securities:[security],member_pair_count:1,member_pair_min:'1E-8',member_pair_max:'1E-8'}
  const fields={index_groups:[basket],index_pairs:[pair],ungrouped_funds:[{share_code:'C',parent_code:null,
    verification_status:'UNVERIFIED',reason:'UNKNOWN_SHARE',index_id:null,index_name:null}]}
  const decoded=decodeOverlap({status:'PARTIAL',...fields,proxy:fields})
  expect(decoded.index_groups[0]).toEqual({...basket,disclosed_coverage:'0.00000001',
    holdings:[{...security,weight_of_nav:'0.00000001'}]})
  expect(decoded.proxy?.index_groups).toEqual(decoded.index_groups)
  expect(decoded.proxy?.index_pairs).toEqual(decoded.index_pairs)
  expect(decoded.proxy?.ungrouped_funds).toEqual(fields.ungrouped_funds)
  expect(decoded.index_pairs[0]).toMatchObject({...pair,overlap_lower_bound:'0.00000001',
    portfolio_common_exposure_lower_bound:'0.000000000123',member_pair_min:'0.00000001',member_pair_max:'0.00000001'})
  for(const invalid of [{index_groups:[{...basket,portfolio_weight:0.25}]},
    {index_groups:[{...basket,market_value_minor:9007199254740992}]},
    {index_pairs:[{...pair,member_pair_count:-1}]},{index_pairs:[{...pair,member_pair_min:'1.01'}]},
    {ungrouped_funds:[{share_code:12}]}])
    expect(()=>decodeOverlap({status:'PARTIAL',proxy:invalid})).toThrow()
})
