const explanations: Record<string, string> = {
  CAPTURED_CONTRACT_MISSING: '当前持仓缺少已捕获的债券合同，请由维护者核对合同资料后等待新估值。',
  CAPTURED_QUOTE_MISSING: '当前持仓缺少同日有效报价，请等待报价和估值更新。',
  PURCHASE_LOTS_MISSING: '缺少逐批买入记录，请在持仓中补录真实买入批次。',
  SETTLEMENT_DATE_MISSING: '缺少真实结算日期，请在持仓中补录各批次的买入结算日期。',
  COST_BASIS_UNRESOLVED: '买入成本尚未确认，请在持仓中核对逐批实付金额及结算日期。',
  CURVE_QUOTE_DATE_MISMATCH: '收益率曲线与报价日期不同，请等待同日资料齐全后重试。',
  CURVE_FLAT_OR_INVERTED: '适用曲线平坦或倒挂，当前暂无正向骑乘增厚的候选。',
  CURVE_STALE: '收益率曲线已过期，暂无法估算骑乘。',
  CURVE_UNAVAILABLE: '暂无可用收益率曲线，暂无法估算骑乘。',
  APPLICABLE_CURVE_MISSING: '缺少适用的同类型收益率曲线，请由维护者核对曲线资料。',
  CURVE_TENOR_OUTSIDE: '剩余期限超出已支持的曲线范围，请调整试算券种或持有期限。',
  AMBIGUOUS_CASHFLOWS: '现金流无法得到唯一年化回报，请核对逐批实付金额与合同现金流。',
  ACTUAL_HOLDINGS_AHEAD_OF_CAPTURE: '持仓已更新，当前估值尚未包含最新事实；请等待新估值后重新载入资料。',
  CONTRACT_CHANGED: '合同资料已变化，请由维护者核对后等待新估值。',
  HOLDING_BANK_MISMATCH: '持仓开户行与所选报价银行不同，可使用空组合试算。',
}
export function trialReason(value: string | null): string {
  if (/^\d{6,8}$/.test(value ?? '')) return `${value}：缺少同日有效报价或完整合同，请由维护者核对资料后等待新估值。`
  const [code, identity] = (value ?? '').split(':')
  return `${identity ? `${identity}：` : ''}${explanations[code ?? ''] ?? '现有资料不足以完成试算，请维护者核对资料并补齐后重新载入。'}`
}
