import { maskMoney } from '../theme/privacy'
import { metric } from '../read/contracts'
import { shape, list, text, day, integer, bool, nullable } from '../read/decode'

import { readMinor, showMinor } from './contracts'
const payment = shape({ id: text, name: text, date: day, overdue: bool, amount_minor: readMinor,
  available_before_minor: readMinor, shortfall_minor: readMinor, same_day_total_minor: readMinor, same_day_count: integer })
export const repaymentCoverage = shape({ net_assets: metric,
  forecast: shape({ state: text, reason: nullable(text), outstanding_principal_minor: value => value == null ? null : readMinor(value), payments: list(payment) }) })

export function minorAmount(n: number|string) {
  return maskMoney(showMinor(n))+' 元'
}
