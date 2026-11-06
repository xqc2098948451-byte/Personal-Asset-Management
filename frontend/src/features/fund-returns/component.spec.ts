import { describe,it,expect } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import FundReturnComparison from '../../components/FundReturnComparison.vue'
import actual from './fixtures/accepted-response.json'
import { decodeReturns,type Index } from './contracts'
import type { ReadTransport } from '../read/resource'

describe('actual persisted comparison contract and screen',()=>{
  it('decodes all four actual backend projections, retaining 67 ready and 43 missing',()=>{
    const decoded=actual.map(r=>decodeReturns(r,r.data.index as Index))
    expect(decoded.flatMap(r=>r.rows).filter(r=>r.status==='AVAILABLE')).toHaveLength(67)
    expect(decoded.flatMap(r=>r.rows).filter(r=>r.status==='PENDING')).toHaveLength(43)
  })
  it('shows ten rows per page, keeps an explicit missing-quarter state and changes index safely',async()=>{
    const paths:string[]=[]
    const transport:ReadTransport={request:async<T>(path:string)=>{paths.push(path);const u=new URL(path,'http://localhost'),index=u.searchParams.get('index')
      const period=u.searchParams.get('period')??'2026Q3'
      return structuredClone(actual.find(r=>r.data.index===index&&r.data.period===period)) as T}}
    const view=mount(FundReturnComparison,{props:{transport}})
    await flushPromises()
    expect(view.findAll('tbody tr')).toHaveLength(10)
    expect(view.text()).toContain('可比较 14 / 14')
    const button=(text:string)=>view.findAll('button').find(b=>b.text()===text)!
    await button('下一页').trigger('click');expect(view.findAll('tbody tr')).toHaveLength(4)
    await button('纳斯达克100 · QQQM').trigger('click');await flushPromises()
    expect(view.findAll('tbody tr')).toHaveLength(10)
    expect(view.text()).toContain('可比较 0 / 41')
    expect(view.text()).toContain('美国基准未取得合格的本期NAV总回报')
    await view.get('select[aria-label="收益对比报告期"]').setValue('2025Y');await flushPromises()
    expect(view.text()).toContain('可比较 39 / 41')
    expect(paths).toHaveLength(3)
    view.unmount()
  })
})
