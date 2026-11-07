export type ReturnKind = 'quarter' | 'year'

export function periodLabel(period: string | null | undefined) {
  if (!period) return '最新期间待核验'
  return period.endsWith('Y') ? `${period.slice(0, 4)}年度` : `${period.slice(0, 4)}年第${period.at(-1)}季度`
}
