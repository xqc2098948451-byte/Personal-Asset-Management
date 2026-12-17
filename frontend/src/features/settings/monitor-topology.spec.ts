import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { api } from '../../api/client'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { monitorOptions } from '../../charts/monitor-options'
import { formalTaskRows } from './formal-task-catalog'
import { historicalGraph } from './monitor-series'
import { buildTopology, compactTopology, focusPath, traverse, type Edge } from './monitor-topology'
import { useMonitorSelection } from './useMonitorSelection'
import PipelineTopology from './PipelineTopology.vue'

const directory = () => formalTaskRows([], [], []).rows
const graph = () => buildTopology(directory(), null, new Map())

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
  const check = { ...base, lane: 'fund-fees-GOLD', scheduled_slot: at, checked_at: at }
  const row = { ...base, source_checks: [base, check] }
  const job = { job_id: '42', job_key: 'fund-product-summary-refresh', status: 'FAILED', scheduled_slot: at, last_success_at: at }
  const health = { collectors: { jobs: [job], lanes: [row] }, formal_runtime: { units: { 'pam-formal-db.service': 'active' } } }
  const result = buildTopology([row], health as any, new Map([[job.job_key, 7]]),
    [{ root: 'gold-fees', component: check.lane, id: 'lane:fund-fees-GOLD:JOB_ERROR' }, { id: 'job:42', root: 'job:42' }] as any)
  expect(result.problemIds.size).toBe(2)
  expect(result.problemIds.get('job:42')).toBe('job:' + job.job_key)
  expect(result.problemIds.get('lane:fund-fees-GOLD:JOB_ERROR')).toBe('dataset:fund-fees-GOLD')
  expect(result.nodes.find(n => n.id === 'job:' + job.job_key)).toMatchObject({ lanes: ['gold-fees'], version: 7, lastSuccess: at })
  expect(result.nodes.some(n => n.id === 'service:pam-formal-db.service')).toBe(true)
  expect(result.edges.filter(e => e.evidence === 'OBSERVED')).toEqual([
    { source: 'job:' + job.job_key, target: 'dataset:fund-fees-GOLD', evidence: 'OBSERVED' },
  ])
  job.scheduled_slot = '2026-12-01T10:00:00Z'
  expect(buildTopology([row], health as any, new Map()).edges.every(e => e.evidence === 'DECLARED')).toBe(true)
})

it('does not promote another bank or split job from one source attempt', () => {
  const at = '2026-12-01T09:00:00Z'
  const jobs = ['bond-quote-refresh', 'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh']
    .map((job_key, index) => ({ job_key, job_id: String(index), last_attempt_at: index === 2 ? null : at }))
  const sources = ['SOURCE05_BOC', 'SOURCE04'].map(source_id => ({ source_id, latest_job_started_at: at, status: 'HEALTHY' }))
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

it('builds a four-column SVG-compatible graph with plain tooltips and dimmed neighbors', () => {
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
  expect(new Set(series.data.map((node: any) => node.x)).size).toBe(4)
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
    expect(transport.calls.map(call => call.path).sort()).toEqual(['/api/v1/system/health/', '/api/v1/system/settings/'])
  } finally { wrapper.unmount() }
})

it('rolls up revisions, preserves receipt and isolates shared announcement evidence from the failing job', () => {
  const at = '2026-12-01T09:00:00Z'
  const before = '2026-11-30T09:00:00Z'
  const item = { identifier: 'child0', status: 'FAILED', collection_source_id: 'SOURCE04',
    evidence_scope: 'MARKET_SOURCE_REVISION', last_attempt_at: at }
  const sources = [...Array.from({ length: 850 }, (_, i) => ({ ...item, identifier: 'child' + i })),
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
  expect(channel.channel).toMatchObject({ total: 850, failed: 850, receipt: 'HEALTHY' })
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
  expect(series.links.find((e: Edge) => e.source === id).lineStyle.color).toBe('#AA6100')
  const history = historicalGraph(result, undefined, at)
  expect(JSON.stringify(history)).not.toMatch(/runId|lastSuccess|version|channel|abnormal/)
  expect(history.diagnoses).toBeUndefined()
})
