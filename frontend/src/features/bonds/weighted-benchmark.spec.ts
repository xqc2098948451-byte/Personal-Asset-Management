import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BondsView from '../../views/BondsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { bondsData } from './contracts'

function withReferences(available = true) {
  const response = clone(wire.assets.bonds)
  const base = response.data.market_value
  const weighted = { ...base, metric_key: 'bond_reference.weighted_ytm', unit: 'fraction',
    value: available ? '0.01362847' : null, state: available ? 'EVALUATED' : 'NOT_EVALUATED',
    as_of_date: available ? '2026-11-02' : null, input_dates: [],
    provenance: available ? [{ entity_type: 'yield_benchmark_observation', id: 'fixture-source', version: 1 }] : [],
    data_status: available ? 'STALE' : 'MISSING', data_status_reason: available ? 'WEIGHTED_REFERENCE_OLDER_DATE' : 'YIELD_NO_COMPLETE_BUNDLE',
    not_evaluated_reason: available ? null : 'YIELD_NO_COMPLETE_BUNDLE' }
  const target = { ...base, metric_key: 'bond_reference.duration_target', unit: 'years',
    value: available ? '3' : null, state: available ? 'EVALUATED' : 'NOT_EVALUATED',
    as_of_date: null, input_dates: [], provenance: [], data_status: null, data_status_reason: null,
    not_evaluated_reason: available ? null : 'DURATION_BOUNDS_UNSET' }
  return { ...response, data: { ...response.data, weighted_benchmark: weighted, duration_target: target } }
}

describe('bond overview weighted reference and duration target', () => {
  it('renders the supplied fraction and midpoint target while retaining the original source date', async () => {
    const response = withReferences()
    Object.assign(response.data.portfolio_ytm, { value: '0.01572847', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(response.data, { cost_xirr: { ...response.data.portfolio_ytm, metric_key: 'bond_portfolio.cost_xirr', unit: 'DECIMAL_RATE', value: '0.01602847' } })
    Object.assign(response.data.market_value, { value: '98.75', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(response.data.total_cost, { value: '100', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(response.data.dv01, { value: '-1.23456', state: 'EVALUATED', not_evaluated_reason: null })
    const transport = fixtureTransport({ '/api/v1/bonds/': response })
    const view = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const benchmark = view.get('[data-reference="weighted-benchmark"]')
    const summary = view.get('.bond-market-summary')
    expect(view.get('.metrics-four').findAll('.metric-label').map(label => label.text())).toEqual([
      '债券市值', '总成本', '浮动盈亏', '修正久期',
    ])
    expect(view.get('.metrics-four .signed-negative').text()).toBe('-1.25')
    expect(view.get('.metrics-four').text()).toContain('-1.25 %')
    expect(summary.findAll(':scope > div .metric-label').map(label => label.text())).toEqual([
      '成本年化 XIRR', '市场组合 YTM', '五类债券加权基准 YTM', '组合 DV01',
    ])
    expect(summary.text()).toContain('较成本 −3 bp · 较基准 +21 bp')
    expect(benchmark.text()).not.toContain('较基准')
    expect(summary.text()).toContain('利率 ±1% 约影响 ±123.46 元')
    expect(benchmark.get('[data-metric-value]').text()).toBe('1.36')
    expect(benchmark.get('time').attributes('datetime')).toBe('2026-11-02')
    expect(benchmark.text()).toContain('2026-11-02 · 收盘曲线')
    expect(benchmark.text()).toContain('沿用较早业务日期')
    expect(benchmark.attributes('data-reference-reason')).toBe('WEIGHTED_REFERENCE_OLDER_DATE')
    expect(view.get('[data-reference="duration-target"]').text()).toContain('目标久期 3.00 年')
    expect(view.get('.bond-composition').findAll('h2').map(heading => heading.text())).toEqual(['期限结构与风险贡献'])
    expect(view.get('.bond-composition .analysis-heading small').text()).toBe('市值分布 · DV01 占比')
    expect(transport.calls.some(call => /collect|refresh|capture/.test(call.path))).toBe(false)
    view.unmount()
  })

  it('renders missing references without a source or date and retains both server reasons', async () => {
    const view = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': withReferences(false) }) },
      global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const benchmark = view.get('[data-reference="weighted-benchmark"]')
    expect(benchmark.get('[data-metric-value]').text()).toBe('—')
    expect(benchmark.find('small').exists()).toBe(false)
    expect(benchmark.find('time').exists()).toBe(false)
    expect(view.text()).toContain('尚无同一业务日期的完整五类收盘收益率曲线')
    expect(view.text()).toContain('久期上下限尚未设置')
    expect(view.get('[data-reference="weighted-benchmark"]').attributes('data-reference-reason')).toBe('YIELD_NO_COMPLETE_BUNDLE')
    expect(view.get('[data-reference="duration-target"]').attributes('data-reference-reason')).toBe('DURATION_BOUNDS_UNSET')
    expect(view.find('.duration-gap').exists()).toBe(false)
    view.unmount()
  })

  it.each([
    ['2.875', '偏短 0.13 年'],
    ['3.125', '偏长 0.13 年'],
    ['3.000', '达标'],
    [null, null],
  ])('shows the gap to the target for a duration of %s', async (duration, expected) => {
    const response = withReferences()
    Object.assign(response.data.modified_duration, { value: duration, state: duration === null ? 'NOT_EVALUATED' : 'EVALUATED' })
    const view = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': response }) },
      global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const gap = view.get('[data-reference="duration-target"]').find('.duration-gap')
    if (expected === null) expect(gap.exists()).toBe(false)
    else expect(gap.text()).toBe(expected)
    view.unmount()
  })

  it('keeps old read batches usable and explicitly marks absent new references unavailable', () => {
    const decoded = bondsData(wire.assets.bonds.data)
    expect(decoded.weighted_benchmark.value).toBeNull()
    expect(decoded.weighted_benchmark.state).toBe('NOT_EVALUATED')
    expect(decoded.duration_target.value).toBeNull()
  })

  it('rejects reference metrics with mismatched identities rather than showing another metric as YTM', () => {
    const response = withReferences()
    response.data.weighted_benchmark.metric_key = 'bond.portfolio_ytm'
    expect(() => bondsData(response.data)).toThrow()
  })
})
