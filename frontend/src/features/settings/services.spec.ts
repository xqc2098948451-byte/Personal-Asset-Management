import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { clone, wire } from '../../../tests/fixtures/read'
import { readAdminHealth, readSystem, healthData } from './contracts'
import { formalTaskRows, serviceRows } from './formal-task-catalog'
import CollectionTasks from './CollectionTasks.vue'

it('displays operational heartbeats with timestamps and details in both monitoring views', async () => {
  const raw = clone(wire.assets.health)
  const sources = ['fmsa_sync','email_alerts'].map((identifier,index)=>({
    ...raw.data.collectors.sources[0], identifier, source_id:identifier, collection_source_id:null,
    terminal_failures:index, pending_count:index*2, enabled:true, status:index?'DEGRADED':'HEALTHY', last_attempt_at:'2026-10-10T03:11:12Z',
    last_outcome:index?'NETWORK':'OK',error_category:index?'NETWORK':null, last_success_data_date:null,
  }))
  Object.assign(raw.data.collectors,{sources})
  for (const formal of [true,false]) {
    const lanes = formal ? formalTaskRows([],[],readAdminHealth(raw).collectors.sources).rows :
      serviceRows(readSystem(raw,healthData).collectors.sources)
    const w = mount(CollectionTasks,{props:{ lanes,formal }})
    const dialog = w.get<HTMLDialogElement>('dialog')
    dialog.element.showModal = ()=>{ dialog.element.open = true }
    expect(w.get('[data-status="成功"]').text()).toContain('FMSA 跨库行情与估值同步')
    const failed = w.get('[data-status="异常"]')
    expect(failed.text()).toContain('163 邮箱告警投递')
    expect(failed.text()).toContain('10-10')
    expect(failed.text()).toContain('投递最终失败 1 条')
    expect(failed.text()).toContain('待投递 2 条')
    await failed.get('button').trigger('click')
    expect(dialog.text()).toContain('NETWORK')
    expect(dialog.text()).toContain('最近实际检查')
    w.unmount()
  }
})
