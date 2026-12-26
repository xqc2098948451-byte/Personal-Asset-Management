import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import * as charts from '../../charts/graph-echarts'
import { readSourcePage, readTimeline } from './contracts'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { api } from '../../api/client'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { monitorOptions } from '../../charts/monitor-options'
import { formalTaskRows } from './formal-task-catalog'
import { historicalGraph } from './monitor-series'
import { buildTopology, pipelineGraph, computeFullImpact, compactTopology, needsAttention, focusPath, readMonitorHealth, traverse, pathDiagnosis, type Entity, type Edge } from './monitor-topology'
import { useMonitorSelection } from './useMonitorSelection'
import RunTracePanel from './RunTracePanel.vue'
import PipelineTopology from './PipelineTopology.vue'

const directory = () => formalTaskRows([], [], []).rows
const graph = () => pipelineGraph(buildTopology(directory(), null, new Map()))

it('keeps shared fund receipts on their own branch even with a channel-level receipt', () => {
  const job_key = 'fund-nav-refresh'
  const branches = ['SP500', 'NASDAQ100', 'DIVIDEND', 'GOLD'].map(group => 'fund-nav-' + group)
  const collectors = { jobs: [{ job_key, run_id: 'run', status: 'SUCCEEDED' }],
    confirmed_collection: { sources: [{ source_id: 'SOURCE01', producer_job_key: job_key, evidence_run_id: 'run', status: 'HEALTHY' }] },
    lineage: { producers: [{ lane: 'fund-nav', job_key, sources: ['SOURCE01'] }], links: [] } }
  for (const active of branches) {
    const rows = branches.map(lane => ({ lane, name: lane, producer_job_key: job_key, status: 'PENDING',
      evidence_run_id: active === lane ? 'run' : null }))
    const data = buildTopology(rows as any, { collectors } as any, new Map())
    const observed = data.edges.filter(edge => edge.evidence === 'OBSERVED')
    expect(traverse(observed, 'source:SOURCE01', 'downstream')).toEqual(['job:' + job_key, 'dataset:' + active])
    for (const lane of branches) {
      const path = focusPath(data, 'dataset:' + lane, 'full', 'upstream')
      expect(path.upstream).toEqual(['job:' + job_key, 'source:SOURCE01'])
      expect([...path.edges].every(edge => edge.scope === lane)).toBe(true)
      expect([...path.edges].map(edge => edge.evidence)).toEqual(Array(2).fill(lane === active ? 'OBSERVED' : 'DECLARED'))
    }
  }
})

it('preserves formal backup, snapshot, bond and purchase failures in the local projection', () => {
  const links = [['service:daily-snapshot', 'service:backup'], ['dataset:monthly-snapshot', 'consumer:purchase']]
    .map(([source, target]) => ({ source, target }))
  const data = buildTopology([], { collectors: { jobs: [], lineage: { producers: [], links,
    derived: [{ id: 'bond-metrics', label: '债券指标' }] } },
    formal_backup: { daily: { status: 'VERIFIED' }, restore: { status: 'OVERDUE' } },
    formal_business: { daily_snapshot: { reason: 'SNAPSHOT_SYNC_FAILED' }, snapshot_missing: 1,
      purchase_execution: 1, bond_duration: 1 } } as any, new Map())
  for (const id of ['service:backup', 'service:daily-snapshot', 'dataset:monthly-snapshot', 'consumer:purchase', 'derived:bond-metrics']) {
    expect(data.impactByNode.get(id)).toBe('DIRECT_FAILURE')
    expect(data.nodes.find(n => n.id === id)?.status).not.toBe('UNKNOWN')
  }
})

it('uses exact split job identities, grouped roots, service units and all bank sources', () => {
  const { edges, nodes } = graph()
  const parents = (id: string) => edges.filter(edge => edge.target === id).map(edge => edge.source)
  expect(parents('dataset:fund-announcements-SP500')).toEqual(['job:purchase-constraint-sp500-refresh'])
  expect(parents('dataset:fund-announcements-NASDAQ100')).toEqual(['job:purchase-constraint-nasdaq100-refresh'])
  expect(parents('dataset:dividend-announcements')).toEqual(['job:purchase-constraint-dividend-refresh'])
  expect(parents('dataset:fund-nav-SP500')).toEqual(['job:fund-nav-refresh'])
  expect(parents('dataset:fx-rate')).toEqual(['job:fx-rate-refresh'])
  expect(parents('dataset:calendar')).toEqual(['job:calendar-refresh'])
  expect(parents('job:bond-quote-refresh')).toHaveLength(6)
  expect(nodes.find(node => node.id === 'service:email_alerts')?.lanes).toEqual(['email_alerts'])
  expect(new Set(nodes.map(node => node.id)).size).toBe(nodes.length)
  expect(edges.every(edge => edge.evidence === 'DECLARED')).toBe(true)
  expect(graph().problemIds.size).toBe(0)
  expect(compactTopology({ nodes, edges }, new Set()).nodes.length).toBeLessThanOrEqual(40)
})

