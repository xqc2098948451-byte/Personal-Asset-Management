import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import InvestmentRiskBadge from './InvestmentRiskBadge.vue'
import DataStatusBadge from './DataStatusBadge.vue'
import GoalPathBadge from './GoalPathBadge.vue'
import MetricValue from './MetricValue.vue'
import ChartPanel from './ChartPanel.vue'
import { chartOptions } from '../charts/options'
import type { DataStatus, InvestmentRiskStatus, GoalPathStatus } from '../api/types'

const risk: InvestmentRiskStatus = 'RED'
const data: DataStatus = 'STALE'
const goal: GoalPathStatus = 'BEHIND'
// @ts-expect-error Data status is not an investment risk classification.
const crossedRisk: InvestmentRiskStatus = data
// @ts-expect-error Investment risk is not a goal-path classification.
const crossedGoal: GoalPathStatus = risk
void crossedRisk; void crossedGoal; void goal

describe('independent status and exact metric display', () => {
  it('keeps reliable RED alongside incomplete coverage and unknown reasons', () => {
    const w = mount(InvestmentRiskBadge, { props: { status: 'RED', coverage: {
      complete: false, evaluable: 2, applicable: 3,
      unknown_rules: [{ rule_id: 'duration', reason: '缺少合同计息参考期', critical: true }],
    } } })
    expect(w.text()).toContain('需人工检查')
    expect(w.text()).toContain('2 / 3')
    expect(w.text()).toContain('缺少合同计息参考期')
    expect(w.get('[role="status"]').attributes('aria-label')).toContain('投资风险')
    expect(w.classes()).toContain('investment-risk')
    expect(w.text()).not.toContain('全部可评估')
  })
  it('does not turn unknown into GREEN or mix status types at runtime', () => {
    expect(mount(InvestmentRiskBadge, { props: { status: 'NOT_EVALUATED' } }).text()).toContain('无法可靠评估')
    expect(mount(InvestmentRiskBadge, { props: { status: 'FRESH' as InvestmentRiskStatus } }).text()).toContain('状态不可用')
    expect(mount(DataStatusBadge, { props: { status: 'STALE', asOfDate: '2025-04-01' } }).text()).toContain('2025-04-01')
    expect(mount(GoalPathBadge, { props: { status: 'BEHIND' } }).text()).toContain('落后于假设路径')
  })
  it('rounds calculated decimal text and hides source evidence; null is never zero', () => {
    const metric = { value: '12345678901234567890.12345678', unit: 'CNY', as_of_date: '2026-01-01',
      data_status: 'STALE' as const, not_evaluated_reason: null, provenance: [
        { source_kind: 'OFFICIAL', reference: { entity_type: 'bond_quote_observation', id: 'quote-1', version: 1 } },
      ] }
    const w = mount(MetricValue, { props: { metric } })
    expect(w.get('[data-metric-value]').text()).toBe('12345678901234567890.12')
    expect(w.text()).not.toContain(metric.as_of_date)
    expect(w.text()).not.toContain(metric.provenance[0].reference.id)
    const absent = mount(MetricValue, { props: { metric: { ...metric, value: null,
      not_evaluated_reason: 'QUOTE_MISSING', data_status: 'MISSING' } } })
    expect(absent.text()).toContain('无法可靠评估')
    expect(absent.text()).not.toContain('QUOTE_MISSING')
    expect(absent.get('[data-metric-value]').text()).toBe('—')
  })
  it('escapes source/reason text and keeps an explicitly supplied zero visible', () => {
    const text = '<script>window.untrusted = true</script>'
    const w = mount(MetricValue, { props: { metric: { value: '0', unit: 'CNY',
      as_of_date: '2026-01-01', data_status: 'FRESH', not_evaluated_reason: null,
      provenance: [{ source_kind: text, reference: { entity_type: 'market_source', id: 'source-1', version: 1 } }],
    } } })
    expect(w.get('[data-metric-value]').text()).toBe('0.00')
    expect(w.text()).not.toContain(text)
    expect(w.find('script').exists()).toBe(false)
    w.unmount()
  })
})

