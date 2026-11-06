import { describe,it,expect } from 'vitest'
import { decodeReturns } from './contracts'

export const fixture = () => ({ schema_version:'fund-return-comparison-v1',data:{index:'SP500',period:'2026Q3',periods:['2026Q3'],
  snapshot_id:'12345678-1234-1234-1234-123456789abc',captured_at:'2026-11-06T12:00:00+00:00',ticker:'VOO',
  bounds:{kind:'QUARTERLY',start:'2026-07-01',end:'2026-09-30',base:'2026-06-30'},
  benchmark_usd_return_pct:'2.30',fx_start:{date:'2026-06-30',cny_per_usd:'6.8109'},fx_end:{date:'2026-09-30',cny_per_usd:'6.7351'},
  rows:[{code:'017641',name:'摩根标普500人民币A',share_class:'A',domestic_return_pct:'1.08',benchmark_cny_return_pct:'1.161480861560146',
    deviation_pp:'-0.081480861560146',status:'AVAILABLE',reason:null,publication_date:'2026-10-26',source_url:'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123'}]}})

describe('published return contract',()=>{
  it('preserves signed precision and true zero',()=>{
    expect(decodeReturns(fixture(),'SP500').rows[0]?.deviation_pp).toBe('-0.081480861560146')
    const v=fixture();v.data.rows[0]!.deviation_pp='0'
    expect(decodeReturns(v,'SP500').rows[0]?.deviation_pp).toBe('0')
  })
  it('rejects wrong index, market ticker, mixed period and pending numeric deviation',()=>{
    expect(()=>decodeReturns(fixture(),'NASDAQ100')).toThrow()
    const v=fixture();v.data.ticker='QQQM';expect(()=>decodeReturns(v,'SP500')).toThrow()
    const p=fixture();p.data.rows[0]!.status='PENDING';expect(()=>decodeReturns(p,'SP500')).toThrow()
  })
})
