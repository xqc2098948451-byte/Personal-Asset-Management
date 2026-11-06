import { describe,it,expect } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import EquityView from '../../views/EquityView.vue'
import actual from './fixtures/accepted-response.json'
import { decodeReturns,type Index } from './contracts'
import type { ReadTransport } from '../read/resource'
import { fixtureTransport } from '../../../tests/fixtures/read'

describe('actual persisted comparison contract and screen',()=>{
  it('decodes all four actual backend projections, retaining 67 ready and 43 missing',()=>{
    const decoded=actual.map(r=>decodeReturns(r,r.data.index as Index))
    expect(decoded.flatMap(r=>r.rows).filter(r=>r.status==='AVAILABLE')).toHaveLength(67)
    expect(decoded.flatMap(r=>r.rows).filter(r=>r.status==='PENDING')).toHaveLength(43)
  })
  it('shows ten rows per page, keeps an explicit missing-quarter state and changes index safely',async()=>{
    const paths:string[]=[],fallback=fixtureTransport()
    const transport:ReadTransport={request:async<T>(path:string)=>{
      if(!path.startsWith('/api/v1/equity/fund-returns/'))return fallback.request<T>(path)
      paths.push(path);const u=new URL(path,'http://localhost'),index=u.searchParams.get('index')
      const period=u.searchParams.get('period')??'2026Q3'
      return structuredClone(actual.find(r=>r.data.index===index&&r.data.period===period)) as T}}
    const view=mount(EquityView,{props:{transport},global:{stubs:{ManualConfirmationDrawer:true}}})
    await flushPromises()
    const table=view.get('.pool-table'),paging=view.get('[aria-label="基金池分页"]')
    expect(table.findAll('tbody tr')).toHaveLength(10)
    expect(view.text()).toContain('可比较 14 / 14')
    const header=table.get('th.pool-return-column')
    await header.get('button').trigger('click')
    expect(header.attributes('aria-sort')).toBe('ascending')
    const expected=[...actual.find(r=>r.data.index==='SP500'&&r.data.period==='2026Q3')!.data.rows].sort((a,b)=>Number(a.deviation_pp)-Number(b.deviation_pp)||a.code.localeCompare(b.code)).map(row=>row.code)
    expect(table.findAll('tbody th').map(row=>row.element.firstChild?.textContent?.trim())).toEqual(expected.slice(0,10))
    await paging.findAll('button')[1]!.trigger('click');expect(table.findAll('tbody tr')).toHaveLength(4)
    expect(table.findAll('tbody th').map(row=>row.element.firstChild?.textContent?.trim())).toEqual(expected.slice(10))
    await view.get('th.pool-fee-column button').trigger('click');await flushPromises()
    expect(header.attributes('aria-sort')).toBe('none')
    await view.get('[aria-label="基金池申购状态"]').setValue('LIMITED');await flushPromises()
    expect(table.findAll('tbody tr').every(row=>row.get('td.pool-return-column').text().trim().startsWith('—')===false)).toBe(true)
    await view.get('[aria-label="基金池申购状态"]').setValue('ALL')
    await view.get('[aria-label="基金池指数范围"]').findAll('button')[1]!.trigger('click');await flushPromises()
    expect(table.findAll('tbody tr')).toHaveLength(10)
    expect(view.text()).toContain('可比较 0 / 41')
    expect(view.text()).toContain('美国基准未取得合格的本期NAV总回报')
    await view.get('select[aria-label="收益对比报告期"]').setValue('2025Y');await flushPromises()
    expect(view.text()).toContain('可比较 39 / 41')
    expect(paths).toHaveLength(3)
    view.unmount()
  })
  it('shares the pool index, summarizes its benchmark and keeps missing data out of the deviation ranking',async()=>{
    const fallback=fixtureTransport(),paths:string[]=[]
    let release:(()=>void)|undefined
    const blocked=new Promise<void>(resolve=>{release=resolve})
    const transport:ReadTransport={request:async<T>(path:string)=>{
      if(!path.startsWith('/api/v1/equity/fund-returns/'))return fallback.request<T>(path)
      paths.push(path)
      const u=new URL(path,'http://localhost'),index=u.searchParams.get('index'),period=u.searchParams.get('period')??'2026Q3'
      if(index==='NASDAQ100')await blocked
      return structuredClone(actual.find(r=>r.data.index===index&&r.data.period===period)) as T
    }}
    const view=mount(EquityView,{props:{transport},global:{stubs:{ManualConfirmationDrawer:true}}})
    await flushPromises()
    const pool=view.findAll('section.common-card').find(card=>card.findAll('h2').some(title=>title.text()==='基金池'))!
    const comparison=view.get('[aria-label="基金收益对比"]')
    expect(comparison.element.closest('.common-card')).toBe(pool.element)
    expect(view.find('[aria-label="收益对比指数"]').exists()).toBe(false)
    expect(comparison.find('table').exists()).toBe(false)
    expect(pool.findAll('table')).toHaveLength(1)
    expect(pool.get('.pool-table thead').text()).toContain('收益偏差（百分点）')
    expect(pool.get('.pool-table thead').text()).not.toMatch(/人民币净值增长率|报告发布日期|人民币总回报/)
    expect(comparison.text()).toContain('标普500（VOO）')
    expect(comparison.text()).toContain('本期基准人民币总回报：1.16 %')
    expect(comparison.findAll('a')).toHaveLength(0)
    await comparison.get('select[aria-label="收益对比报告期"]').setValue('2025Y');await flushPromises()
    await pool.get('[aria-label="基金池指数范围"]').findAll('button')[1]!.trigger('click');await flushPromises()
    expect(comparison.text()).toContain('纳斯达克100（QQQM）')
    expect(comparison.text()).not.toContain('1.16 %')
    expect(pool.get('td.pool-return-column').text()).toContain('—')
    expect((comparison.get('select[aria-label="收益对比报告期"]').element as HTMLSelectElement).value).toBe('')
    release!();await flushPromises()
    expect(paths.at(-1)).toBe('/api/v1/equity/fund-returns/?index=NASDAQ100')
    expect(comparison.text()).toContain('可比较 0 / 41')
    expect(pool.get('td.pool-return-column').text()).toContain('美国基准未取得合格的本期NAV总回报')
    expect(comparison.text()).toContain('本期基准人民币总回报：未提供')
    view.unmount()
  })
})