it('matches component tasks to their parent drawer and requires matching evidence for solid lines', () => {
  const at = '2026-12-01T09:00:00Z'
  const base = directory().find(row => row.lane === 'gold-fees')!
  const check = { ...base, lane: 'fund-fees-GOLD', scheduled_slot: at, checked_at: at, evidence_run_id: 'same' }
  const row = { ...base, source_checks: [base, check] }
  const job = { job_id: '42', run_id: 'same', job_key: 'fund-product-summary-refresh', status: 'FAILED', scheduled_slot: at, last_success_at: at }
  const health = { collectors: { jobs: [job], lanes: [row] }, formal_runtime: { units: { 'pam-formal-db.service': 'active' } } }
  const result = buildTopology([row], health as any, new Map([[job.job_key, 7]]),
    [{ root: 'gold-fees', component: check.lane, id: 'lane:fund-fees-GOLD:JOB_ERROR' }, { id: 'job:42', root: 'job:42' }] as any)
  expect(result.problemIds.size).toBe(2)
  expect(result.problemIds.get('job:42')).toBe('job:' + job.job_key)
  expect(result.problemIds.get('lane:fund-fees-GOLD:JOB_ERROR')).toBe('dataset:fund-fees-GOLD')
  expect(result.nodes.find(n => n.id === 'job:' + job.job_key)).toMatchObject({ lanes: ['gold-fees'], version: 7, lastSuccess: at })
  expect(result.nodes.some(n => n.id === 'service:pam-formal-db.service')).toBe(true)
  expect(result.edges.filter(e => e.evidence === 'OBSERVED')).toEqual([
    { source: 'job:' + job.job_key, target: 'dataset:fund-fees-GOLD', scope: 'fund-fees-GOLD', evidence: 'OBSERVED' },
  ])
  job.run_id = 'other'
  expect(buildTopology([row], health as any, new Map()).edges.every(e => e.evidence === 'DECLARED')).toBe(true)
})

it('does not promote another bank or split job from one source attempt', () => {
  const at = '2026-12-01T09:00:00Z'
  const jobs = ['bond-quote-refresh', 'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh']
    .map((job_key, index) => ({ job_key, job_id: String(index), run_id: String(index), last_attempt_at: index === 2 ? null : at }))
  const sources = ['SOURCE05_BOC', 'SOURCE04', 'SOURCE05', 'SOURCE05_ICBC', 'SOURCE05_CMB', 'SOURCE05_CCB', 'SOURCE05_BOCOM']
    .map((source_id, index) => ({ source_id, latest_job_started_at: at, status: 'HEALTHY',
      evidence_run_id: index < 2 ? String(index) : null }))
  const data = buildTopology(directory(), { collectors: { jobs, confirmed_collection: { sources } } } as any, new Map())
  expect(data.edges.filter(edge => edge.evidence === 'OBSERVED').map(edge => [edge.source, edge.target])).toEqual([
    ['source:SOURCE05_BOC', 'job:bond-quote-refresh'],
    ['source:SOURCE04', 'job:purchase-constraint-sp500-refresh'],
  ])
})

it('traverses both directions breadth first, excluding siblings, duplicates and cycles', () => {
  const edges: Edge[] = ['ab', 'bc', 'bd', 'ce', 'de', 'eb', 'xb'].map(([source, target]) => ({ source, target, evidence: 'DECLARED' }))
  expect(traverse(edges, 'b', 'downstream', 1)).toEqual(['c', 'd'])
  expect(traverse(edges, 'b', 'downstream', 'full')).toEqual(['c', 'd', 'e'])
  expect(traverse(edges, 'c', 'upstream', 'full')).toEqual(['b', 'a', 'e', 'x', 'd'])
  const path = focusPath(graph(), 'dataset:fund-nav-SP500', 'full')
  expect(path.upstream).toEqual(['job:fund-nav-refresh', 'source:SOURCE01'])
  expect(path.ids.has('dataset:fund-nav-NASDAQ100')).toBe(false)
})

it('builds a five-column SVG-compatible graph with plain tooltips and dimmed neighbors', () => {
  const data = graph()
  data.edges[0].evidence = 'OBSERVED'
  const id = 'dataset:calendar'
  const path = focusPath(data, id, 1).ids
  const option = monitorOptions(data, path, id, 'dark', 800)
  const series = option.series[0] as any
  expect(option.tooltip.renderMode).toBe('richText')
  expect(series.layout).toBe('none')
  const source = series.data.find((node: any) => node.id === 'source:SOURCE04')
  expect(source.tooltip.formatter()).toContain('基金申购公告来源')
  expect(source.tooltip.formatter()).not.toMatch(/SOURCE04|DECLARED|UNKNOWN/)
  expect(series.links[0].tooltip.formatter()).toContain('实测关联')
  expect(series.roam).toBe(true)
  expect(series.scaleLimit).toEqual({ min: 0.5, max: 2.2 })
  const x = new Map(series.data.map((n: any) => [n.id, n.x]))
  for (const [i, type] of ['source', 'job', 'dataset', 'consumer', 'service'].entries()) {
    const nodes = data.nodes.filter(n => n.type === type)
    expect(new Set(nodes.map(n => x.get(n.id)))).toEqual(new Set([160 * i]))
  }
  expect(series.links.slice(0, 2).map((edge: any) => edge.lineStyle.type)).toEqual(['solid', 'dashed'])
  expect(series.data.find((node: any) => node.id === id).itemStyle.opacity).toBe(1)
  expect(series.data.find((node: any) => node.id === 'dataset:fx-rate').itemStyle.opacity).toBeLessThan(1)
})

