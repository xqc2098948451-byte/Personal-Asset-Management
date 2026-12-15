import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import ChartPanel from '../../components/ChartPanel.vue'
import RealPerformance from './RealPerformance.vue'

it('shows recovery, missing MWR and switches performance windows', async () => {
  const paths: string[] = []
  const metric = { metric_key: 'performance', state: 'EVALUATED', value: '0.15', unit: 'RATIO',
    as_of_date: null, input_dates: [], provenance: [], data_status: null,
    data_status_reason: null, not_evaluated_reason: null }
  const client = { async request<T>(path: string) {
    paths.push(path)
    return { schema_version: 'asset-read-v1', run_id: 'r', strategy_version_id: 's', data_generation: 1,
      calculated_at: '2026-01-01', valuation_date: '2026-01-01', input_dates: [],
      data: { window: path.split('=')[1], convention: 'EOD_EXTERNAL_FLOW', twr: metric,
        curve: [{ date: '2025-12-30', twr: '0' }, { date: '2025-12-31', twr: '-0.02' }, { date: '2026-01-01', twr: '0.15' }],
        benchmarks: path.endsWith('1M') ? [] : [{ name: '测试指数', price_only: true, currency: 'USD',
          curve: [{ date: '2025-12-30', rate: '0' }, { date: '2026-01-01', rate: '0.05' }] }],
        annualized_mwr: { ...metric, state: 'NOT_EVALUATED', value: null, not_evaluated_reason: 'MULTIPLE_ROOTS' },
        max_drawdown: metric, peak_date: '2025-12-30', trough_date: '2025-12-31',
        start_date: '2025-12-30', end_date: '2026-01-01', recovery_date: null,
        duration_days: 2, unrecovered_days: 2 } } as T
  } }
  const view = mount(RealPerformance, { global: { stubs: { ChartPanel: true } }, props: { client, runId: 'r' } })
  await flushPromises()
  const chart = view.getComponent({ name: 'ChartPanel' }).props('chart')
  expect(view.getComponent({ name: 'ChartPanel' }).props('collapsedTable')).toBe(true)
  expect(view.text()).toContain('测试指数（USD）从 2025-12-30 起算，至 2026-01-01')
  const panel = mount(ChartPanel, { props: {
    chart, compact: true, collapsedTable: true,
    createChart: () => ({ setOption() {}, resize() {}, dispose() {} }),
  } })
  expect(panel.get('details').attributes('open')).toBeUndefined()
  await panel.get('summary').trigger('click')
  expect(panel.get('details').attributes('open')).toBeDefined()
  expect(panel.get('table caption').text()).toContain('累计收益率')
  expect(panel.findAll('tbody tr')).toHaveLength(3)
  panel.unmount()
  expect(chart.basis).toContain('未折算汇率')
  expect(chart.series).toEqual([
    { name: '累计 TWR', values: ['0.000000', '-2.000000', '15.000000'] },
    { name: '测试指数', values: ['0.000000', null, '5.000000'] },
    { name: '回撤峰值', values: ['0.000000', null, null] },
    { name: '回撤谷底', values: [null, '-2.000000', null] },
  ])
  expect(view.text()).toContain('15.00%')
  expect(view.text()).toContain('尚未恢复，已 2 天')
  expect(view.text()).toContain('多个解')
  expect(view.getComponent({ name: 'ChartPanel' }).props('compact')).toBe(true)
  expect(view.get('summary').text()).toBe('计算口径')
  expect(view.text()).toContain('短期年化')
  const pills = view.findAll('.trend-periods button')
  expect(pills.map(item => item.text())).toEqual(['1月','3月','6月','1年','今年','全部'])
  await pills[0]!.trigger('click')
  await flushPromises()
  expect(view.text()).toContain('本区间暂无可比指数')
  expect(view.find('[role="alert"]').exists()).toBe(false)
  expect(paths).toEqual(['/api/v1/performance/?window=ALL', '/api/v1/performance/?window=1M'])
  view.unmount()
})
