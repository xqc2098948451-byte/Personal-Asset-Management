type Limit = { limit_text: string | null; limit_unit: string | null; currency: string;
  channel?: string | null; scope?: string | null; threshold_inclusive?: boolean | null; aggregation_codes?: string[] | null }

/** Display the disclosed amount without assuming its period or converting currency. */
export function purchaseLimit(row: Limit): string {
  const value = row.limit_text?.trim()
  if (!value) return '限额未提供'
  if (row.limit_unit !== 'CURRENCY_AMOUNT') return `申购限额：${value}（单位未确认）`
  const unit = ({ CNY: '元（人民币）', USD: '美元' } as Record<string, string>)[row.currency]
  const relation = row.threshold_inclusive === false ? '小于' : row.threshold_inclusive === true ? '不超过' : ''
  const period = row.scope === 'DAILY_SINGLE_ACCOUNT_AGGREGATE' ? '单日单个基金账户累计' : ''
  const channel = row.channel === 'MANAGER_OWN_DIRECT' ? '直销 · ' : ''
  const aggregation = row.aggregation_codes?.length === 1 ? '；本份额单独计算' : row.aggregation_codes?.length
    ? `；份额 ${row.aggregation_codes.join('、')} 合并计算` : ''
  return `${channel}${period}申购限额：${relation}${value}${unit ?? '（币种未确认）'}${aggregation}`
}