it('uses expandable mobile paths at 390px and 640px and restores the graph above 640px', async () => {
  let width = 390
  let resize = () => {}
  vi.stubGlobal('matchMedia', (query: string) => ({
    get matches() { return width <= Number(query.match(/(\d+)px/)?.[1]) },
    addEventListener: (_: string, fn: () => void) => { resize = fn },
    removeEventListener: vi.fn(),
  }))
  const { selection, selectEntity } = useMonitorSelection()
  const data = graph()
  selectEntity(data.nodes.find(node => node.id === 'dataset:fx-rate'))
  const wrapper = mount(PipelineTopology, { props: { graph: data, selection, historical: false, onSelectEntity: selectEntity } })
  try {
    await flushPromises()
    expect(wrapper.findAll('.paths details')).toHaveLength(3)
    expect(wrapper.get('.paths').text()).toContain('美元中间价')
    await wrapper.get('.paths button').trigger('click')
    expect(selection.sourceIdentifier).toBe('fx-rate')
    expect(useMonitorSelection().selection.entityId).toBeNull()
    width = 640
    resize()
    await flushPromises()
    expect(wrapper.find('.viewport').exists()).toBe(false)
    width = 641
    resize()
    await flushPromises()
    expect(wrapper.find('.viewport').exists()).toBe(true)
  } finally { wrapper.unmount(); vi.unstubAllGlobals() }
})

it('routes issues and task drawers through the same selection without modal overlap or extra requests', async () => {
  const transport = fixtureTransport()
  vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    const issue = wrapper.get<HTMLDialogElement>('#monitor-problems')
    const task = wrapper.get<HTMLDialogElement>('.collection-tasks dialog')
    for (const { element } of [issue, task]) {
      element.showModal = () => { element.open = true }
      element.close = () => { element.open = false; element.dispatchEvent(new Event('close')) }
    }
    const picker = wrapper.get<HTMLSelectElement>('.pipeline select')
    await wrapper.get('[data-open-problems]').trigger('click')
    await issue.get('.problem-body button').trigger('click')
    expect(issue.element.open).toBe(false)
    expect(picker.element.value).toBeTruthy()
    await wrapper.get('.pipeline aside button[aria-haspopup="dialog"]').trigger('click')
    expect(issue.element.open).toBe(true)
    expect(issue.get('header').text()).toContain('共')
    issue.element.close()
    await picker.setValue('dataset:fx-rate')
    expect(wrapper.get('.pipeline aside').text()).not.toContain('关联问题')
    await wrapper.get('[aria-label="筛选任务 美元/人民币中间价"]').trigger('click')
    expect(wrapper.findAll('.task-row')).toHaveLength(1)
    for (let i = 0; i < 2; i++) {
      await wrapper.get('[aria-label="打开任务 美元/人民币中间价"]').trigger('click')
      await flushPromises()
      expect(task.element.open).toBe(true)
      expect(issue.element.open).toBe(false)
      task.element.close()
      await flushPromises()
    }
    await picker.setValue('')
    await wrapper.get('button[aria-label="查看收盘收益率曲线详情"]').trigger('click')
    await flushPromises()
    expect(picker.element.value).toBe('dataset:yield-curve')
    await task.findAll('button').find(b => b.text() === '在拓扑中查看')!.trigger('click')
    expect(task.element.open).toBe(false)
    expect(transport.calls.map(call => call.path).sort()).toEqual(['/api/v1/system/health/', '/api/v1/system/monitor/timeline/?v=3&window=24h', '/api/v1/system/settings/'])
  } finally { wrapper.unmount() }
})

it('rolls up revisions, preserves receipt and isolates shared announcement evidence from the failing job', () => {
  const at = '2026-12-01T09:00:00Z'
  const before = '2026-11-30T09:00:00Z'
  const item = { identifier: 'child0', status: 'FAILED', collection_source_id: 'SOURCE04',
    evidence_scope: 'MARKET_SOURCE_REVISION', last_attempt_at: at }
  const sources = [...Array.from({ length: 1200 }, (_, i) => ({ ...item, identifier: 'child' + i })),
    { ...item, last_attempt_at: before, status: 'HEALTHY' },
    { ...item, status: 'HEALTHY', evidence_scope: 'SOURCE_IDENTIFIER' },
    { ...item, identifier: 'email_alerts' }, { ...item, identifier: 'other', collection_source_id: null }]
  const row = { ...directory().find(r => r.lane === 'gold-announcements')!, status: 'PARTIAL' as const,
    checked_at: at, scheduled_slot: at, failed_items: [{ code: '018044', reason: 'SOURCE_FAILED', checked_at: at }] }
  const job = { job_id: '1', job_key: 'purchase-constraint-gold-refresh', status: 'FAILED', last_attempt_at: at,
    last_success_at: before, scheduled_slot: at, config_version: 9, run_id: 'target', error_summary: 'timeout' }
  const health = { collectors: { sources, lanes: [row], jobs: [job], confirmed_collection: {
    sources: [{ source_id: 'SOURCE04', status: 'HEALTHY', latest_job_started_at: at }] } } }
  const result = buildTopology([row], health as any, new Map([[job.job_key, 5]]))
  const channel = result.nodes.find(n => n.id === 'source:SOURCE04')!
  expect(result.nodes.filter(n => n.type === 'source')).toHaveLength(2)
  expect(channel.channel).toMatchObject({ total: 1200, failed: 1200, receipt: 'HEALTHY' })
  expect(channel.channel?.unhealthySamples).toHaveLength(6)
  expect(result.nodes.find(n => n.id === 'source:unmapped')?.channel?.unmapped).toEqual(['other · FAILED'])
  const id = 'dataset:gold-announcements'
  expect(result.nodes.find(n => n.id === id)).toMatchObject({ lastSuccess: before, version: 9, runId: 'target' })
  const diagnosis = result.diagnoses.get(id)!
  expect(diagnosis.stages.map(s => s.status)).toEqual(['SUSPECTED', 'FAILED', 'PARTIAL', 'AFFECTED'])
  expect(diagnosis.primaryFaultStage).toBe('job')
  expect(diagnosis.codes).toEqual(['018044'])
  expect(diagnosis.summary).toContain('请求超时')
  const series = monitorOptions(result, new Set(), null, 'light', 800).series[0] as any
  expect(series.data.find((n: any) => n.id === id)).toMatchObject({ symbol: 'diamond', label: { fontWeight: 'bold' } })
  expect(series.links.find((e: Edge) => e.target === id).lineStyle.color).toBe('#B83344')
  expect(series.links.find((e: Edge) => e.source === id).lineStyle.color).toBe('#B46A14')
  const history = historicalGraph(pipelineGraph(result), undefined, at)
  expect(JSON.stringify(history)).not.toMatch(/runId|lastSuccess|version|channel|abnormal/)
  expect(history.diagnoses).toBeUndefined()
})

