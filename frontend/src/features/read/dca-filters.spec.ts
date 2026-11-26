import { mount } from '@vue/test-utils'
import { it,expect } from 'vitest'
import DcaTable from './DcaTable.vue'
import type { Dca } from './assets'
const rows=[{plan_id:'daily',fund_code:'017641',holding_id:null,amount:'100',unit:'CNY',active:true,effective_date:'2026-11-01',frequency_kind:'DAILY',purchase_terms:{schema_version:1,channel:'MANAGER_OWN_DIRECT',fee_amount:'0'}},{plan_id:'weekly',fund_code:'000307',holding_id:null,amount:'200',unit:'CNY',active:true,effective_date:'2026-11-01',frequency_kind:'WEEKLY',purchase_terms:null}] as Dca[]
it('filters frequency and official channel independently without changing plan amounts',async()=>{
 const w=mount(DcaTable,{props:{rows,holdings:[]}})
 expect(w.find('details.dca-filters').exists()).toBe(false)
 expect(w.get('[aria-label="定投频率筛选"]').isVisible()).toBe(true)
 expect(w.get('[aria-label="定投渠道筛选"]').isVisible()).toBe(true)
 await w.get('[data-dca-frequency="DAILY"]').trigger('click')
 expect(w.findAll('tbody tr')).toHaveLength(1)
 expect(w.text()).toContain('017641')
 await w.get('[data-dca-frequency="ALL"]').trigger('click')
 await w.get('[data-dca-channel="OFFICIAL_DIRECT"]').trigger('click')
 expect(w.findAll('tbody tr')).toHaveLength(1)
 expect(w.text()).toContain('100')
 w.unmount()
})
it('lists four columns with one visible edit and keeps plan details and removal behind the summary',async()=>{
 const w=mount(DcaTable,{props:{rows,holdings:[],editable:true}})
 expect(w.findAll('thead th').map(th=>th.text())).toEqual(['基金','频率','每期金额','状态'])
 const row=w.get('tbody tr')
 expect(row.findAll('td').map(td=>td.text())).toEqual(['每日（自然日）','100.00 元','启用'])
 const detail=row.get('th details')
 expect(detail.text()).toContain('2026-11-01')
 expect(detail.text()).toContain('申购费')
 expect(detail.attributes('open')).toBeUndefined()
 expect(detail.get('button').text()).toBe('删除计划')
 const edit=row.findAll('button').filter(button=>button.text()==='修改')
 expect(edit).toHaveLength(1)
 expect(edit[0]!.isVisible()).toBe(true)
 await edit[0]!.trigger('click')
 expect(w.emitted('edit')).toEqual([['daily']])
 w.unmount()
})
it('identifies a fund by its confirmed code when its name is unavailable',()=>{
 const w=mount(DcaTable,{props:{rows:[{...rows[0]!,fund_code:'UNKNOWN-CODE'}],holdings:[]}})
 expect(w.get('tbody summary').text()).toBe('UNKNOWN-CODE')
 w.unmount()
})
