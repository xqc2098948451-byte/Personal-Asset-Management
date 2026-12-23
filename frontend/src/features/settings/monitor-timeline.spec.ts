import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { api, ApiError } from '../../api/client'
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
  const request = vi.spyOn(api, 'request').mockResolvedValue(sample())
  const wrapper = mount(MonitorTimeline)
  try {
    expect(request).not.toHaveBeenCalled()
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    expect(request.mock.calls.map(([path]) => path.split('?')[1])).toEqual(['v=3&window=24h', 'v=2&window=24h'])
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
  const request = vi.spyOn(api, 'request').mockResolvedValue(sample())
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
  expect(panel.findAll('.spark circle')).toHaveLength(1)
  expect(panel.text()).toContain('最近 24 小时主机水位（截至')
  await panel.setProps({ history: { ...dto, runtime: dto.runtime.slice(0, 1) } })
  expect(panel.get('.spark circle').attributes('cy')).toBe('82.75%')
  panel.unmount()
  const request = vi.spyOn(api, 'request').mockResolvedValue(raw)
  const wrapper = mount(MonitorTimeline)
  try {
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    expect(wrapper.get('.host').text()).toContain('磁盘使用率')
    expect(wrapper.findAll('.host circle')).toHaveLength(1)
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

it('loads the matrix on demand and projects its recovered job into the historical inspector', async () => {
  const raw = splitSample()
  const original = location.href
  const runId = '00000000-0000-4000-8000-000000000032'
  const failed = { ...raw.data.segments[0], recovered_in_bucket: false, latest_status: 'FAILED', sample_run_id: null }
  raw.data.segments.push(...[1, 2, 4].map(index => ({ ...failed, index })))
  raw.data.job_buckets.forEach((bucket, index) => {
    bucket.succeeded = Number(index === 0 || index === 6)
    bucket.failed = Number([0, 1, 2, 4].includes(index))
    bucket.skipped = Number(index === 5)
  })
  for (const [index, status] of [[5, 'SKIPPED'], [6, 'SUCCEEDED']] as const) {
    raw.data.segments.push({ ...failed, index, status, latest_status: status, had_failure: false })
  }
  const failure = '00000000-0000-4000-8000-000000000031'
  raw.schema_version = 'system-monitor-v3'
  for (const s of raw.data.segments) Object.assign(s, {
    failed_run_id: s.had_failure && s.entity.startsWith('job:') ? failure : null,
    sample_run_id: s.entity.startsWith('job:') ? (s.latest_status === 'FAILED' ? failure : runId) : null,
    succeeded_count: Number(s.latest_status === 'SUCCEEDED'), failed_count: Number(s.had_failure),
    skipped_count: Number(s.latest_status === 'SKIPPED'),
  })
  const transport = fixtureTransport({ '/api/v1/system/monitor/timeline/?v=3&window=24h': raw })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    const panel = wrapper.getComponent(MonitorTimeline)
    await panel.findAll('button')[0].trigger('click')
    await flushPromises()
    expect(panel.emitted('loaded')?.at(-1)).toEqual([undefined])
    const controls = wrapper.findAll('.view-controls button')
    await controls[2].trigger('click')
    await controls[1].trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.matrix tbody tr')).toHaveLength(1)
    expect(wrapper.findAll('.matrix td')).toHaveLength(288)
    expect(wrapper.findAll('.matrix [data-cell="无采样"]')).toHaveLength(282)
    expect(wrapper.findAll('.matrix [data-cell="连续时段失败"]')).toHaveLength(2)
    for (const state of ['失败', '跳过', '正常']) {
      expect(wrapper.findAll('.matrix [data-cell="' + state + '"]')).toHaveLength(1)
    }
    const recovered = wrapper.get('.matrix [data-cell="曾失败后恢复"]')
    expect(recovered.attributes('aria-label')).toContain('曾失败后恢复')
    for (const attr of ['title', 'aria-label']) {
      expect(recovered.attributes(attr)).toContain('执行 2 次 · 成功 1 · 失败 1 · 跳过 0 · 失败率 50%')
    }
    expect(wrapper.get('.matrix [data-cell="无采样"]').attributes('title')).not.toContain('失败率')
    expect(wrapper.get('.matrix [data-cell="正常"]').attributes('aria-label')).toContain('成功 1 · 失败 0 · 跳过 0 · 失败率 0%')
    expect(wrapper.get('.matrix [data-cell="跳过"]').attributes('title')).toContain('跳过 1 · 失败率 0%')
    expect(transport.calls.filter(call => call.path.includes('/timeline/')).every(call => call.path.includes('v=3&'))).toBe(true)
    await recovered.trigger('click')
    expect(panel.get('.banner').text()).toContain('12-01 08:00')
    const inspector = wrapper.get('aside[aria-label="节点详情"]')
    expect(inspector.text()).toContain('时段内曾失败，随后成功')
    expect(inspector.text()).toContain('时段内最新运行 · ' + runId + '（已恢复，非失败运行）')
    expect(inspector.text()).toMatch(/直接上游 \d+ · 直接下游 \d+ · 相邻已确认故障 \d+/)
    expect(wrapper.get<HTMLSelectElement>('select[aria-label="定位血缘节点"]').element.value).toBe('job:calendar-refresh')
  } finally {
    wrapper.unmount()
    request.mockRestore()
    window.history.replaceState(null, '', original)
  }
})

it('reuses the negotiated seven-day history when selecting a cell', async () => {
  const raw = sample()
  Object.assign(raw.data, { window: '7d', end: '2026-12-08T00:00:00Z', bucket_seconds: 1800,
    buckets: Array.from({ length: 336 }, (_, i) => ({ ...raw.data.buckets[0],
      at: new Date(Date.parse(start) + i * 1800000).toISOString() })) })
  const request = vi.spyOn(api, 'request').mockResolvedValue(raw)
  const wrapper = mount(MonitorTimeline)
  try {
    await wrapper.findAll('button')[2].trigger('click')
    await flushPromises()
    expect(wrapper.emitted('loaded')?.at(-1)?.[0]).toMatchObject({ window: '7d' })
    wrapper.vm.ensureHistory()
    expect(wrapper.vm.selectAt(raw.data.buckets[335].at)).toBe(true)
    expect(wrapper.emitted('inspect')?.at(-1)?.slice(0, 2)).toEqual(['7d', raw.data.buckets[335].at])
    expect(request.mock.calls.map(([path]) => path.split('?')[1])).toEqual(['v=3&window=7d', 'v=2&window=7d'])
  } finally { wrapper.unmount(); request.mockRestore() }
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
  expect(timelineOptions(dto, 'light', null, '耗时（毫秒）', 'requests').series[0].data?.[0]).toMatchObject({ value: 84, symbol: 'emptyCircle' })
  const request = vi.spyOn(api, 'request').mockResolvedValue(raw)
  const wrapper = mount(MonitorTimeline)
  try {
    await wrapper.findAll('button')[1].trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/api/v1/system/monitor/timeline/?v=3&window=24h')
    await wrapper.get('.events button').trigger('click')
    for (const label of ['来源请求', '42 ms', '84 ms', '时段内曾失败，随后成功', '最近一次失败'])
      expect(wrapper.get('.banner').text()).toContain(label)
    raw.data.source_buckets[0].source_p95_ms = 1
    expect(() => readTimeline(raw)).toThrow()
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('keeps the selected historical entity when the live health catalog refreshes', async () => {
  const raw = splitSample()
  const original = location.href
  raw.data.segments[1].entity = 'job:bond-contract-refresh'
  const transport = fixtureTransport({
    '/api/v1/system/monitor/timeline/?v=3&window=24h': raw,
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
  } finally {
    wrapper.unmount()
    request.mockRestore()
    window.history.replaceState(null, '', original)
  }
})

it('restores the selected request bucket on reload and returns to live from the topology', async () => {
  const history = createMemoryHistory()
  const router = createRouter({ history, routes: [{ path: '/system', component: AdminSystemView }] })
  await router.push('/system?keep=1#monitor')
  const transport = fixtureTransport({ '/api/v1/system/monitor/timeline/?v=3&window=24h': splitSample() })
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
  const request = vi.spyOn(api, 'request').mockResolvedValue(sample())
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

it('encodes outcomes, retries, sample confidence and latency gaps', () => {
  const dto = readTimeline(splitSample())
  Object.assign(dto.buckets[1], { succeeded: 0 })
  Object.assign(dto.buckets[2], { failed: 0, skipped: 1, succeeded: 0 })
  Object.assign(dto.buckets[3], { failed: 0, succeeded: 0, n: 0, p50_ms: null, p95_ms: null })
  Object.assign(dto.buckets[4], { failed: 0, n: 20, small_sample: false })
  const options = timelineOptions(dto, 'dark', null)
  expect(options.tooltip.renderMode).toBe('richText')
  const bars = options.series[0].data as { itemStyle: { color: string; opacity: number }; tooltip: { formatter: string } }[]
  expect(bars[0].tooltip.formatter).toContain('成功 1 · 失败 1 · 跳过 0')
  expect(new Set(bars.slice(0, 5).map(b => b.itemStyle.color + b.itemStyle.opacity)).size).toBe(5)
  expect(bars[3].itemStyle.opacity).toBeLessThan(0.2)
  expect(options.series.slice(1, 4).every(s => s.type === 'bar' && s.stack === 'outcomes')).toBe(true)
  expect(options.series[4]).toMatchObject({ name: '重试', lineStyle: { type: 'dashed' } })
  expect(timelineOptions(dto, 'light', null, '执行次数', 'requests').series).toHaveLength(3)
  for (const [i, line] of options.series.slice(5).entries()) {
    expect(line).toMatchObject({ lineStyle: { type: i ? 'dashed' : 'solid' }, connectNulls: false })
    expect(line.data?.[0]).toMatchObject({ symbol: 'emptyCircle', symbolSize: 5 })
    expect(line.data?.[3]).toBeNull()
    expect(line.data?.[4]).toMatchObject({ symbol: 'circle', symbolSize: 4 })
  }
})

it('sizes persistent replay by container and navigates job, request and segment anomalies', async () => {
  const raw = splitSample()
  raw.data.job_buckets.forEach((b, i) => { b.failed = Number(i === 0) })
  raw.data.source_buckets.forEach((b, i) => { b.failed = Number(i === 3) })
  raw.data.segments[1].index = 7
  const url = window.location.href
  const request = vi.spyOn(api, 'request').mockResolvedValue(raw)
  const metrics = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  const width = vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(760)
  const height = vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(474)
  const panel = mount(MonitorTimeline, { props: { persist: true } })
  try {
    await flushPromises()
    expect(panel.get('svg').attributes('height')).toBe('474')
    expect(panel.find('[aria-label="指标"]').exists()).toBe(false)
    expect(panel.text()).toContain('空心圆')
    const next = panel.findAll('button').find(b => b.text() === '下一异常时段')!
    const prev = panel.findAll('button').find(b => b.text() === '上一异常时段')!
    width.mockReturnValue(759)
    for (const i of [0, 3, 7]) {
      await next.trigger('click')
      expect(panel.emitted('inspect')?.at(-1)?.[1]).toBe(raw.data.job_buckets[i].at)
    }
    expect(next.attributes('disabled')).toBeDefined()
    expect(panel.get('svg').attributes('height')).toBe('182')
    expect(panel.findAll('[aria-label="指标"] button')).toHaveLength(3)
    width.mockReturnValue(760)
    await prev.trigger('click')
    expect(panel.emitted('inspect')?.at(-1)?.[1]).toBe(raw.data.job_buckets[3].at)
    expect(panel.get('svg').attributes('height')).toBe('474')
  } finally {
    panel.unmount()
    window.history.replaceState(null, '', url)
    width.mockRestore()
    height.mockRestore()
    metrics.mockRestore()
    request.mockRestore()
  }
})

const failedId = '00000000-0000-4000-8000-000000000031'
const latestId = '00000000-0000-4000-8000-000000000032'

function measuredSample() {
  const raw = splitSample()
  for (const bucket of raw.data.job_buckets.slice(1)) bucket.succeeded = bucket.failed = 0
  for (const bucket of raw.data.source_buckets) bucket.failed = 0
  raw.schema_version = 'system-monitor-v3'
  Object.assign(raw.data.segments[0], { sample_run_id: latestId, failed_run_id: failedId,
    succeeded_count: 1, failed_count: 1, skipped_count: 0 })
  Object.assign(raw.data.segments[1], { failed_run_id: null, succeeded_count: 0, failed_count: 0, skipped_count: 0 })
  return raw
}

it('validates exact v3 fields and keeps legacy counts unknown', () => {
  for (const raw of [sample(), splitSample()]) {
    expect(readTimeline(raw).segments[0]).toMatchObject({ failed_run_id: null, succeeded_count: null,
      failed_count: null, skipped_count: null })
    Object.assign(raw.data.segments[0], { failed_run_id: failedId })
    expect(() => readTimeline(raw)).toThrow()
  }
  for (const patch of [{ failed_run_id: 'private' }, { failed_count: -1 }, { succeeded_count: -1 },
    { skipped_count: -1 }, { skipped_count: 0.5 },
    { succeeded_count: null }, { account_id: 1 }, { failed_run_id: null }]) {
    const raw = measuredSample()
    Object.assign(raw.data.segments[0], patch)
    expect(() => readTimeline(raw)).toThrow()
  }
  const raw = measuredSample()
  expect(readTimeline(raw).segments[1].failed_count).toBe(0)
  Object.assign(raw.data.segments[1], { failed_run_id: failedId })
  expect(() => readTimeline(raw)).toThrow()
})

it('routes historical failures independently of the recovered run without persisting either ID', async () => {
  const graph = { edges: [], nodes: [{ id: 'job:calendar-refresh', type: 'job' as const, label: '任务',
    jobKey: 'calendar-refresh', status: 'SUCCEEDED', lanes: ['calendar'], evidence: 'OBSERVED' as const }] }
  const { selection } = useMonitorSelection()
  selection.cursorAt = start
  selection.entityId = graph.nodes[0].id
  const panel = mount(PipelineTopology, { props: { graph, selection, timeline: readTimeline(measuredSample()), historical: false } })
  try {
    for (const [name, id] of [['最新', latestId], ['失败', failedId]]) {
      await panel.findAll('aside button').find(b => b.text() === '追踪时段内' + name + '运行')!.trigger('click')
      expect(panel.emitted('task')?.at(-1)).toEqual(['calendar', true, 'calendar-refresh', id])
      expect(location.href + JSON.stringify(localStorage)).not.toContain(id)
    }
  } finally { panel.unmount() }
})

it.each([new ApiError(400, 'UNSUPPORTED_VERSION'), new ApiError(400, 'UNSUPPORTED_SCHEMA'),
  new ApiError(400, 'UNSUPPORTED_SCHEMA_VERSION')])(
  'retries a rejected timeline version once for %s', async error => {
    const request = vi.spyOn(api, 'request').mockRejectedValueOnce(error).mockResolvedValueOnce(splitSample())
    const panel = mount(MonitorTimeline)
    try {
      await panel.findAll('button')[1].trigger('click')
      await flushPromises()
      expect(request.mock.calls.map(([path]) => path.split('?')[1])).toEqual(['v=3&window=24h', 'v=2&window=24h'])
      expect(panel.emitted('history')).toHaveLength(1)
    } finally { panel.unmount(); request.mockRestore() }
  })

it.each([new ApiError(400, 'INVALID_REQUEST'), new ApiError(401, 'AUTH_REQUIRED'), new ApiError(403, 'ACCOUNT_ADMIN_REQUIRED'),
  new ApiError(500, 'INVALID_REQUEST'), new ApiError(400, 'INVALID_RESPONSE'), new ApiError(400, 'OTHER'),
  new SyntaxError(), { schema_version: 'system-monitor-v3', data: {} }])(
  'does not downgrade on authentication, transport or decoding errors %#', async value => {
    const request = vi.spyOn(api, 'request')
    if (value instanceof Error) request.mockRejectedValueOnce(value)
    else request.mockResolvedValueOnce(value)
    const panel = mount(MonitorTimeline)
    try {
      await panel.findAll('button')[1].trigger('click')
      await flushPromises()
      expect(request).toHaveBeenCalledTimes(1)
      expect(request).toHaveBeenCalledWith('/api/v1/system/monitor/timeline/?v=3&window=24h')
      expect(panel.emitted('history')).toBeUndefined()
    } finally { panel.unmount(); request.mockRestore() }
  })

it.each([
  ['zero job measurements', { succeeded_count: 0, failed_count: 0, status: 'SUCCEEDED',
    had_failure: false, recovered_in_bucket: false, failed_run_id: null }],
  ['missing job sample', { sample_run_id: null }],
  ['no measured failure', { failed_count: 0 }],
  ['hidden failure', { status: 'SUCCEEDED', had_failure: false, recovered_in_bucket: false, failed_run_id: null }],
  ['latest success without a success', { succeeded_count: 0 }],
  ['latest skip without a skip', { latest_status: 'SKIPPED', recovered_in_bucket: false }],
  ['latest failure without a failure', { status: 'SUCCEEDED', latest_status: 'FAILED', failed_count: 0,
    had_failure: false, recovered_in_bucket: false, failed_run_id: null }],
  ['different latest failure IDs', { latest_status: 'FAILED', recovered_in_bucket: false }],
  ['same recovered and failed IDs', { failed_run_id: latestId }],
  ['excess job successes', { succeeded_count: 2 }],
  ['excess job failures', { failed_count: 2 }],
  ['excess job skips', { skipped_count: 1 }],
  ['out-of-range bucket', { index: 288 }],
] as const)('rejects inconsistent v3 job segments with %s', (_, patch) => {
  const raw = measuredSample()
  Object.assign(raw.data.segments[0], patch)
  expect(() => readTimeline(raw)).toThrow()
})

it('checks worst status and cumulative job counts without changing bucket totals', () => {
  const raw = measuredSample()
  const job = raw.data.segments[0]
  Object.assign(raw.data.job_buckets[0], { skipped: 1, succeeded: 2, failed: 0 })
  Object.assign(job, { status: 'SUCCEEDED', had_failure: false, failed_count: 0, skipped_count: 1,
    recovered_in_bucket: false, failed_run_id: null })
  expect(() => readTimeline(raw)).toThrow()
  job.status = 'SKIPPED'
  raw.data.segments.push({ ...job, entity: 'job:fx-rate-refresh' })
  expect(() => readTimeline(raw)).toThrow()
  raw.data.job_buckets[0].skipped = 2
  expect(readTimeline(raw).buckets[0]).toMatchObject({ succeeded: 2, skipped: 2 })
})

it.each(['source:fx-rate', 'service:email_alerts'])('allows unmeasured %s heartbeats and checks measured requests', entity => {
  const raw = measuredSample()
  const source = raw.data.segments[1]
  source.entity = entity
  raw.data.source_buckets[0].failed = 0
  expect(readTimeline(raw).segments[1]).toMatchObject({ failed_count: 0, had_failure: true })
  Object.assign(source, { status: 'SUCCEEDED', latest_status: 'SUCCEEDED', had_failure: false })
  expect(readTimeline(raw).segments[1]).toMatchObject({ succeeded_count: 0, had_failure: false })
  Object.assign(source, { succeeded_count: 1 })
  expect(() => readTimeline(raw)).toThrow()
  raw.data.source_buckets[0].succeeded = 1
  expect(readTimeline(raw).segments[1].succeeded_count).toBe(1)
  Object.assign(source, { status: 'FAILED', had_failure: true, recovered_in_bucket: true })
  expect(() => readTimeline(raw)).toThrow()
  Object.assign(source, { failed_count: 1 })
  expect(() => readTimeline(raw)).toThrow()
  raw.data.source_buckets[0].failed = 1
  expect(readTimeline(raw).segments[1]).toMatchObject({ failed_run_id: null, sample_run_id: null })
})

it('requires a distinct sample for a skip following a failure', () => {
  const raw = measuredSample()
  Object.assign(raw.data.job_buckets[0], { succeeded: 0, skipped: 1 })
  Object.assign(raw.data.segments[0], { latest_status: 'SKIPPED', recovered_in_bucket: false,
    succeeded_count: 0, skipped_count: 1 })
  expect(readTimeline(raw).segments[0].latest_status).toBe('SKIPPED')
  Object.assign(raw.data.segments[0], { sample_run_id: failedId })
  expect(() => readTimeline(raw)).toThrow()
})

it.each(['succeeded', 'failed', 'skipped'] as const)('requires exact %s job totals even in a truncated job query', outcome => {
  const raw = measuredSample()
  raw.data.entity_type = 'job'
  raw.data.segments.pop()
  raw.data.truncated = true
  Object.assign(raw.data.truncation, { tables: ['JobRun'] })
  expect(readTimeline(raw).segments).toHaveLength(1)
  raw.data.job_buckets[1][outcome]++
  expect(() => readTimeline(raw)).toThrow()
})

it('shares a source bucket across measured source and service segments', () => {
  const raw = measuredSample()
  const source = raw.data.segments[1]
  Object.assign(source, { failed_count: 1 })
  raw.data.segments.push({ ...source, entity: 'service:email_alerts' })
  raw.data.source_buckets[0].failed = 1
  expect(() => readTimeline(raw)).toThrow()
  raw.data.source_buckets[0].failed = 2
  expect(readTimeline(raw).requests?.[0].failed).toBe(2)
})

it.each(['source:fx-rate', 'service:email_alerts'])('rejects state transitions on a single %s heartbeat', entity => {
  const raw = measuredSample()
  raw.data.entity_type = entity.split(':')[0]
  raw.data.segments.shift()
  raw.data.segments[0].entity = entity
  Object.assign(raw.data.job_buckets[0], { succeeded: 0, failed: 0 })
  expect(readTimeline(raw).segments[0].had_failure).toBe(true)
  Object.assign(raw.data.segments[0], { latest_status: 'SKIPPED' })
  expect(() => readTimeline(raw)).toThrow()
  Object.assign(raw.data.segments[0], { latest_status: 'SUCCEEDED', recovered_in_bucket: true })
  expect(() => readTimeline(raw)).toThrow()
})
