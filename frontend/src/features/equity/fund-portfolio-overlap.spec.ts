import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { fixtureTransport } from '../../../tests/fixtures/read'
import EquityView from '../../views/EquityView.vue'
import FundOverlapPanel from './FundOverlapPanel.vue'

const valuationDate = '2026-12-18'
const readPath = '/api/v1/equity/portfolio-disclosures/?valuation_date=' + valuationDate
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
const basket = (id:string,name:string,codes:string[]) => ({
  index_id:id,index_name:name,member_codes:codes,market_value_minor:'500.00',portfolio_weight:'0.5',
  disclosed_coverage:'0.35',unknown_weight:'0.65',holdings:[],
})
const left=['A','B','C'], right=['D','E']
const pair={index_a:'N',index_b:'S',overlap_lower_bound:'0.15',portfolio_common_exposure_lower_bound:'0.075',
  member_pair_count:6,member_pair_min:'0.10',member_pair_max:'0.20',common_securities:[]}
const grouped={
  index_groups:[basket('N','纳斯达克100',left),basket('S','标普500',right)],index_pairs:[pair],
  pairs:left.flatMap(fund_a=>right.map(fund_b=>({fund_a,fund_b,overlap_lower_bound:fund_b==='D'?'0.10':'0.20'}))),
}
const panel = (status:string) => mount(FundOverlapPanel, { props:{ valuationDate,
  client:fixtureTransport({[readPath]:{data:{...data,...grouped,proxy:grouped,status}}}) } })

it('shows feeder evidence, pending collection, same-parent pairs and all contributions', async () => {
  const w = mount(FundOverlapPanel,{props:{valuationDate,client:fixtureTransport({[readPath]:{data}})}})
  await flushPromises()
  for (const label of ['持仓穿透与重合度','已获取 1/2 只','已识别重仓占权益组合 >99.99%','未补全至 100%',
    '易方达中证红利低波动ETF联接发起式A（020602）','012344','ETF 563020','95.56%','2026-10-24','2026-10-22',
    '同一母基金','易方达纳斯达克100ETF联接（QDII-LOF）A（161130）','待估值 · 待采集','实际穿透底层持仓 Top 5','A股'])
    expect(w.text()).toContain(label)
  expect(w.text()).not.toMatch(/AUTO|MANUAL|FAILED|PORTFOLIO_|名称未提供|ETF_FEEDER/)
  expect(w.findAll('.pair .bar')).toHaveLength(2)
  expect(w.get('.pair').text()).toContain('<0.01%')
  expect(w.get('article details').text()).toContain('其余 1 组暂无已披露重合')
  expect(w.text()).toContain('1 组重合下限未知')
  expect(w.get('[aria-haspopup=dialog]').text()).toBe('查看各持仓基金披露明细')
  expect(w.find('dialog.metadata').exists()).toBe(true)
  expect(w.find('textarea,input[type=file]').exists()).toBe(false)
  expect(w.findAll('details').every(d => !d.element.open)).toBe(true)
  expect(w.findAll('.holdings details')).toHaveLength(5)
  await w.get('.holdings button').trigger('click')
  const last = w.findAll('.holdings details')[10]!
  expect(last.text()).toContain('证券10')
  await last.get('summary').trigger('click')
  expect((last.element as HTMLDetailsElement).open).toBe(true)
  expect(last.text()).toContain('组合贡献 1.50%')
  expect(last.text()).toContain('通过 563020 ETF 穿透')
  expect(last.text()).toContain('易方达中证红利低波动ETF联接发起式A')
  expect(last.text()).toContain('<0.01%')
  await w.get('.holdings button').trigger('click')
  expect(w.findAll('.holdings details')).toHaveLength(5)
  w.unmount()
})

