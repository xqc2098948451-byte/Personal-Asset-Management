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
    as_of_date: available ? '2026-11-02' : null, input_dates: [], provenance: [],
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
    const transport = fixtureTransport({ '/api/v1/bonds/': withReferences() })
    const view = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const summary = view.findAll('section.common-card').find(section => section.find('h2').text() === '总览')!
    expect(summary.text()).toContain('加权基准 YTM')
    expect(summary.text()).toContain('1.36')
    expect(summary.text()).toContain('目标久期')
    expect(summary.text()).toContain('3.00')
    expect(summary.text()).toContain('2026-11-02')
    expect(summary.text()).toContain('沿用较早业务日期')
    expect(summary.get('[data-reference="weighted-benchmark"]').attributes('data-reference-reason')).toBe('WEIGHTED_REFERENCE_OLDER_DATE')
    expect(transport.calls.some(call => /collect|refresh|capture/.test(call.path))).toBe(false)
    view.unmount()
  })

  it('keeps missing references as dashes and retains both server reasons', async () => {
    const view = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': withReferences(false) }) },
      global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const values = view.findAll('[data-metric-value]').map(item => item.text())
    expect(values.filter(value => value === '—').length).toBeGreaterThanOrEqual(2)
    expect(view.text()).toContain('尚无同一业务日期的完整五类收盘收益率曲线')
    expect(view.text()).toContain('久期上下限尚未设置')
    expect(view.get('[data-reference="weighted-benchmark"]').attributes('data-reference-reason')).toBe('YIELD_NO_COMPLETE_BUNDLE')
    expect(view.get('[data-reference="duration-target"]').attributes('data-reference-reason')).toBe('DURATION_BOUNDS_UNSET')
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