it('prefers declared shared producers and isolates the successful sibling from unresolved failure', () => {
  const job_key = 'purchase-constraint-refresh'
  const rows = directory().filter(row => row.lane.startsWith('fund-announcements-')).map((row, i) => ({
    ...row, status: i ? 'UNCHANGED' : 'FAILED', evidence_run_id: 'new',
    today: i ? null : { unresolved: { job_key, run_id: 'old' } },
  }))
  const collectors = { jobs: [{ job_key, run_id: 'new', status: 'FAILED' }],
    lineage: { producers: rows.map(({ lane }) => ({ lane, job_key, sources: ['SOURCE04'] })), links: [] } }
  const result = buildTopology(rows as any, { collectors } as any, new Map())
  expect(result.diagnoses.get('dataset:' + rows[0].lane)).toMatchObject({ jobKey: job_key, runId: 'old' })
  expect(result.diagnoses.get('dataset:' + rows[1].lane)?.primaryFaultStage).toBeUndefined()
  expect(result.diagnoses.get('dataset:' + rows[1].lane)?.impact).toBeUndefined()
  expect(result.impactByNode.get('dataset:' + rows[1].lane)).toBe('UNAFFECTED')
  expect(result.impactByNode.get('dataset:' + rows[0].lane)).toBe('DIRECT_FAILURE')
})

it('keeps all failing banks, ignores disabled sources and verifies healthy paths', () => {
  const row = { ...directory().find(r => r.lane === 'abc-bond')!, status: 'UNCHANGED' as const, evidence_run_id: 'r' }
  const job = { job_key: 'bond-quote-refresh', status: 'SUCCEEDED', run_id: 'r', enabled: true }
  const sources = graph().edges.filter(e => e.target === 'job:bond-quote-refresh').map((edge, i) => ({
    source_id: edge.source.slice(7), status: i < 3 ? 'FAILED' : 'HEALTHY', enabled: i !== 0, evidence_run_id: 'r',
  }))
  const diagnose = () => buildTopology([row], { collectors: { jobs: [job], confirmed_collection: { sources } } } as any,
    new Map()).diagnoses.get('dataset:abc-bond')!
  expect(diagnose().failingSources).toHaveLength(2)
  sources.forEach(s => { s.status = 'HEALTHY' })
  expect(diagnose().stages.at(-1)?.status).toBe('HEALTHY')
  job.enabled = false
  job.status = 'FAILED'
  expect(diagnose().primaryFaultStage).toBeUndefined()
})

it('retains portfolio disclosure counters and the additive manifest in health', async () => {
  const raw = structuredClone(await fixtureTransport().request<any>('/api/v1/system/health/'))
  const counts = { held_equity_count: 5, covered_count: 3, pending_count: 2, latest_report_end_date: '2026-09-30',
    failure_reasons: { SOURCE_FAILED: 1 } }
  raw.data.collectors.lanes = [{ ...directory()[0], lane: 'fund-portfolio', ...counts }]
  raw.data.collectors.lineage = { producers: [{ job_key: 'fund-portfolio-refresh', lane: 'fund-portfolio',
    sources: ['fund-portfolio'] }], links: [] }
  const health = readMonitorHealth(raw)
  expect(health.collectors.lanes![0]).toMatchObject(counts)
  const graph = buildTopology(health.collectors.lanes!, health, new Map())
  expect(graph.diagnoses.get('dataset:fund-portfolio')?.completeness).toContain('仍有 2 只待补充')
  raw.data.formal_business = { accounts: 6, assessed: 6, bond_duration: 0, bond_ytm: 0, purchase_execution: 0,
    snapshot_period: '2026-10', snapshot_due: false, snapshot_missing: null,
    daily_snapshot: { status: 'PARTIAL', reason: 'DAILY_SNAPSHOT_MISSING', missing: 3 } }
  const transport = fixtureTransport({ '/api/v1/system/health/': raw })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    expect(wrapper.get('[data-problem-root="daily-snapshot"]').text()).toContain('日资产快照')
    expect(wrapper.get('.collection-tasks').text()).toContain('底仓披露已覆盖 3/5 只')
    await wrapper.get('.pipeline select').setValue('dataset:fund-portfolio')
    expect(wrapper.get('.pipeline aside').text()).toContain('仍有 2 只待补充')
  } finally { wrapper.unmount(); request.mockRestore() }
})

