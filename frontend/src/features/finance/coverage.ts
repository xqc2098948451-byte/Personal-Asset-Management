import { maskMoney } from '../theme/privacy'
import type { ChartData } from '../../api/types'
import { metric, readEnvelope, sameRun, type Envelope } from '../read/contracts'
import { shape, list, text, day, integer, bool, nullable, oneOf, period } from '../read/decode'

import { readMinor, showMinor, withDefault } from './contracts'
const payment = shape({ id: text, name: text, date: day, overdue: bool, amount_minor: readMinor,
  available_before_minor: readMinor, shortfall_minor: readMinor, same_day_total_minor: readMinor, same_day_count: integer })
const forecast = shape({ state: text, reason: nullable(text), outstanding_principal_minor: withDefault(nullable(readMinor), null), payments: list(payment) })
export const repaymentCoverage = shape({ net_assets: metric, forecast })

const step = shape({
  date: day, opening_minor: readMinor, fixed_reserve_minor: readMinor, dca_reserve_minor: readMinor,
  payment_minor: readMinor, payments: list(payment), intraday_after_payment_minor: readMinor,
  shortfall_minor: readMinor, salary_minor: readMinor, net_bond_minor: readMinor, closing_minor: readMinor,
  bonds: list(shape({ code: nullable(text), gross_minor: readMinor, settled_minor: readMinor, net_minor: readMinor })),
})
const timeline = shape({
  state: oneOf('READY', 'PARTIAL', 'UNAVAILABLE'), reason: nullable(text), steps: list(step),
  include_cash: withDefault(bool, undefined), include_bonds: withDefault(bool, undefined),
  first_unknown_month: withDefault(nullable(period), null),
})

export function readTimeline(coverage: Envelope<unknown>, raw: unknown) {
  const response = readEnvelope(raw, 'asset-read-v1', shape({ forecast, timeline }))
  sameRun(coverage, response)
  const result = response.data.timeline
  const cutoff = result.first_unknown_month
  return { ...result, steps: result.state === 'UNAVAILABLE' ? [] :
    result.steps.filter(row => !cutoff || row.date.slice(0, 7) < cutoff) }
}

export function balanceChart(steps: ReturnType<typeof step>[]): ChartData {
  return { title: '偿债余额阶梯图', description: '同日先还后收，按事件日展示', basis: '合同日期', unit: '元',
    provenance: [], strategy_version_ref: null, dates: steps.map(row => row.date),
    series: [
      { name: '日内还款后', values: steps.map(row => showMinor(row.intraday_after_payment_minor)) },
      { name: '日终余额', values: steps.map(row => showMinor(row.closing_minor)) },
    ] }
}

export function repaymentLink(date?: string, bond?: string) {
  return { path: '/cash', query: { tab: 'liabilities', date, bond }, hash: '#repayment-timeline' }
}

export function minorAmount(n: number|string) {
  return maskMoney(showMinor(n))+' 元'
}
