const bands = [
  { key: 'UP_TO_ONE', label: '1年及以内', upper: 365 },
  { key: 'ONE_TO_THREE', label: '1–3年', upper: 1095 },
  { key: 'THREE_TO_FIVE', label: '3–5年', upper: 1825 },
  { key: 'FIVE_TO_SEVEN', label: '5–7年', upper: 2555 },
  { key: 'SEVEN_TO_TEN', label: '7–10年', upper: 3650 },
  { key: 'OVER_TEN', label: '10年以上', upper: Infinity },
] as const

export const maturityBandNames = new Map<string, string>(bands.map(({ key, label }) => [key, label]))

export function maturityBand(maturity: string | null | undefined, valuationDate: string | undefined) {
  if (!maturity || !valuationDate) return undefined
  // The frozen maturity structure uses upper-inclusive ACT/365 buckets.
  const days = (Date.parse(maturity) - Date.parse(valuationDate)) / 86_400_000
  return days >= 0 ? bands.find(band => days <= band.upper) : undefined
}
