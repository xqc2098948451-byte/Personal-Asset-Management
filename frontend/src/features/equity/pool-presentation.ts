export type ReturnKind = 'quarter' | 'year'

export function periodLabel(period: string | null | undefined) {
  if (!period) return '最新期间待核验'
  return period.endsWith('Y') ? `${period.slice(0, 4)}年度` : `${period.slice(0, 4)}年第${period.at(-1)}季度`
}
export const feeDeviationNote = '综合费率按年展示，偏差以百分点展示；正值表示高于对应基准，负值表示低于对应基准。缺失数据以“—”显示。'
