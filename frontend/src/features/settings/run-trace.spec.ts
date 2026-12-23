import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { formalTaskRows } from './formal-task-catalog'
import { readRunDetail, readRuns, type Health } from './contracts'
import CollectionTasks from './CollectionTasks.vue'
import RunTracePanel from './RunTracePanel.vue'

const start = '2026-12-01T01:20:00Z'
const end = '2026-12-01T01:20:01Z'
const row = { run_id: '00000000-0000-4000-8000-000000000001', job_key: 'calendar-refresh', status: 'SUCCEEDED',
  scheduled_slot: start, first_started_at: start, finished_at: end, duration_ms: 1000, config_version: 3,
  fencing_generation: 1, coalesced_slots: 0, attempt: 1 }
const evidence = { complete: false, truncated: false }
const span = { phase: 'parse', state: 'OK', origin: 'worker', attempt: 1, started_at: start, finished_at: end, duration_ms: 1000 }
const trace = { run: row, ...evidence,
  attempts: [{ number: 1, status: row.status, started_at: start, finished_at: end, duration_ms: 1000, fencing_generation: 1 }],
  spans: [span, { ...span, phase: 'persist', state: 'START', finished_at: null, duration_ms: null }],
  milestones: [{ committed_at: end }], facets: { evidence,
    execution: { status: row.status, attempt_count: 1 }, schedule: { scheduled_slot: start, coalesced_slots: 0 },
    inputs: { lane: 'calendar', latest_source_as_of: start }, outputs: { batch_count: 1, last_success_data_date: '2026-12-01' },
    quality: { failed_attempts: 0 }, version: { config_version: 3, previous_config_version: 2, bindings_changed: true } } }
const envelope = (data: unknown) => ({ schema_version: 'system-monitor-v1', data })
const page = envelope({ runs: [row], next_cursor: null })

it('limits monitor data and strips unprojected private fields', () => {
  expect(readRunDetail(envelope({ ...trace, run: { ...row, owner: 'private' } })).run).toEqual({ ...row, error_category: null })
  expect(() => readRuns(envelope({ runs: Array(51).fill(row), next_cursor: null }))).toThrow()
  expect(() => readRuns(envelope({ runs: [{ ...row, job_key: 'private' }], next_cursor: null }))).toThrow()
  for (const spans of [Array(201).fill(span), [{ ...span, phase: 'https://private' }], [{ ...span, attempt: 2 }],
    [{ ...span, state: 'START' }], [{ ...span, duration_ms: -1 }]]) {
    expect(() => readRunDetail(envelope({ ...trace, spans }))).toThrow()
  }
})

it('loads on opening only, supports keyboard tabs and keeps incomplete events separate from batch commits', async () => {
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(page).mockResolvedValueOnce(envelope(trace))
  const jobs = [{ job_key: row.job_key, status: row.status }] as Health['collectors']['jobs']
  const lanes = formalTaskRows([], jobs).rows.filter(lane => lane.lane === 'calendar')
  const wrapper = mount(CollectionTasks, { props: { formal: true, lanes }, attachTo: document.body })
  try {
    expect(request).not.toHaveBeenCalled()
    const dialog = wrapper.get<HTMLDialogElement>('dialog')
    dialog.element.showModal = () => { dialog.element.open = true }
    await wrapper.get('.detail').trigger('click')
    await flushPromises()
    expect(request).not.toHaveBeenCalled()
    const tabs = wrapper.findAll('[role=tab]')
    expect(tabs.map(t => t.text())).toEqual(['概览', '执行追踪', '输入输出', '版本'])
    await tabs[0].trigger('keydown', { key: 'ArrowRight' })
    await flushPromises()
    expect(request).toHaveBeenCalledTimes(2)
    expect(request.mock.calls[1][0]).toBe('/api/v1/system/monitor/runs/' + row.run_id + '/')
    expect(document.activeElement).toBe(tabs[1].element)
    expect(tabs[1].attributes('aria-selected')).toBe('true')
    expect(wrapper.get('article').text()).toContain('无结束记录')
    expect(wrapper.get('article').text()).not.toContain('运行级批次')
    expect(wrapper.findAll('article .phase')).toHaveLength(2)
    expect(wrapper.find('article details').exists()).toBe(false)
    await tabs[2].trigger('click')
    expect(wrapper.findAll('[role=tabpanel]')[2].text()).toContain('提交 1 批')
    await tabs[3].trigger('click')
    expect(wrapper.findAll('[role=tabpanel]')[3].text()).toContain('上次成功配置 v2')
    expect(request).toHaveBeenCalledTimes(2)
  } finally { wrapper.unmount() }
})

it('ignores a previous job response after switching jobs', async () => {
  let resolve!: (value: unknown) => void
  const request = vi.spyOn(api, 'request').mockReturnValueOnce(new Promise(r => { resolve = r }))
    .mockResolvedValueOnce(envelope({ runs: [], next_cursor: null }))
  const wrapper = mount(RunTracePanel, { props: { enabled: true, jobs: [row.job_key], trace: true } })
  try {
    await wrapper.setProps({ jobs: ['fx-rate-refresh'] })
    await flushPromises()
    resolve(page)
    await flushPromises()
    expect(wrapper.text()).toContain('该时段没有运行记录')
    expect(request).toHaveBeenCalledTimes(2)
  } finally { wrapper.unmount() }
})

