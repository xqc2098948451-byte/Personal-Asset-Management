import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { api } from '../../api/client'
import { init } from '../../charts/echarts'
import { timelineOptions } from '../../charts/monitor-options'
import { readTimeline } from './contracts'
import { bucketLabel, historicalGraph, resourcePath } from './monitor-series'
import FormalOperations from './FormalOperations.vue'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import MonitorOverview from './MonitorOverview.vue'
import MonitorTimeline from './MonitorTimeline.vue'
import BackupStatus from './BackupStatus.vue'
import PipelineTopology from './PipelineTopology.vue'
import { useMonitorSelection } from './useMonitorSelection'

const start = '2026-12-01T00:00:00Z'
function sample() {
  const buckets = Array.from({ length: 288 }, (_, i) => ({
    at: new Date(Date.parse(start) + i * 300000).toISOString(), n: 1, small_sample: true, p50_ms: 42, p95_ms: 42,
    succeeded: 0, failed: 1, skipped: 0, retries: 0, coalesced_slots: 0,
  }))
  return { schema_version: 'system-monitor-v1', data: {
    start, end: '2026-12-02T00:00:00Z', window: '24h', entity_type: 'all', entity_id: null,
    bucket_seconds: 300, buckets, truncated: false, annotations: [{ at: start, event: 'RECOVERY' }],
    segments: [{ index: 0, entity: 'job:calendar-refresh', status: 'FAILED' }],
  } }
}

it('checks UTC geometry, quantiles and allowlists before projecting history', () => {
  expect(bucketLabel(start)).toBe('12-01 08:00')
  for (const patch of [{ owner: 'private' }, { n: 0 }, { p95_ms: 1 }, { at: '2026-12-01T08:00:00+08:00' }]) {
    const raw = sample()
    Object.assign(raw.data.buckets[0], patch)
    expect(() => readTimeline(raw)).toThrow()
  }
  const raw = sample()
  raw.data.segments[0].entity = 'job:private'
  expect(() => readTimeline(raw)).toThrow()
})

it('renders SVG lanes and maintenance marks in both themes', () => {
  const dto = readTimeline(sample())
  // jsdom has no canvas text metrics. Use zrender's built-in SVG fallback.
  const metrics = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  const chart = init(null, undefined, { renderer: 'svg', ssr: true, width: 390, height: 474 })
  try {
    for (const theme of ['light', 'dark'] as const) {
      const options = timelineOptions(dto, theme, start)
      expect(options.grid).toHaveLength(3)
      expect(options.series[0].markLine?.data).toHaveLength(2)
      chart.setOption(options, true)
      for (const y of [55, 205, 350]) expect(chart.containPixel({ gridIndex: 'all' }, [110, y])).toBe(true)
      expect(chart.renderToSVGString()).toContain('执行次数')
      expect(timelineOptions(dto, theme, null, '状态').grid).toHaveLength(1)
    }
  } finally { chart.dispose(); metrics.mockRestore() }
})