it.each(['matched', 'wrong job', 'wrong run'])('verifies off-page detail by job and run — %s', async mode => {
  const runId = '00000000-0000-4000-8000-000000000032'
  const scheduled_slot = '2026-12-01T01:20:00Z'
  const evidence = { complete: false, truncated: false }
  const schedule = { scheduled_slot, coalesced_slots: 0 }
  const run = { ...schedule, job_key: mode === 'wrong job' ? 'fund-nav-refresh' : 'calendar-refresh',
    run_id: mode === 'wrong run' ? runId.slice(0, -1) + '3' : runId, status: 'FAILED',
    attempt: 1, finished_at: scheduled_slot, first_started_at: scheduled_slot,
    config_version: 1, fencing_generation: 1, duration_ms: 0 }
  const data = { ...evidence, run, spans: [], milestones: [],
    attempts: [{ number: 1, status: 'FAILED', started_at: scheduled_slot, finished_at: scheduled_slot,
      duration_ms: 0, fencing_generation: 1 }],
    facets: { evidence, schedule, execution: { status: 'FAILED', attempt_count: 1 },
      inputs: { lane: 'calendar', latest_source_as_of: null }, outputs: { batch_count: 0, last_success_data_date: null },
      quality: { failed_attempts: 1 }, version: { config_version: 1, previous_config_version: null, bindings_changed: null } } }
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce({ schema_version: 'system-monitor-v1',
    data: { runs: [], next_cursor: null } }).mockResolvedValueOnce({ schema_version: 'system-monitor-v1', data })
  const panel = mount(RunTracePanel, { props: { enabled: true, trace: true, jobs: ['calendar-refresh'], runId } })
  try {
    await flushPromises()
    expect(request.mock.calls.at(-1)?.[0]).toBe('/api/v1/system/monitor/runs/' + runId + '/')
    if (mode === 'matched') expect(panel.get('details').text()).toContain(runId)
    else {
      expect(panel.get('[role=alert]').text()).toContain('读取失败')
      expect(panel.find('article').exists()).toBe(false)
    }
  } finally { panel.unmount(); request.mockRestore() }
})


it('keeps dense one-hop and alert labels and resolves hollow symbols from theme tokens', () => {
  const nodes = Array.from({ length: 50 }, (_, i) => entity(String(i), 'job'))
  nodes[1].status = 'DISABLED'
  nodes[2].status = 'FAILED'
  Object.assign(nodes[3], { status: 'SUCCEEDED', hadFailure: true, recoveredInBucket: true })
  nodes[4].status = 'SUCCEEDED'
  const edges: Edge[] = [{ source: '1', target: '0', evidence: 'DECLARED' },
    { source: '0', target: '4', evidence: 'OBSERVED' }]
  const root = document.documentElement.style
  root.setProperty('--pam-warning', '#ab6100')
  try {
    const series = monitorOptions({ nodes, edges }, new Set(), '0', 'light', 920, 300).series[0] as any
    const items = series.data.slice(0, 6)
    expect(items.map((n: any) => n.label.show)).toEqual([true, true, true, true, true, false])
    expect(items.map((n: any) => n.symbol)).toEqual(['circle', 'rect', 'diamond', 'diamond', 'circle', 'circle'])
    expect(items[0].itemStyle).toMatchObject({ color: '#FFFFFF', borderColor: '#59677B' })
    expect(items[2].itemStyle.color).toBe('#B83344')
    expect(items[3].itemStyle).toMatchObject({ color: '#FFFFFF', borderColor: '#ab6100' })
    expect(items[3].tooltip.formatter()).toContain('最新运行')
    expect(items[4].itemStyle.color).toBe('#0F766E')
    expect(compactTopology({ nodes, edges }, new Set()).nodes).toContain(nodes[3])
  } finally { root.removeProperty('--pam-warning') }
})

function entity(id: string, type: Entity['type']): Entity {
  return { id, type, label: id, lanes: [], evidence: 'DECLARED', status: 'UNKNOWN' }
}

it('uncrosses reversed pairs deterministically without reordering the input', () => {
  const nodes = [entity('a', 'source'), entity('b', 'source'), entity('c', 'job'), entity('d', 'job')]
  const edges: Edge[] = [{ source: 'a', target: 'd', evidence: 'DECLARED' },
    { source: 'b', target: 'c', evidence: 'DECLARED' }]
  const layout = () => {
    const data = monitorOptions({ nodes, edges }, new Set(), null, 'light', 750).series[0].data
    return Object.fromEntries((data as { id: string; y: number }[]).map(n => [n.id, n.y]))
  }
  const y = layout()
  expect((y.a - y.b) * (y.d - y.c)).toBeGreaterThan(0)
  expect(layout()).toEqual(y)
  expect(nodes.map(n => n.id)).toEqual(['a', 'b', 'c', 'd'])
})

it('keeps graph roam across SVG updates and clears it on a fresh option', () => {
  const chart = charts.init(null, undefined, { renderer: 'svg', ssr: true, width: 800, height: 420 })
  try {
    const option = () => monitorOptions(graph(), new Set(), null, 'light', 800)
    const view = () => (chart.getOption().series as { zoom: number; center: unknown }[])[0]
    chart.setOption(option())
    chart.dispatchAction({ type: 'graphRoam', seriesIndex: 0, zoom: 1.5, originX: 200, originY: 120 })
    chart.dispatchAction({ type: 'graphRoam', seriesIndex: 0, dx: 25, dy: 30 })
    expect(view().zoom).toBeCloseTo(1.5)
    const center = view().center
    expect(center).toBeTruthy()
    chart.setOption(option(), false)
    expect(view()).toMatchObject({ zoom: 1.5, center })
    chart.setOption(option(), true)
    expect(view().zoom).toBe(1)
    expect(view().center).toBeNull()
  } finally { chart.dispose() }
})

