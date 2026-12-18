import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { fixtureTransport } from '../../../tests/fixtures/read'
import EquityView from '../../views/EquityView.vue'
import FundOverlapPanel from './FundOverlapPanel.vue'

const valuationDate = '2026-12-18'
const route = { share_code:'012345', parent_code:'012344', target_etf_code:'510300' }
const disclosure = { report_end_date:'2026-09-30', published_at:'2026-10-24' }
const pending_holdings = [{ share_code:'009999', valuation_pending:true, collection_pending:true,
  coverage_kind:'DISCLOSURES_MISSING', last_collection_status:'FAILED', last_collection_reason:'NO_REPORT' }]
const data = {
  mode:'AUTO', status:'PARTIAL', pending_holdings,
  disclosures:[{ ...route, coverage_kind:'ETF_FEEDER', disclosure,
    target_disclosure:{ ...disclosure, published_at:'2026-10-22' },
    fund_holdings:[{ security_id:'510300', weight_of_nav:'0.95555' }], disclosed_coverage:'0.25', unknown_weight:'0.75' }],
  pairs:[{ fund_a:'012344', fund_b:'012345', same_parent:true, overlap_lower_bound:'0.25' }],
  look_through:Array.from({length:11}, (_,i) => ({
    market:'CN', security_id:String(i), security_name:'证券'+i, portfolio_weight:'0.015',
    contributions:[{ ...route, portfolio_weight:'0.015', target_weight:'0.95555', target_equity_weight:'1E-8' }],
  })),
}
const panel = (status:string) => mount(FundOverlapPanel, { props:{ valuationDate,
  client:fixtureTransport({'/api/v1/equity/overlap/':{data:{...data,status}}}) } })

it('shows feeder evidence, pending collection, same-parent pairs and all contributions', async () => {
  const w = panel('PARTIAL')
  await flushPromises()
  for (const label of ['AUTO','012345','012344','510300','95.56%','2026-10-24','2026-10-22','同母基金','009999','NO_REPORT'])
    expect(w.text()).toContain(label)
  expect(w.findAll('tbody tr')).toHaveLength(10)
  await w.get('caption button').trigger('click')
  const last = w.findAll('tbody tr')[10]!
  expect(last.text()).toContain('证券10')
  await last.get('summary').trigger('click')
  expect(last.get('details').element.open).toBe(true)
  expect(last.text()).toContain('组合贡献 1.50%')
  expect(last.text()).toContain('<0.01%')
  await w.get('caption button').trigger('click')
  expect(w.findAll('tbody tr')).toHaveLength(10)
  w.unmount()
})

it.each(['DISCLOSURES_MISSING','REJECTED_FUTURE_DISCLOSURE','MANUAL_REVIEW_REQUIRED'])('hides all weights on %s', async status => {
  const w = panel(status)
  await flushPromises()
  expect(w.text()).not.toContain('%')
  expect(w.find('table').exists()).toBe(false)
  w.unmount()
})

it('reads pending shares before the first valuation', async () => {
  const path = '/api/v1/equity/portfolio-disclosures/'
  const transport = fixtureTransport({'/api/v1/equity/':null, [path]:{data:{pending_holdings}}})
  const w = mount(EquityView, {props:{transport}})
  await flushPromises()
  expect(transport.calls.filter(c => c.path===path)).toEqual([{path,options:undefined}])
  expect(w.get('#fund-overlap').text()).toContain('009999')
  expect(w.get('#fund-overlap').text()).toContain('待估值 · 待采集')
  w.unmount()
})
