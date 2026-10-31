type Limit = { limit_text: string | null; limit_unit: string | null; currency: string }

/** Display the disclosed amount without assuming its period or converting currency. */
export function purchaseLimit(row: Limit): string {
  const value = row.limit_text?.trim()
  if (!value) return '限额未提供'
  if (row.limit_unit !== 'CURRENCY_AMOUNT') return `申购限额：${value}（单位未确认）`
  const unit = ({ CNY: '元（人民币）', USD: '美元' } as Record<string, string>)[row.currency]
  return `申购限额：${value}${unit ?? '（币种未确认）'}`
}