it('fetches only on demand, inspects events and returns to live', async () => {
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(sample())
  const wrapper = mount(MonitorTimeline)
  try {
    expect(request).not.toHaveBeenCalled()
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledTimes(1)
    await wrapper.get('.events button').trigger('click')
    expect(wrapper.get('.banner').text()).toContain('样本少于 20')
    expect(wrapper.emitted('inspect')?.at(-1)?.[1]).toBe(sample().data.buckets[0].at)
    await wrapper.get('.banner button').trigger('click')
    expect(wrapper.emitted('inspect')?.at(-1)?.[1]).toBeNull()
    expect(wrapper.find('.banner').exists()).toBe(false)
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('keeps live status and versions out of the inspected topology', async () => {
  const graph = { edges: [], nodes: [
    { id: 'job:calendar-refresh', type: 'job' as const, label: '任务', version: 31, status: 'SUCCEEDED',
      lanes: ['calendar'], evidence: 'OBSERVED' as const },
    { id: 'service:web', type: 'service' as const, label: 'Web', status: 'HEALTHY', lanes: [], evidence: 'OBSERVED' as const },
  ] }
  const timeline = readTimeline(sample())
  const copy = historicalGraph(graph, timeline, start)
  expect(copy.nodes.map(n => n.status)).toEqual(['FAILED', 'UNKNOWN'])
  expect(copy.nodes[0].version).toBeUndefined()
  expect(graph.nodes[0].status).toBe('SUCCEEDED')
  const { selection } = useMonitorSelection()
  selection.cursorAt = start
  const panel = mount(PipelineTopology, { props: { graph, selection, timeline, historical: false } })
  expect(panel.text()).toContain('缺少采样时状态待核验')
  expect(panel.get('aside').text()).toContain('失败')
  panel.unmount()
  const backup = mount(BackupStatus, { props: { formal: true } })
  await backup.get('button').trigger('click')
  expect(backup.emitted('history')).toHaveLength(1)
  backup.unmount()
})

it('draws one metric at 390px and inspects a click in the latency lane', async () => {
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(sample())
  const metrics = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  const width = vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(390)
  const height = vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(182)
  const wrapper = mount(MonitorTimeline, { attachTo: document.body })
  try {
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    const tabs = wrapper.findAll('[aria-label="指标"] button')
    expect(tabs).toHaveLength(3)
    await tabs[2].trigger('click')
    const svg = wrapper.get('svg')
    for (const event of ['mousedown', 'mouseup', 'click']) await svg.trigger(event, { clientX: 150, clientY: 68 })
    await flushPromises()
    expect(wrapper.find('.banner').exists()).toBe(true)
    expect(wrapper.get('.banner').text()).toContain('95分位慢耗时 42 ms')
  } finally {
    wrapper.unmount()
    width.mockRestore()
    height.mockRestore()
    metrics.mockRestore()
    request.mockRestore()
  }
})

it('renders only actual continuous host samples and links backup receipts', async () => {
  const raw = sample()
  const point = { at: start, status: 'HEALTHY', memory_usage_pct: '17.25', disk_usage_pct: null }
  Object.assign(raw.data, {
    runtime: [point, { ...point, at: raw.data.buckets[1].at, memory_usage_pct: '0' },
      { ...point, at: raw.data.buckets[3].at }],
    backup_events: [{ kind: 'daily', status: 'VERIFIED', scheduled_for: start, started_at: start, finished_at: start }],
  })
  const dto = readTimeline(raw)
  expect(resourcePath(dto, 'memory_usage_pct').match(/L/g)).toHaveLength(1)
  const panel = mount(FormalOperations, { props: { now: Date.now(), health: null, settings: null } })
  expect(panel.find('.spark').exists()).toBe(false)
  await panel.setProps({ history: dto })
  expect(panel.findAll('.spark')).toHaveLength(1)
  panel.unmount()
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(raw)
  const wrapper = mount(MonitorTimeline)
  try {
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    expect(wrapper.get('.host').text()).toContain('磁盘使用率')
    expect(wrapper.get('.events button').text()).toContain('日备')
    await wrapper.get('.events button').trigger('click')
    expect(wrapper.get('.banner').text()).toContain('17.25%')
    expect(wrapper.emitted('history')).toHaveLength(1)
  } finally { wrapper.unmount(); request.mockRestore() }
  for (const patch of [{ memory_usage_pct: '101' }, { path: 'private' }]) {
    Object.assign(raw.data, { runtime: [{ ...point, ...patch }] })
    expect(() => readTimeline(raw)).toThrow()
  }
})

function splitSample() {
  const { buckets, ...base } = sample().data
  return { schema_version: 'system-monitor-v2', data: { ...base,
    job_buckets: buckets.map(({ p50_ms, p95_ms, ...b }) => ({ ...b, succeeded: 1, job_p50_ms: p50_ms, job_p95_ms: p95_ms })),
    source_buckets: buckets.map(({ p50_ms, p95_ms, ...b }) => ({ ...b, source_p50_ms: p50_ms * 2, source_p95_ms: p95_ms * 2 })),
    segments: [
      { index: 0, entity: 'job:calendar-refresh', status: 'FAILED', latest_status: 'SUCCEEDED',
        had_failure: true, recovered_in_bucket: true, sample_run_id: null },
      { index: 0, entity: 'source:fx-rate', status: 'FAILED', latest_status: 'FAILED',
        had_failure: true, recovered_in_bucket: false, sample_run_id: null },
    ], coverage_notes: [], unsupported_entities: [], truncation: { tables: [], row_cap: 12000, event_cap: 256 },
  } }
}

it('separates requests and jobs and retains missing historical nodes without live fault labels', async () => {
  const raw = splitSample()
  const dto = readTimeline(raw)
  const graph = historicalGraph({ nodes: [{ id: 'service:runtime', type: 'service', label: '实时故障',
    status: 'FAILED', evidence: 'OBSERVED', lanes: [], faultOnly: true }], edges: [] }, dto, start)
  expect(graph.unmatchedHistoricalEntities).toEqual(['job:calendar-refresh', 'source:fx-rate'])
  expect(graph.nodes.map(n => n.status)).toEqual(['SUCCEEDED', 'FAILED'])
  expect(graph.nodes[0].recoveredInBucket).toBe(true)
  expect(timelineOptions(dto, 'light', null, '耗时（毫秒）', 'requests').series[0].data?.[0]).toBe(84)
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(raw)
  const wrapper = mount(MonitorTimeline)
  try {
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/api/v1/system/monitor/timeline/?v=2&window=24h')
    await wrapper.get('.events button').trigger('click')
    for (const label of ['来源请求', '42 ms', '84 ms', '时段内曾失败，随后成功', '最近一次失败'])
      expect(wrapper.get('.banner').text()).toContain(label)
    raw.data.source_buckets[0].source_p95_ms = 1
    expect(() => readTimeline(raw)).toThrow()
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('keeps the selected historical entity when the live health catalog refreshes', async () => {
  const raw = splitSample()
  raw.data.segments[1].entity = 'job:bond-contract-refresh'
  const transport = fixtureTransport({
    '/api/v1/system/monitor/timeline/?v=2&window=24h': raw,
    '/api/v1/system/health/?refresh=1': wire.assets.health,
  })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    const panel = wrapper.getComponent(MonitorTimeline)
    await panel.findAll('button')[1].trigger('click')
    await flushPromises()
    await panel.get('.events button').trigger('click')
    const picker = wrapper.get<HTMLSelectElement>('select[aria-label="定位血缘节点"]')
    await picker.setValue('job:bond-contract-refresh')
    wrapper.getComponent(MonitorOverview).vm.$emit('recheck')
    await flushPromises()
    expect(transport.calls.some(call => call.path.endsWith('?refresh=1'))).toBe(true)
    expect(wrapper.text()).toContain('当前目录上的历史时段回放')
    expect(picker.element.value).toBe('job:bond-contract-refresh')
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('restores the selected request bucket on reload and returns to live from the topology', async () => {
  const history = createMemoryHistory()
  const router = createRouter({ history, routes: [{ path: '/system', component: AdminSystemView }] })
  await router.push('/system?keep=1#monitor')
  const transport = fixtureTransport({ '/api/v1/system/monitor/timeline/?v=2&window=24h': splitSample() })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const open = () => mount(AdminSystemView, { global: { plugins: [router] } })
  let wrapper = open()
  try {
    await flushPromises()
    await wrapper.get('.timeline header button:nth-of-type(2)').trigger('click')
    await flushPromises()
    await wrapper.get('[aria-label="统计口径"] button:last-child').trigger('click')
    await wrapper.get('[aria-label="选择历史时段"]').setValue('3')
    const at = sample().data.buckets[3].at
    expect(history.location).toContain('cursor=' + encodeURIComponent(at))
    wrapper.unmount()
    wrapper = open()
    await flushPromises()
    expect(wrapper.get('[aria-label="统计口径"] button:last-child').attributes('aria-pressed')).toBe('true')
    expect(wrapper.getComponent(PipelineTopology).props('selection').cursorAt).toBe(at)
    await wrapper.get('.pipeline .replay button').trigger('click')
    expect(wrapper.find('.replay').exists()).toBe(false)
    expect(history.location).toBe('/system?keep=1#monitor')
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('drops expired replay timestamps and v2-only request mode on v1 data', async () => {
  const original = location.href
  window.history.replaceState(null, '', '?window=24h&metric=requests&cursor=expired')
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(sample())
  const wrapper = mount(MonitorTimeline, { props: { persist: true } })
  try {
    await flushPromises()
    expect(location.search).toBe('?window=24h&metric=jobs')
    expect(wrapper.find('.banner').exists()).toBe(false)
  } finally {
    wrapper.unmount()
    request.mockRestore()
    window.history.replaceState(null, '', original)
  }
})
