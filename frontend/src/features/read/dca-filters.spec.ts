import { mount } from '@vue/test-utils'
import { it,expect } from 'vitest'
import DcaTable from './DcaTable.vue'
import type { Dca } from './assets'
const rows=[{plan_id:'daily',fund_code:'017641',holding_id:null,amount:'100',unit:'CNY',active:true,effective_date:'2026-11-01',frequency_kind:'DAILY',purchase_terms:{schema_version:1,channel:'MANAGER_OWN_DIRECT',fee_amount:'0'}},{plan_id:'weekly',fund_code:'000307',holding_id:null,amount:'200',unit:'CNY',active:true,effective_date:'2026-11-01',frequency_kind:'WEEKLY',purchase_terms:null}] as Dca[]
it('filters frequency and official channel independently without changing plan amounts',async()=>{
 const w=mount(DcaTable,{props:{rows,holdings:[]}})
 await w.get('[data-dca-frequency="DAILY"]').trigger('click')
 expect(w.findAll('tbody tr')).toHaveLength(1)
 expect(w.text()).toContain('017641')
 await w.get('[data-dca-frequency="ALL"]').trigger('click')
 await w.get('[data-dca-channel="OFFICIAL_DIRECT"]').trigger('click')
 expect(w.findAll('tbody tr')).toHaveLength(1)
 expect(w.text()).toContain('100')
 w.unmount()
})
