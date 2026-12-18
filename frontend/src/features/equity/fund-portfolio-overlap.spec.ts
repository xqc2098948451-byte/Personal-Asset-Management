import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { fixtureTransport } from '../../../tests/fixtures/read'
import EquityView from '../../views/EquityView.vue'
import FundOverlapPanel from './FundOverlapPanel.vue'

const valuationDate = '2026-12-18'
const route = { share_code:'020602', parent_code:'012344', target_etf_code:'563020' }
const disclosure = { report_end_date:'2026-09-30', published_at:'2026-10-24' }
const pending_holdings = [{ share_code:'161130', valuation_pending:true, collection_pending:true,
  coverage_kind:'DISCLOSURES_MISSING', last_collection_status:'FAILED', last_collection_reason:'PORTFOLIO_NO_REPORT' }]
const data = {
  mode:'AUTO', disclosed_coverage:'0.999999999', reason:'PORTFOLIO_ERROR', status:'PARTIAL', pending_holdings,
  disclosures:[{ ...route, coverage_kind:'ETF_FEEDER', disclosure,
    target_disclosure:{ ...disclosure, published_at:'2026-10-22' },
    fund_holdings:[{ security_id:'563020', weight_of_nav:'0.95555' }], disclosed_coverage:'0.25', unknown_weight:'0.75' }],
  pairs:[
    {fund_a:'A', fund_b:'B', overlap_lower_bound:'0.000'},
    {fund_a:'C', fund_b:'D', overlap_lower_bound:null},
    {fund_a:'E', fund_b:'F', overlap_lower_bound:'0.000000000000000001'},
    { fund_a:'012344', fund_b:'020602', same_parent:true, overlap_lower_bound:'0.25' }],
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
  for (const label of ['持仓穿透与重合度','已穿透 1/2 只','披露覆盖 >99.99%','未补全至 100%',
    '易方达中证红利低波动ETF联接发起式A（020602）','012344','ETF 563020','95.56%','2026-10-24','2026-10-22',
    '同一母基金','易方达纳斯达克100ETF联接（QDII-LOF）A（161130）','待估值 · 待采集','实际穿透底层持仓 Top 10','A股'])
    expect(w.text()).toContain(label)
  expect(w.text()).not.toMatch(/AUTO|MANUAL|FAILED|PORTFOLIO_|名称未提供|ETF_FEEDER/)
  expect(w.findAll('.bar')).toHaveLength(2)
  expect(w.get('.pair').text()).toContain('<0.01%')
  expect(w.get('article details').text()).toContain('其余 1 组暂无已披露重合')
  expect(w.text()).toContain('1 组重合下限未知')
  expect(w.get('.metadata summary').text()).toBe('查看各持仓基金披露明细')
  expect(w.get('section > details:last-child summary').text()).toBe('手动导入已核验披露 JSON（高级）')
  expect(w.findAll('details').every(d => !d.element.open)).toBe(true)
  expect(w.findAll('.holdings tbody tr')).toHaveLength(10)
  await w.get('caption button').trigger('click')
  const last = w.findAll('.holdings tbody tr')[10]!
  expect(last.text()).toContain('证券10')
  await last.get('summary').trigger('click')
  expect(last.get('details').element.open).toBe(true)
  expect(last.text()).toContain('组合贡献 1.50%')
  expect(last.text()).toContain('通过 563020 ETF 穿透')
  expect(last.text()).toContain('易方达中证红利低波动ETF联接发起式A')
  expect(last.text()).toContain('<0.01%')
  await w.get('caption button').trigger('click')
  expect(w.findAll('.holdings tbody tr')).toHaveLength(10)
  w.unmount()
})

it.each(['DISCLOSURES_MISSING','REJECTED_FUTURE_DISCLOSURE','MANUAL_REVIEW_REQUIRED'])('hides all weights on %s', async status => {
  const w = panel(status)
  await flushPromises()
  expect(w.text()).not.toContain('%')
  expect(w.find('.bar').exists()).toBe(false)
  expect(w.text()).not.toMatch(/FAILED|PORTFOLIO_|0\.95555/)
  expect(w.find('table').exists()).toBe(false)
  w.unmount()
})

it('reads pending shares before the first valuation', async () => {
  const path = '/api/v1/equity/portfolio-disclosures/'
  const transport = fixtureTransport({'/api/v1/equity/':null, [path]:{data:{pending_holdings}}})
  const w = mount(EquityView, {props:{transport}})
  await flushPromises()
  expect(transport.calls.filter(c => c.path===path)).toEqual([{path,options:undefined}])
  expect(w.get('#fund-overlap').text()).toContain('易方达纳斯达克100ETF联接（QDII-LOF）A（161130）')
  expect(w.get('#fund-overlap').text()).not.toMatch(/FAILED|PORTFOLIO_/)
  expect(w.get('#fund-overlap').text()).toContain('待估值 · 待采集')
  w.unmount()
})
