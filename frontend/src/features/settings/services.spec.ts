import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { clone, wire } from '../../../tests/fixtures/read'
import { readAdminHealth, readSystem, healthData } from './contracts'
import { formalTaskRows, serviceRows } from './formal-task-catalog'
import { monitorProblems, problemGuidance, problemReason, serviceProblems } from './problem-first'
import { currentIssues } from './monitoring'
import { buildTopology } from './monitor-topology'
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

it('accepts STALE, DISABLED and NEVER_RUN capital service heartbeats in both contracts and task rows', () => {
  const raw = clone(wire.assets.health)
  const sample = (identifier: string, status: string, enabled: boolean) => ({
    ...raw.data.collectors.sources[0], identifier, source_id: identifier, collection_source_id: null,
    enabled, status, last_attempt_at: status === 'NEVER_RUN' ? null : '2026-10-10T03:11:12Z',
    last_outcome: status === 'STALE' ? 'OK' : null, error_category: null, last_success_data_date: null,
  })
  Object.assign(raw.data.collectors, { sources: [sample('fmsa_sync', 'STALE', true), sample('email_alerts', 'DISABLED', false)] })
  for (const formal of [true, false]) {
    const lanes = formal ? formalTaskRows([], [], readAdminHealth(raw).collectors.sources).rows :
      serviceRows(readSystem(raw, healthData).collectors.sources)
    const w = mount(CollectionTasks, { props: { lanes, formal } })
    expect(w.get('[data-status="异常"]').text()).toContain('FMSA 跨库行情与估值同步')
    expect(w.get('[data-status="已停用"]').text()).toContain('163 邮箱告警投递')
    w.unmount()
  }
  Object.assign(raw.data.collectors, { sources: [sample('fmsa_sync', 'NEVER_RUN', true)] })
  expect(readAdminHealth(raw).collectors.sources?.[0].status).toBe('NEVER_RUN')
  expect(readSystem(raw, healthData).collectors.sources[0].status).toBe('NEVER_RUN')
})

it.each(['STALE', 'DISABLED', 'NEVER_RUN', 'FAILED', 'DEGRADED'])('triages both services consistently for %s', status => {
  const raw = clone(wire.assets.health)
  const next = '2026-12-17T04:30:00Z'
  const sources = ['fmsa_sync', 'email_alerts'].map(identifier => ({
    ...raw.data.collectors.sources[0], identifier, source_id: identifier, collection_source_id: null,
    enabled: status !== 'DISABLED', status, error_category: null, failure_stage: 'AUTH', retryable: true, next_retry_at: next,
  }))
  Object.assign(raw.data.collectors, { sources })
  const admin = readAdminHealth(raw)
  const health = readSystem(raw, healthData)
  const lanes = formalTaskRows([], [], admin.collectors.sources).rows
  const formal = serviceProblems(admin.collectors.sources)
  const local = monitorProblems({ health }).problems.filter(row => row.service)
  // Local reads also include source registration and validation fields.
  expect(local).toMatchObject(formal)
  expect(formal).toHaveLength(2)
  expect(currentIssues(health, null, null).filter(row => row.service)).toHaveLength(2)
  const graph = buildTopology(lanes, admin, new Map(), formal)
  for (const issue of formal) {
    expect(issue.service).toMatchObject({ failure_stage: 'AUTH', retryable: true, next_retry_at: next })
    expect(graph.problemIds.get(issue.id)).toBe('service:' + issue.root)
    expect(graph.nodes.find(n => n.id === graph.problemIds.get(issue.id))?.status).toBe(status)
    expect(problemReason(issue)).toContain(status === 'DISABLED' ? '未启用' : '身份验证')
    expect(problemGuidance(issue).next).toContain(status === 'DISABLED' ? '停用' : '12:30:00')
  }
})

it('keeps final mail failures visible after a healthy heartbeat without promising another retry', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { sources: [{ ...raw.data.collectors.sources[0], identifier: 'email_alerts',
    enabled: true, status: 'HEALTHY', error_category: null, terminal_failures: 1, retryable: false }] })
  const health = readAdminHealth(raw)
  const [issue] = serviceProblems(health.collectors.sources)
  expect(issue.kind).toBe('运行异常')
  expect(problemReason(issue)).toContain('停止重试')
  expect(problemGuidance(issue).next).toContain('未安排重试')
})