it.each(['DISCLOSURES_MISSING','REJECTED_FUTURE_DISCLOSURE','MANUAL_REVIEW_REQUIRED'])('hides all weights on %s', async status => {
  const w = panel(status)
  await flushPromises()
  expect(w.text()).not.toContain('%')
  expect(w.find('article').exists()).toBe(false)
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

it('compresses six comparisons and separates collection from disclosed weight',async()=>{
  const response={...data,...grouped,pending_holdings:[],disclosed_coverage:'0.35',
    disclosures:[...left,...right].map(share_code=>({share_code,disclosure}))}
  const w=mount(FundOverlapPanel,{props:{valuationDate,client:fixtureTransport({[readPath]:{data:response}})}})
  await flushPromises()
  expect(w.get('.heading .pill').text()).toBe('已获取 5/5 只')
  expect(w.get('.note').text()).toContain('已获取全部 5 只持仓基金可用持仓披露，已识别重仓占权益组合 35.00%')
  expect(w.text()).not.toMatch(/全部前十大|已穿透全部/)
  expect(w.get('article h3').text()).toBe('指数间重合提醒')
  expect(w.findAll('.pair')).toHaveLength(1)
  const card=w.get('.pair')
  for(const label of ['纳斯达克100 × 标普500','篮子重合下限 15.00%','组合共同敞口下限 7.50%','5 只基金','6 对可比','10.00% – 20.00%'])
    expect(card.text()).toContain(label)
  expect(card.get('.bar span').attributes('style')).toContain('scaleX(0.15)')
  expect(w.findAll('details').every(d=>!d.element.open)).toBe(true)
  await w.get('.products summary').trigger('click')
  expect(w.get('.products').text()).toContain('纳斯达克100 · 3 只基金')
  await w.get('.raw summary').trigger('click')
  expect(w.findAll('.raw p')).toHaveLength(6)
  w.unmount()
})

it('keeps zero and unavailable baskets separate and unverified funds visible with proxy independent',async()=>{
  const response={...data,...grouped,proxy:grouped,index_groups:[...grouped.index_groups,basket('X','指数三',['F'])],
    index_pairs:[{...pair,overlap_lower_bound:0,portfolio_common_exposure_lower_bound:0},
      {...pair,index_b:'X',overlap_lower_bound:null,portfolio_common_exposure_lower_bound:null,
        member_pair_count:0,member_pair_min:null,member_pair_max:null}],
    ungrouped_funds:[{share_code:'020602',verification_status:'UNVERIFIED',reason:'UNKNOWN_SHARE'}],
    pairs:[...grouped.pairs,{fund_a:'020602',fund_b:'A',overlap_lower_bound:'0.03'}]}
  const w=mount(FundOverlapPanel,{props:{valuationDate,client:fixtureTransport({[readPath]:{data:response}})}})
  await flushPromises()
  const [actual,proxy]=w.findAll('article')
  expect(actual!.get('.pending').text()).toContain('020602')
  expect(actual!.get('.pair').text()).toContain('3.00%')
  expect(actual!.find('.pair.index-card').exists()).toBe(false)
  const [zero,unknown]=actual!.findAll('details')
  expect(zero!.element.open || unknown!.element.open).toBe(false)
  expect(zero!.text()).toContain('标普500 · 0.00%')
  expect(unknown!.text()).toContain('指数三 · 重合下限未知')
  expect(unknown!.text()).not.toContain('%')
  expect(proxy!.get('.pair').text()).toContain('15.00%')
  expect(w.text()).not.toContain('UNKNOWN_SHARE')
  w.unmount()
})

it('uses theme foreground, inset and a visible border on badges',async()=>{
  const source=(await import('./FundOverlapPanel.vue?raw')).default
  const rule=source.match(/\.pill\s*\{([^}]+)\}/)?.[1]?.replace(/\s/g,'')
  for(const token of ['color:var(--pam-text)','background:var(--pam-inset)','border:1pxsolidvar(--pam-border-soft)','font-weight:600'])
    expect(rule).toContain(token)
})
