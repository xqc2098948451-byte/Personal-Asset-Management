type Position = { direction: 'LOW' | 'WITHIN' | 'HIGH'; distance: string }

function decimal(value: unknown): string | null {
  if (value && typeof value === 'object' && !Array.isArray(value) && '$decimal' in value)
    return decimal(value.$decimal)
  return typeof value === 'string' && /^-?\d+(?:\.\d+)?$/.test(value) ? value : null
}

function scaled(value: string, places: number): bigint {
  const negative = value.startsWith('-')
  const [whole, fraction = ''] = (negative ? value.slice(1) : value).split('.')
  const magnitude = BigInt(whole! + fraction.padEnd(places, '0'))
  return negative ? -magnitude : magnitude
}

function unscaled(value: bigint, places: number): string {
  if (!places) return value.toString()
  const digits = value.toString().padStart(places + 1, '0')
  return `${digits.slice(0, -places)}.${digits.slice(-places)}`
}

/** Describe the distance to the captured strategy interval without floating point rounding. */
export function intervalPosition(current: unknown, target: unknown): Position | null {
  if (!target || typeof target !== 'object' || Array.isArray(target)) return null
  const bounds = target as Record<string, unknown>
  const value = decimal(current), lower = decimal(bounds.lower), upper = decimal(bounds.upper)
  if (value === null || lower === null || upper === null) return null
  const places = Math.max(...[value, lower, upper].map(item => item.split('.')[1]?.length ?? 0))
  const actual = scaled(value, places), minimum = scaled(lower, places), maximum = scaled(upper, places)
  if (minimum > maximum) return null
  if (actual < minimum) return { direction: 'LOW', distance: unscaled(minimum - actual, places) }
  if (actual > maximum) return { direction: 'HIGH', distance: unscaled(actual - maximum, places) }
  return { direction: 'WITHIN', distance: '0' }
}

/** Format a decimal ratio as a percentage with two places, rounded half up. */
export function ratioPercent(value: string, base: string): string | null {
  const places = Math.max(value.split('.')[1]?.length ?? 0, base.split('.')[1]?.length ?? 0)
  const denominator = scaled(base, places), numerator = scaled(value, places) * 10000n
  if (denominator <= 0n) return null
  const magnitude = numerator < 0n ? -numerator : numerator
  const rounded = (magnitude + denominator / 2n) / denominator
  return (numerator < 0n && rounded !== 0n ? '-' : '') + unscaled(rounded, 2)
}