describe('chart mapping and lifecycle', () => {
  const chart = { title: '资产变化', unit: 'CNY', description: '月度资产，缺失月份保留间隔',
    dates: ['2026-01-01', '2026-02-01', '2026-03-01'],
    series: [{ name: '月度资产', values: ['10.25', null, '12.50'] }], provenance: [
      { source_kind: 'HISTORICAL', reference: { entity_type: 'monthly_snapshot', id: 'snapshot-1', version: 1 } },
    ],
    basis: '月度已确认资产', strategy_version_ref: { entity_type: 'strategy_version', id: 'strategy-1', version: 1 } }
  it('keeps null gaps and accessible text/table alternatives without financial calculation', () => {
    const options = chartOptions(chart)
    expect(options.series[0].data).toEqual(['10.25', null, '12.50'])
    expect(options.series[0].connectNulls).toBe(false)
    expect(options.aria.enabled).toBe(true)
    const w = mount(ChartPanel, { props: { chart } })
    expect(w.get('table').text()).toContain('12.50')
    expect(w.get('table').text()).toContain('缺失')
    expect(w.text()).toContain('月度已确认资产')
    expect(w.text()).not.toContain('strategy-1')
    expect(w.get('[role="img"]').attributes('aria-label')).toContain(chart.description)
    w.unmount()
  })
  it('mounts collapsed rows only on first expansion', async () => {
    const w = mount(ChartPanel, { props: { chart, collapsedTable: true,
      createChart: () => ({ resize: vi.fn(), dispose: vi.fn(), setOption: vi.fn() }) } })
    const details = w.get('details')
    expect(w.find('tbody').exists()).toBe(false)
    details.element.open = true
    await details.trigger('toggle')
    expect(w.findAll('tbody tr')).toHaveLength(chart.dates.length)
    details.element.open = false
    await details.trigger('toggle')
    expect(w.findAll('tbody tr')).toHaveLength(chart.dates.length)
    w.unmount()
  })
  it('can show a chart without an additional visible data table', () => {
    const w = mount(ChartPanel, { props: { chart, showDataTable: false } })
    expect(w.get('[role="img"]').attributes('aria-label')).toContain(chart.description)
    expect(w.find('summary').exists()).toBe(false)
    expect(w.find('table').exists()).toBe(false)
    w.unmount()
  })
  it('cancels pending chart creation on unmount and disposes a late result', async () => {
    const dispose = vi.fn(), setOption = vi.fn()
    let release!: () => void
    const pending = new Promise<void>(resolve => { release = resolve })
    const createAsyncChart = vi.fn(async (_element: HTMLElement, signal: AbortSignal) => {
      await pending
      return { dispose, setOption, resize: vi.fn(), signal }
    })
    const w = mount(ChartPanel, { props: { chart, createAsyncChart } })
    w.unmount()
    expect(createAsyncChart.mock.calls[0]![1].aborted).toBe(true)
    release()
    await createAsyncChart.mock.results[0]!.value
    expect(setOption).not.toHaveBeenCalled()
    expect(dispose).toHaveBeenCalledOnce()
  })
  it('resizes and disposes its own ECharts instance and observer', async () => {
    const resize = vi.fn(), dispose = vi.fn(), setOption = vi.fn(), disconnect = vi.fn()
    let callback: ResizeObserverCallback | undefined
    vi.stubGlobal('ResizeObserver', class { constructor(cb: ResizeObserverCallback) { callback = cb }
      observe() {} disconnect = disconnect })
    const w = mount(ChartPanel, { props: { chart, createChart: () => ({ resize, dispose, setOption }) } })
    callback?.([], {} as ResizeObserver)
    expect(resize).toHaveBeenCalledOnce()
    expect(setOption).toHaveBeenCalledOnce()
    w.unmount()
    expect(disconnect).toHaveBeenCalledOnce()
    expect(dispose).toHaveBeenCalledOnce()
    vi.unstubAllGlobals()
  })
})
