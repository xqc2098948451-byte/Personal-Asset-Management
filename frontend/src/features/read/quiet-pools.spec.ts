import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it } from 'vitest'
import DividendResearch from '../equity/DividendResearch.vue'
import SettingsView from '../../views/SettingsView.vue'
import { api } from '../../api/client'
import { fixtureTransport } from '../../../tests/fixtures/read'

beforeEach(() => { api.state.sessionEpoch++; api.state.authenticated = true })
afterEach(() => { api.state.authenticated = false })

it('restores each dividend report period and both benchmark modes independently', async () => {
  const calls: string[] = []
  const transport = { async request<T>(path: string): Promise<T> {
    calls.push(path)
    if (path.includes('dividend-research')) return {
      schema_version: 'dividend-research-v1', operational: true, purpose: 'LIVE_OFFICIAL_DATA', observed_on: null,
      screening_date: '2026-11-10', candidate_leads: 74, collected_leads: 0, records: [],
      methods: Array.from({ length: 24 }, (_, n) => ({ index_code: String(n), index_name: `指数${n}`, rule_group: '低波', methodology_url: 'https://example.invalid' })),
    } as T
    const url = new URL(path, 'https://example.invalid'), annual = url.searchParams.get('kind') === 'year'
    const period = annual ? '2025Y' : '2026Q3'
    return {
      schema_version: 'dividend-unified-return-v2', deviation_unit: 'PERCENTAGE_POINTS', period,
      benchmark_policy: url.searchParams.get('mode'),
      bounds: annual ? { kind: 'ANNUAL', base: '2024-12-31', start: '2025-01-01', end: '2025-12-31' }
        : { kind: 'QUARTERLY', base: '2026-06-30', start: '2026-07-01', end: '2026-09-30' },
      rows: Array.from({ length: 149 }, (_, n) => ({ share_code: String(n + 1).padStart(6, '0'), share_name: '测试份额',
        parent_code: '000001', index_code: '000001', index_name: '测试指数', period, benchmark_basis: 'CNY_GROSS_TOTAL_RETURN',
        benchmark_code: null, benchmark_name: null, report_benchmark_return_pct: null, report_deviation_pp: null,
        status: 'PENDING', nav_return_pct: null, benchmark_return_pct: null, deviation_pp: null, reason: 'OFFICIAL_REPORT_NOT_COLLECTED',
        publication_date: null, source_url: null, observation_id: null, benchmark_source_url: null, benchmark_base_date: null, benchmark_end_date: null })),
    } as T
  } }
  const wrapper = mount(DividendResearch, { props: { transport } })
  try {
    const period = wrapper.get('select[aria-label="基金池偏差数据"]')
    const index = wrapper.get('select[aria-label="红利跟踪指数"]')
    const summary = wrapper.get('.fund-pool-filter-summary')
    const benchmark = wrapper.get('.fund-pool-benchmark')
    await flushPromises()
    expect(summary.text()).toContain('2026年第3季度')
    await period.setValue('year'); await flushPromises()
    expect(summary.text()).toContain('2025年度')
    await index.setValue('1'); await flushPromises()
    expect(summary.text()).toContain('2025年度')
    expect(benchmark.text()).toContain('跟踪偏差以所选指数')
    await period.setValue('quarter'); await flushPromises()
    expect(summary.text()).toContain('2026年第3季度')
    await index.setValue('ALL'); await flushPromises()
    expect(summary.text()).toContain('2026年第3季度')
    expect(benchmark.text()).toContain('中证红利全收益（H00922）')
    expect(calls.filter(path => path.includes('/dividend-returns/'))).toEqual([
      '/api/v1/equity/dividend-returns/?kind=quarter&mode=COMMON_TOTAL_RETURN',
      '/api/v1/equity/dividend-returns/?kind=year&mode=COMMON_TOTAL_RETURN',
      '/api/v1/equity/dividend-returns/?kind=year&mode=TRACKED_TOTAL_RETURN',
      '/api/v1/equity/dividend-returns/?kind=quarter&mode=TRACKED_TOTAL_RETURN',
    ])
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  } finally { wrapper.unmount() }
})

it('rechecks monitoring on return while retaining its last display without declaring it current normal', async () => {
  const fallback = fixtureTransport(); let wait = false, release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  const transport = { async request<T>(path: string): Promise<T> { if (wait) await pending; return fallback.request<T>(path) } }
  const first = mount(SettingsView, { props: { transport } }); await flushPromises(); first.unmount()
  wait = true
  const second = mount(SettingsView, { props: { transport } })
  try {
    await flushPromises()
    expect(second.get('[data-monitor-summary]').text()).toContain('正在核对当前运行状态')
    expect(second.get('[data-monitor-summary]').text()).not.toContain('当前已核实的项目运行正常')
    expect(second.get('[data-monitor-refresh]').attributes('disabled')).toBeDefined()
  } finally { release(); await flushPromises(); second.unmount() }
})
