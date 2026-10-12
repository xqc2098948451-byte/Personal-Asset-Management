/** Backend utc_text emits a real year 0001..9999 UTC instant, preserving up to six fractional digits. */
export function isUtcText(value: unknown): value is string {
  if (typeof value !== 'string' || !/^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(value)) return false
  const parsed = Date.parse(value)
  // Compare calendar and clock fields; Date.parse alone normalizes impossible
  // days / hour 24. Do not rewrite or round the source microsecond text.
  return Number.isFinite(parsed) && new Date(parsed).toISOString().slice(0, 19) === value.slice(0, 19)
}

/** Python business_date: a canonical actual date in years 0001..9999. */
export function isBusinessDate(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && isUtcText(`${value}T00:00:00Z`)
}

/** Actual business periods use business_date(period + '-01'), as the backend does. */
export function isBusinessPeriod(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(value) && isBusinessDate(`${value}-01`)
}

/** Same positive integer seconds and four-digit UTC year range as the wire DTO. */
export function isExpirySeconds(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0 && value <= 253402300799
}