it('opens only the requested run and never silently substitutes the first run', async () => {
  const newer = { ...row, run_id: '00000000-0000-4000-8000-000000000002' }
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(envelope({ runs: [newer, row], next_cursor: null }))
    .mockResolvedValueOnce(envelope(trace)).mockResolvedValueOnce(page)
  const panel = mount(RunTracePanel, { props: { jobs: [row.job_key], enabled: true, trace: true, runId: row.run_id } })
  try {
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/v1/system/monitor/runs/' + row.run_id + '/')
    await panel.setProps({ runId: newer.run_id })
    await flushPromises()
    expect(panel.text()).toContain('目标运行未在当前列表中找到')
    expect(panel.find('article').exists()).toBe(false)
    expect(request).toHaveBeenCalledTimes(3)
  } finally { panel.unmount() }
})

it('decodes Batch 1 evidence and presents translated failures separately from technical identifiers', async () => {
  const run = { ...row, job_key: 'bond-quote-refresh', status: 'FAILED', error_category: 'WORKER_EXIT',
    error_summary: 'Worker exited with status 12' }
  const failure = { ...span, state: 'FAILED', code: 'HTTP_SERVER', reason: 'HTTP_502', http_status: 502, item: 'bond-7' }
  const detail = { ...trace, run, diagnostic_status: 'UNREADABLE',
    attempts: [{ ...trace.attempts[0], status: 'FAILED', error_category: 'WORKER_SIGNAL' }], spans: [failure],
    facets: { ...trace.facets, execution: { status: 'FAILED', attempt_count: 1 }, quality: { failed_attempts: 1 } } }
  const list = envelope({ runs: [run], next_cursor: null })
  expect(readRuns(list).runs[0]).toEqual(run)
  expect(readRunDetail(envelope(detail))).toMatchObject(detail)
  for (const extra of [{ code: 'bad/path' }, { reason: 'stderr text' }, { item: '/private' }, { http_status: 600 }])
    expect(() => readRunDetail(envelope({ ...detail, spans: [{ ...failure, ...extra }] }))).toThrow()
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(list).mockResolvedValueOnce(envelope(detail))
  const panel = mount(RunTracePanel, { props: { enabled: true, jobs: [run.job_key], trace: true } })
  try {
    await flushPromises()
    const toggle = panel.get('.comparison > button')
    expect(toggle.text()).toBe('查看最近运行对比')
    expect(panel.find('.run-row').exists()).toBe(false)
    await toggle.trigger('click')
    expect(toggle.text()).toBe('收起最近运行对比')
    expect(panel.get('.run-row').text()).toContain('尝试 1 次')
    expect(panel.get('.run-row').text()).toContain('退出码 12')
    const technical = panel.get('details')
    expect(technical.attributes('open')).toBeUndefined()
    expect(technical.text()).toContain(run.run_id)
    expect(technical.text()).toContain('WORKER_SIGNAL')
    const visible = panel.text().replace(technical.text(), '')
    for (const word of ['债券报价刷新', '失败', '退出码 12', '信号终止', '无法读取诊断记录', '解析数据', '网关', 'HTTP 502'])
      expect(visible).toContain(word)
    expect(visible).not.toMatch(/bond-quote-refresh|WORKER_|parse|UNREADABLE|FAILED|bond-7|00000000-/)
  } finally { panel.unmount(); request.mockRestore() }
})

it('orders attempt evidence on a shared time axis and filters without hiding retry gaps or commits', async () => {
  const later = '2026-12-01T01:20:02Z'
  const mid = '2026-12-01T01:20:00.500Z'
  const run = { ...row, attempt: 2, finished_at: later, duration_ms: 2000 }
  const detail = { ...trace, run, attempts: [
    { ...trace.attempts[0], status: 'FAILED' },
    { ...trace.attempts[0], number: 2, started_at: later, finished_at: later, duration_ms: 0 },
  ], spans: [
    { ...span, state: 'FAILED', started_at: null, duration_ms: null },
    { ...span, state: 'WAIT', started_at: mid, finished_at: mid, duration_ms: 0 },
    { ...span, finished_at: mid, duration_ms: 500 },
    { ...trace.spans[1], attempt: 2, started_at: later },
  ], facets: { ...trace.facets, execution: { status: row.status, attempt_count: 2 }, quality: { failed_attempts: 1 } } }
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(envelope({ runs: [run, { ...row,
    run_id: '00000000-0000-4000-8000-000000000002', error_summary: 'https://private.invalid' }], next_cursor: null }))
    .mockResolvedValueOnce(envelope(detail))
  const panel = mount(RunTracePanel, { props: { enabled: true, jobs: [row.job_key], trace: true } })
  try {
    await flushPromises()
    const shapes = () => panel.findAll('.phase .track i').map(el => el.classes()[0])
    expect(shapes()).toEqual(['bar', 'point', 'end-tick', 'open-right'])
    expect(panel.get('.phase .bar').attributes('style')).toContain('width: 25%')
    expect(panel.text()).toContain('仅结束点')
    expect(panel.get('.milestone').attributes('style')).toContain('left: 50%')
    const buttons = panel.findAll('.filters button')
    expect(buttons.map(b => b.text())).toEqual(['全部', '仅异常', '等待与重试', '慢阶段'])
    for (const i of [1, 2, 3]) {
      await buttons[i].trigger('click')
      expect(shapes()).toEqual([['', 'end-tick', 'point', 'bar'][i]])
      expect(panel.get('.retry-gap').text()).toContain('1000 ms')
    }
    await buttons[0].trigger('click')
    expect(shapes()).toHaveLength(4)
    await panel.get('.comparison > button').trigger('click')
    expect(panel.findAll('.run-row .bar')[1].attributes('style')).toContain('width: 50%')
    expect(panel.text()).not.toContain('private.invalid')
    await panel.get('.comparison > button').trigger('click')
    expect(panel.find('.run-row').exists()).toBe(false)
  } finally { panel.unmount(); request.mockRestore() }
})
