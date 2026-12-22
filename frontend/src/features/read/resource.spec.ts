import { defineComponent, h } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import { useResource } from './resource'
import { readEnvelope, overviewData, sameRun } from './contracts'
import { decimal, day } from './decode'
import { percent } from './format'
import { loadMonthly, monthlyChart } from './monthly'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

afterEach(() => { api.state.authenticated = null })
function harness(loader: () => Promise<string>) {
  let resource!: ReturnType<typeof useResource<string>>
  const wrapper = mount(defineComponent({ setup() { resource = useResource(loader); return () => h('div', resource.value.value ?? '') } }))
  return { wrapper, resource }
}
describe('shared immutable read lifecycle and DTO boundary', () => {
  it('retains a successful view after failed refresh without altering its receive time', async () => {
    let reject = false
    const { wrapper, resource } = harness(async () => { if (reject) throw new ApiError(503, 'UNAVAILABLE'); return 'original' })
    await flushPromises(); const stamp = resource.receivedAt.value
    reject = true; await resource.refresh()
    expect(wrapper.text()).toBe('original'); expect(resource.receivedAt.value).toBe(stamp)
    expect(resource.error.value).toContain('UNAVAILABLE'); wrapper.unmount()
  })
  it('ignores older responses and all data from a previous login epoch', async () => {
    const resolves: Array<(value: string) => void> = []
    const { wrapper, resource } = harness(() => new Promise(resolve => resolves.push(resolve)))
    const latest = resource.refresh(); resolves[1]!('new'); await latest
    resolves[0]!('old'); await flushPromises(); expect(resource.value.value).toBe('new')
    const pending = resource.refresh(); api.state.sessionEpoch++; resolves[2]!('previous-owner'); await pending
    expect(resource.value.value).toBe(null); expect(wrapper.text()).toBe(''); wrapper.unmount()
  })
  it('rejects numeric/NaN/empty decimals and invalid dates rather than defaulting them', () => {
    for (const value of [0, '', 'NaN', 'Infinity', '1e6']) expect(() => decimal(value)).toThrow()
    expect(() => day('2026-02-31')).toThrow()
    expect(percent('0.00125')).toBe('0.125'); expect(percent('-0.00001')).toBe('-0.001')
    expect(percent('12345678901234567890.01')).toBe('1234567890123456789001')
  })
  it('rejects incomplete metrics and mismatched publication generations', () => {
    const malformed = clone(wire.assets.overview); delete (malformed.data.personal_total as Partial<typeof malformed.data.personal_total>).unit
    expect(() => readEnvelope(malformed, 'asset-read-v1', overviewData)).toThrow()
    expect(() => sameRun(wire.assets.overview, { ...wire.assets.overview, data_generation: 999 })).toThrow()
  })
  it('preserves historical null gaps and original source/strategy/date bindings', async () => {
    const result = await loadMonthly(fixtureTransport())
    expect(result.points).toHaveLength(12)
    expect(result.points[0]!.values['allocation.personal_total']).toBeUndefined()
    const chart = monthlyChart(result.points, [{ key: 'allocation.active_cash', name: '投资现金' }], '月度现金')
    expect(chart.series[0]!.values.slice(0, 11)).toEqual(Array(11).fill(null))
    expect(chart.series[0]!.values[11]).toBe('0')
    expect(result.points[11]!.dataDate).toBe('2026-10-31')
    expect(result.points[11]!.strategyId).toBe('ec2e96e1-4503-5e47-b6db-b3f43e40df28')
  })
  it('builds monthly trends directly from index summaries including unavailable values', async () => {
    const path = '/api/v1/history/?limit=100&offset=0&category=SNAPSHOT'
    const index = clone(wire.history.list)
    const month = index.data.find(item => item.artifact_kind === 'SNAPSHOT')!
    Object.assign(month, { valuation_date: '2026-10-31', personal_total: '123456.78',
      trend_metrics: { 'allocation.active_cash': '0', 'allocation.bond': null }, data_status: 'CONFLICT',
      investment_risk_status: 'NOT_EVALUATED', missing_reasons: ['HISTORICAL_ASSESSMENT_INCOMPLETE'] })
    const transport = fixtureTransport({ [path]: index })
    const request = vi.spyOn(transport, 'request')
    const result = await loadMonthly(transport, 'all')
    expect(request.mock.calls).toEqual([[path]])
    expect(result.partial).toBe(true)
    expect(result.points.at(-1)).toMatchObject({ snapshotId: month.artifact_id, originalHash: month.original_hash,
      strategyId: 'ec2e96e1-4503-5e47-b6db-b3f43e40df28', dataDate: '2026-10-31', dataStatus: 'CONFLICT',
      missingReasons: ['HISTORICAL_ASSESSMENT_INCOMPLETE'], problem: null,
      values: { 'allocation.personal_total': '123456.78', 'allocation.active_cash': '0', 'allocation.bond': null } })
  })
  it('reads beyond the first index page for inception and starts at the earliest actual month', async () => {
    const index = clone(wire.history.list)
    const snapshot = index.data.find(item => item.artifact_kind === 'SNAPSHOT')!
    const report = index.data.find(item => item.artifact_kind === 'REPORT')!
    const earlier = { ...snapshot, period: '2025-08', artifact_id: '33da11ba-309c-498a-9d12-857c75e410e1' }
    const transport = fixtureTransport({
      '/api/v1/history/?limit=100&offset=0': { ...index, data: [snapshot, ...Array(99).fill(report)], pagination: { limit: 100, offset: 0, count: 101 } },
      '/api/v1/history/?limit=100&offset=100': { ...index, data: [earlier], pagination: { limit: 100, offset: 100, count: 101 } },
    })
    const result = await loadMonthly(transport, 'all')
    expect(result.points).toHaveLength(15)
    expect(result.points[0]!.period).toBe('2025-08')
    expect(result.points.at(-1)!.period).toBe('2026-10')
  })
  it('preserves historical stale/conflict/coverage evidence even when publication exists', async () => {
    const detail = clone(wire.history.snapshot_original)
    detail.data.effective.data_status = 'CONFLICT'; detail.data.effective.coverage_status = 'INCOMPLETE'
    detail.data.effective.missing_reasons = ['HISTORICAL_ASSESSMENT_INCOMPLETE']
    const transport = fixtureTransport({ [`/api/v1/history/snapshots/${detail.data.artifact_id}/?mode=ORIGINAL`]: detail })
    const result = await loadMonthly(transport)
    expect(result.partial).toBe(true)
    expect(result.points.at(-1)).toMatchObject({ dataStatus: 'CONFLICT', coverageStatus: 'INCOMPLETE', missingReasons: ['HISTORICAL_ASSESSMENT_INCOMPLETE'] })
  })
})
