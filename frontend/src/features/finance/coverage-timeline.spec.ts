import { afterEach, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { code, coverage, date, timeline } from '../../../tests/fixtures/reconciliation'
import { chartOptionsForKind } from '../../charts/options'
import { privacyMode } from '../theme/privacy'
import { balanceChart, readTimeline, repaymentLink } from './coverage'

afterEach(() => { privacyMode.value = false })

it('rejects inconsistent runs, strategies and generations', () => {
  for (const change of [{ run_id: 'other' }, { strategy_version_id: 'old' }, { data_generation: 99999 }]) {
    expect(() => readTimeline(coverage, { ...timeline, ...change })).toThrow()
  }
})

it('clips unknown months and retains exact stepped values in both themes', () => {
  const raw = structuredClone(timeline)
  const trace = raw.data.timeline
  Object.assign(trace, { state: 'PARTIAL', first_unknown_month: '2027-06' })
  trace.steps.push({ ...trace.steps[1], date: '2027-06-01' })
  Object.assign(trace.steps[1], { closing_minor: '9007199254740993' })
  const chart = balanceChart(readTimeline(coverage, raw).steps)
  expect(chart.dates).toEqual(['2027-05-01', date])
  for (const theme of ['light', 'dark'] as const) {
    const option = chartOptionsForKind(chart, theme, 'step')
    expect(option.series).toMatchObject([
      { step: 'end', smooth: false, data: ['230.00', '-100.00'] },
      { step: 'end', smooth: false, data: ['230.00', '90071992547409.93'] },
    ])
    const tooltip = option.tooltip as { formatter: (args: { dataIndex: number }[]) => string }
    privacyMode.value = false
    expect(tooltip.formatter([{ dataIndex: 1 }])).toContain('90071992547409.93')
    privacyMode.value = true
    expect(tooltip.formatter([{ dataIndex: 1 }])).toBe(date + '\n日内还款后 **** 元\n日终余额 **** 元')
  }
  trace.state = 'UNAVAILABLE'
  expect(readTimeline(coverage, raw).steps).toEqual([])
})

it('resolves tab, date, encoded bond and anchor without empty parameters', () => {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/cash', component: {} }] })
  expect(router.resolve(repaymentLink()).href).toBe('/cash?tab=liabilities#repayment-timeline')
  expect(router.resolve(repaymentLink(date)).href).toBe('/cash?tab=liabilities&date=' + date + '#repayment-timeline')
  expect(router.resolve(repaymentLink(date, code + '&B')).href).toContain('&bond=' + code + '%26B#repayment-timeline')
})