it('preserves the viewport on polling and only resizes on dimension changes', async () => {
  let width = 800
  let notify = () => {}
  vi.stubGlobal('ResizeObserver', class {
    constructor(callback: () => void) { notify = callback }
    observe() {}
    disconnect() {}
  })
  const size = vi.spyOn(Element.prototype, 'clientWidth', 'get').mockImplementation(() => width)
  const wrapper = mount(PipelineTopology, { props: { graph: graph(), selection: useMonitorSelection().selection, historical: false } })
  try {
    await flushPromises()
    const transform = () => wrapper.get('.viewport svg .world').attributes('transform')
    expect(wrapper.findAll('.depth text')).toHaveLength(7)
    const initial = transform()
    await wrapper.get('[aria-label="放大"]').trigger('click')
    const zoomed = transform()
    expect(zoomed).not.toBe(initial)
    notify()
    await wrapper.setProps({ graph: graph() })
    expect(transform()).toBe(zoomed)
    width = 900
    notify()
    await flushPromises()
    const resized = transform()
    expect(resized).not.toBe(zoomed)
    notify()
    await flushPromises()
    expect(transform()).toBe(resized)
    await wrapper.findAll('button').find(b => b.text() === '适配')!.trigger('click')
    expect(transform()).not.toBe(resized)
  } finally {
    wrapper.unmount()
    size.mockRestore()
    vi.unstubAllGlobals()
  }
})

it('indexes large paths once per operation, including oversized compact candidates', () => {
  const nodes = Array.from({ length: 240 }, (_, i) => entity(String(i), 'dataset'))
  const edges: Edge[] = nodes.slice(1).map((node, i) => ({ source: String(i), target: node.id, evidence: 'DECLARED' }))
  const scan = vi.spyOn(edges, Symbol.iterator)
  const large = { nodes, edges }
  expect(focusPath(large, '120', 'full').ids.size).toBe(240)
  expect(scan).toHaveBeenCalledTimes(1)
  expect(compactTopology(large, new Set(['120'])).nodes.map(n => n.id)).toEqual(['120'])
  expect(scan).toHaveBeenCalledTimes(2)
  expect(monitorOptions(large, new Set(), null, 'light', 900).series[0].data).toHaveLength(240)
  const built = graph()
  const job = built.nodes.find(n => n.id === 'job:calendar-refresh')!
  const values = vi.spyOn(built.diagnoses, 'values')
  expect(pathDiagnosis(built, job)?.lane).toBe('calendar')
  expect(values).not.toHaveBeenCalled()
})

it('isolates both directions at a shared job, revisits scopes, and counts hops by breadth', () => {
  const edges: Edge[] = []
  const job = 'job:bond-quote-refresh'
  for (const [source, scope, target] of [
    ['SOURCE06', 'bond_contract', 'bond-contract'], ['SOURCE05', 'bond_quote', 'abc-bond'],
  ]) {
    edges.push({ source: 'source:' + source, target: job, scope, evidence: 'DECLARED' },
      { source: job, target: 'dataset:' + target, scope, evidence: 'DECLARED' },
      { source: 'host:h', target: 'source:' + source, evidence: 'DECLARED' },
      { source: 'dataset:' + target, target: 'consumer:bonds', evidence: 'DECLARED' })
  }
  expect(traverse(edges, 'source:SOURCE06', 'downstream', 2)).toEqual([job, 'dataset:bond-contract'])
  expect(traverse(edges, 'source:SOURCE06', 'downstream')).not.toContain('dataset:abc-bond')
  expect(traverse(edges, 'dataset:abc-bond', 'upstream')).not.toContain('source:SOURCE06')
  const path = focusPath({ nodes: [], edges }, 'source:SOURCE06', 3, 'downstream')
  expect(path.upstream).toEqual([])
  expect(path.downstream).toEqual([job, 'dataset:bond-contract', 'consumer:bonds'])
  expect(focusPath({ nodes: [], edges }, job, 1, 'upstream').downstream).toEqual([])
  expect(traverse(edges, 'host:h', 'downstream', 3)).toEqual([
    'source:SOURCE06', 'source:SOURCE05', job, 'dataset:bond-contract', 'dataset:abc-bond'])
})

