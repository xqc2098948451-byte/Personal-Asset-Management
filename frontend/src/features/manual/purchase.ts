import { decodePurchaseTerms, exactDecimal } from '../fund-fees/contracts'
import type { PurchaseTerms } from '../fund-fees/contracts'

function fraction(value: string): [bigint, bigint] {
  const [whole, tail = ''] = value.split('.')
  return [BigInt(whole! + tail), 10n ** BigInt(tail.length)]
}
function halfUp(numerator: bigint, denominator: bigint): bigint {
  return (numerator * 2n + denominator) / (denominator * 2n)
}
function money(cents: bigint): string { return `${cents / 100n}.${(cents % 100n).toString().padStart(2, '0')}` }
export type PurchaseQuote = { fee: string; net: string } | { error: string }

/** Gross includes purchase fees. NAV already includes operating expenses. */
export function quotePurchase(gross: string, terms: PurchaseTerms | undefined): PurchaseQuote {
  if (!terms) return { error: '渠道和申购费用未知，无法计算净申购金额。' }
  try {
    const [amount, scale] = fraction(exactDecimal(gross, 2, '92233720368547758.07'))
    const cents = amount * 100n / scale, known = decodePurchaseTerms(terms)
    let net: bigint
    if (known.channel === 'MANAGER_OWN_DIRECT') {
      const [fee, divisor] = fraction(known.fee_amount)
      net = cents - fee * 100n / divisor
    } else {
      const tier = known.official_summary!.subscription.find(row => {
        const [lower, lowerScale] = fraction(row.lower)
        if (amount * lowerScale < lower * scale) return false
        if (row.upper === null) return true
        const [upper, upperScale] = fraction(row.upper)
        return amount * upperScale < upper * scale
      })
      if (!tier) return { error: '官方资料缺少对应申购金额档位，无法计算。' }
      const [fee, feeScale] = fraction(tier.value), [discount, discountScale] = fraction(known.discount)
      const numerator = fee * discount, denominator = feeScale * discountScale * 10n
      net = tier.kind === 'RATE' ? halfUp(cents * denominator, denominator + numerator)
        : cents - halfUp(numerator * 100n, denominator)
    }
    if (net < 0n || net > cents) return { error: '申购费用不能大于含费申购金额。' }
    return { fee: money(cents - net), net: money(net) }
  } catch { return { error: '请核对申购费用、渠道折扣及该份额的官方资料；费用未知时不能计算。' } }
}

/** Fund purchase confirmation uses two decimal places, rounded half up. */
export function purchaseUnits(net: string, nav: string): string | null {
  try {
    const [amount, scale] = fraction(exactDecimal(net, 2, '92233720368547758.07'))
    const [price, priceScale] = fraction(exactDecimal(nav, 12, '1000000000'))
    return price > 0n ? money(halfUp(amount * priceScale * 100n, scale * price)) : null
  } catch { return null }
}
