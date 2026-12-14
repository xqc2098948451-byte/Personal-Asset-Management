import { fixedDecimal } from '../read/format'
import { decimal } from '../read/decode'

export const labels = { equity:'股票', bond:'债券', gold:'黄金', cash:'投资现金',
  sp500:'标普 500', nasdaq100:'纳斯达克 100', china_low_vol_dividend:'A股红利' }
export type Asset = keyof typeof labels
export const assets = Object.keys(labels) as Asset[]
// Keep the full 50-digit published ratios until the final display rounding.
const unit = 10n ** 60n
export function scaled(value: string) {
  const [whole, fraction=''] = decimal(value).split('.')
  return BigInt(whole + fraction.padEnd(60,'0').slice(0,60))
}
export function display(value: bigint, scale = unit) {
  const sign = value < 0n ? '-' : ''
  const magnitude = value < 0n ? -value : value
  const cents = (magnitude * 100n + scale / 2n) / scale
  return fixedDecimal((cents ? sign : '') + (cents / 100n) + '.' + String(cents % 100n).padStart(2,'0'))
}
export function distances(base:string, weight:string, low:string|null, high:string|null) {
  const b = scaled(base), w = scaled(weight)
  const amount = display(b*w,unit*unit)
  if (low == null || high == null) return { amount }
  const l = scaled(low), h = scaled(high)
  const deviation = w < l ? w-l : w > h ? w-h : 0n
  return { amount, pp:display(deviation*100n), gap:display(-b*deviation,unit*unit),
    mid:display(b*(l+h-2n*w),2n*unit*unit) }
}