it('keeps full impact across compact views and blocks monitor, skip and healthy sibling propagation', () => {
  const nodes = Array.from({ length: 50 }, (_, i) => entity('job:' + i, 'job'))
  nodes[0].status = 'FAILED'
  nodes.push({ ...entity('dataset:ok', 'dataset'), status: 'UNCHANGED' },
    { ...entity('dataset:later', 'dataset'), status: 'NOT_DUE' },
    { ...entity('job:skip', 'job'), status: 'SKIPPED' })
  const edges: Edge[] = ['job:1', 'job:2', 'job:3', 'dataset:ok', 'dataset:later', 'job:skip']
    .map(target => ({ source: 'job:0', target, evidence: 'DECLARED' }))
  edges[0].grade = 'CONSUMPTION_CONFIRMED'
  edges[1].relation = 'MONITORS'
  edges.push({ source: 'job:3', target: 'job:4', evidence: 'DECLARED' },
    { source: 'job:4', target: 'job:5', evidence: 'DECLARED' })
  const impactByNode = computeFullImpact({ nodes, edges })
  expect([...impactByNode.values()].slice(0, 5)).toEqual([
    'DIRECT_FAILURE', 'CONFIRMED_IMPACT', 'UNKNOWN', 'POTENTIAL_IMPACT', 'POTENTIAL_IMPACT'])
  for (const id of ['dataset:ok', 'dataset:later', 'job:skip']) expect(impactByNode.get(id)).toBe('UNAFFECTED')
  const full = { nodes, edges, impactByNode }
  const compact = compactTopology(full, new Set(['job:4', 'job:5', ...nodes.slice(7, 45).map(n => n.id)]))
  expect(compact.nodes).not.toContain(nodes[3])
  expect(compact.impactByNode).toBe(impactByNode)
  for (const view of [full, compact]) {
    const series = monitorOptions(view, new Set(), null, 'light', 800).series[0] as any
    expect(series.links.find((e: Edge) => e.target === 'job:5').lineStyle.color).toBe('#B46A14')
  }
})

it('projects an old shared bond manifest without crossing into quotes or losing monthly history', () => {
  const job_key = 'bond-quote-refresh'
  const collectors = { jobs: [], lineage: { producers: [
    { job_key, lane: 'abc-bond', sources: ['SOURCE05'] },
    { job_key, lane: 'bond-contract', sources: ['SOURCE06'] },
  ], links: [{ source: 'dataset:monthly-snapshot', target: 'consumer:history' }] },
  confirmed_collection: { sources: [{ source_id: 'SOURCE06', status: 'FAILED' }] } }
  const data = buildTopology([], { collectors } as any, new Map())
  expect(data.impactByNode.get('dataset:abc-bond')).toBe('UNKNOWN')
  expect(data.impactByNode.get('dataset:bond-contract')).toBe('POTENTIAL_IMPACT')
  expect(focusPath(data, 'source:SOURCE06', 'full').ids.has('dataset:abc-bond')).toBe(false)
  expect(traverse(data.edges, 'dataset:monthly-snapshot', 'downstream')).toContain('consumer:history')
})

it('rejects malformed binding and evidence metadata while retaining the v1 decoder', async () => {
  const raw = structuredClone(await fixtureTransport().request<any>('/api/v1/system/health/'))
  for (const invalid of [
    { hosts: [{ id: 'bad host', sources: [] }] }, { derived: [{ id: 'bond-metrics', label: 1 }] },
    { clusters: [{ id: 'test', label: 'test', members: ['other:invalid'] }] },
    { binding_scopes: [{ job_key: 'job', lane: 'lane', component: 'lane', sources: [], scope: [] }] },
    { extra_links: [{ source: 'dataset:a', target: 'consumer:b', relation: 'CONSUMES', scope: null, evidence: 'MAYBE' }] },
  ]) {
    raw.data.collectors.lineage = { producers: [], links: [], ...invalid }
    expect(() => readMonitorHealth(raw)).toThrow()
  }
})

// Set PAM_LINEAGE_TEST_DIR for both pytest and Vitest to exercise actual serialized responses.
const contractDir = process.env.PAM_LINEAGE_TEST_DIR
if (contractDir) it('decodes the Django health, cursor and timeline envelopes', () => {
  const read = (name: string) => JSON.parse(readFileSync(join(contractDir, name + '.json'), 'utf8'))
  for (const name of ['shared', 'split']) {
    const health = readMonitorHealth(read(name))
    const data = buildTopology(health.collectors.lanes!, health, new Map())
    expect(data.diagnoses.get('dataset:fund-portfolio')?.completeness).toContain('仍有 2 只待补充')
    const downstream = traverse(data.edges, 'source:SOURCE06', 'downstream')
    expect(downstream).toEqual(expect.arrayContaining(['dataset:bond-contract', 'derived:bond-metrics', 'consumer:bonds',
      'job:formal-account-refresh', 'dataset:monthly-snapshot', 'consumer:history']))
    expect(downstream).not.toContain('dataset:abc-bond')
    expect(traverse(data.edges, 'dataset:abc-bond', 'upstream')).not.toContain('source:SOURCE06')
    expect(data.nodes.some(n => n.type === 'host' && n.id === 'host:eid.csrc.gov.cn')).toBe(true)
    expect(data.nodes.some(n => n.type === 'derived' && n.id === 'derived:bond-metrics')).toBe(true)
    expect(traverse(data.edges, 'job:fund-product-summary-refresh', 'downstream', 1)).toContain('dataset:fund-fees-DIVIDEND')
    expect(data.diagnosesByNode.get('dataset:dividend-fees')?.map(d => d.component))
      .toEqual(['dividend-fees', 'fund-fees-DIVIDEND'])
    expect(data.diagnosesByNode.get('consumer:funds')?.filter(d => d.lane === 'dividend-fees').map(d => d.jobKey))
      .toEqual(expect.arrayContaining(['dividend-fee-refresh', 'fund-product-summary-refresh']))
    const producer = health.collectors.lineage?.producers.find(p => p.lane === 'fund-announcements-SP500')
    expect(producer?.job_key).toBe(name === 'split' ? 'purchase-constraint-sp500-refresh' : 'purchase-constraint-refresh')
    expect(data.nodes.filter(n => n.id.startsWith('source:SOURCE05') && n.status === 'UNKNOWN')).toHaveLength(6)
  }
  const health = readMonitorHealth(read('large'))
  const channel = buildTopology([], health, new Map()).nodes.find(n => n.id === 'source:SOURCE06')?.channel
  expect(channel).toMatchObject({ total: 1007, unknown: 1007, paginated: true })
  const pages = Array.from({ length: 11 }, (_, i) => readSourcePage(read('page-' + i)))
  expect(new Set(pages.flatMap(p => p.sources.map(s => s.source_id))).size).toBe(channel?.total)
  const old = readTimeline(read('timeline1'))
  const current = readTimeline(read('timeline2'))
  expect(current.buckets).toMatchObject(old.buckets)
  expect(current.requests).toHaveLength(288)
})

it('filters the picker independently of the graph and labels paginated fund sources', async () => {
  const data = graph()
  const source = data.nodes.find(n => n.id === 'source:SOURCE04')!
  source.channel = { total: 2, failed: 0, partial: 0, degraded: 0, unknown: 0, paginated: true,
    unhealthySamples: [], unmapped: [] }
  const { selection } = useMonitorSelection()
  selection.entityId = source.id
  const page = (kind: string, next_cursor: string | null) => ({ schema_version: 'system-monitor-v1', data: {
    sources: [{ source_id: kind, identifier: 'eid-purchase-monitor-' + kind + '-000307', version: 'v1',
      status: 'HEALTHY', last_attempt_at: null, last_outcome: null, enabled: true }], next_cursor,
  } })
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(page('catalog', 'next')).mockResolvedValueOnce(page('document', null))
  const panel = mount(PipelineTopology, { props: { graph: data, selection, historical: false } })
  try {
    await panel.get('input[type=search]').setValue('申购公告')
    const options = panel.findAll('optgroup option')
    expect(options.length).toBeGreaterThan(0)
    expect(options.every(option => option.text().includes('申购公告'))).toBe(true)
    await panel.get('aside details button').trigger('click')
    await flushPromises()
    expect(panel.text()).toContain('已加载 1 / 总计 2 条')
    expect(panel.get('aside article strong').text()).toContain('易方达黄金ETF联接A · 000307 · 基金申购公告目录')
    await panel.findAll('button').find(b => b.text() === '加载更多')!.trigger('click')
    await flushPromises()
    expect(panel.text()).toContain('已加载 2 / 总计 2 条')
    expect(panel.text()).toContain('基金申购公告原文')
    expect(panel.get('aside article details').attributes('open')).toBeUndefined()
  } finally { panel.unmount(); request.mockRestore() }
})

it('keeps FAILED then SKIPPED visible as an unrecovered historical fault and counts it for neighbors', () => {
  const start = '2026-12-01T00:00:00Z'
  const id = 'job:calendar-refresh'
  const buckets = Array.from({ length: 288 }, (_, i) => ({
    at: new Date(Date.parse(start) + i * 300000).toISOString(), n: 0, small_sample: true,
    succeeded: 0, failed: 0, skipped: 0, retries: 0, coalesced_slots: 0,
  }))
  const timeline = readTimeline({ schema_version: 'system-monitor-v3', data: {
    start, end: '2026-12-02T00:00:00Z', window: '24h', entity_type: 'all', entity_id: null,
    bucket_seconds: 300, truncated: false, annotations: [], coverage_notes: [], unsupported_entities: [],
    truncation: { tables: [], row_cap: 12000, event_cap: 256 },
    job_buckets: buckets.map((b, i) => ({ ...b, failed: Number(i === 0), skipped: Number(i === 0),
      job_p50_ms: null, job_p95_ms: null })),
    source_buckets: buckets.map(b => ({ ...b, source_p50_ms: null, source_p95_ms: null })),
    segments: [{ index: 0, entity: id, status: 'FAILED', latest_status: 'SKIPPED',
      had_failure: true, recovered_in_bucket: false, succeeded_count: 0, failed_count: 1, skipped_count: 1,
      sample_run_id: '00000000-0000-4000-8000-000000000032', failed_run_id: '00000000-0000-4000-8000-000000000031' }],
  } })
  const live = graph()
  const history = historicalGraph(live, timeline, start)
  const node = history.nodes.find(n => n.id === id)!
  expect(node).toMatchObject({ status: 'SKIPPED', hadFailure: true, recoveredInBucket: false,
    faultRunId: timeline.segments[0].failed_run_id })
  expect(needsAttention(node)).toBe(true)
  expect(needsAttention({ ...node, hadFailure: false })).toBe(false)
  expect(history.nodes.length).toBeGreaterThan(40)
  expect(compactTopology(history, new Set()).nodes).toContain(node)
  const series = monitorOptions(history, new Set(), null, 'light', 800).series[0] as any
  const item = series.data.find((n: Entity) => n.id === id)
  expect(item).toMatchObject({ symbol: 'diamond', itemStyle: { color: '#B83344' }, label: { fontWeight: 'bold' } })
  expect(item.tooltip.formatter()).toContain('未观察到恢复')
  const { selection } = useMonitorSelection()
  selection.entityId = 'dataset:calendar'
  selection.cursorAt = start
  const panel = mount(PipelineTopology, { props: { graph: live, selection, timeline, historical: false } })
  try { expect(panel.get('aside').text()).toContain('相邻已确认故障 1') }
  finally { panel.unmount() }
})
