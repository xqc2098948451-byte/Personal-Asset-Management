import { maskMoney } from '../../theme/privacy'
import type { DiffField, StatementData, TxDiff } from './contracts'

export const statuses = { MATCHED: '已匹配', DIFFERENCE: '有差异', PAM_ONLY: '仅系统', STATEMENT_ONLY: '仅账单', AMBIGUOUS: '待核对' }
export const confirmations = { CONFIRMED: '确认成功', FAILED: '确认失败', PENDING: '待确认', UNKNOWN: '确认结果未知', PENDING_NAV: '等待净值' }
export const types = {
  PURCHASE: '申购', DCA_PURCHASE: '定期定额申购', REDEMPTION: '赎回',
  CUSTODY_TRANSFER_IN: '转托管转入', CUSTODY_TRANSFER_OUT: '转托管转出',
  DIVIDEND_REINVEST: '红利再投', CASH_DIVIDEND: '现金分红', UNSUPPORTED: '未识别的交易',
}
export const modes = { REINVEST: '红利再投', CASH: '现金分红', UNKNOWN: '分红方式未知' }
export const fields = { amount: '金额', fee: '手续费', shares: '确认份额', nav: '成交净值', confirm_date: '确认日期' }
export const counters = { matched: '已匹配', differences: '有差异', ambiguous: '待核对', statement_only: '仅账单',
  pam_only: '仅系统', custody_pairs: '转托管配对', dividends: '分红' }
const messages: Record<string, string> = {
  ENCRYPTED_PDF: 'PDF 已加密，请先解密再上传。',
  SCANNED_OR_EMPTY_PDF: '文件是扫描件或没有可读文字，请下载文字版 PDF。',
  INVALID_PDF: 'PDF 为空或格式无效，请重新下载原文件。',
  STATEMENT_TOO_LARGE: '对账单过大，请选择不超过 10 MiB 的 PDF，或缩短对账周期。',
  UNSUPPORTED_FORMAT: '暂不支持此账单版式，请使用易方达官方三表对账单。',
  AMBIGUOUS_PARSER: '账单符合多种版式，无法确定解析器，请核实文件来源。',
  INVALID_CHANNEL: '下载渠道无效，请重新选择。',
  UNMAPPED_FUND_CODE: '未能确定基金代码，请按基金名称核对。',
  TOTAL_MISMATCH: '账单合计与明细之和不一致',
  COST_BASIS_NOT_IN_STATEMENT: '账单不含总成本，请在持仓管理中核对并补录。',
  INVALID_STATEMENT: '账单内容不完整或无法识别，请检查对账周期和明细。',
  EXTRACTION_TIMEOUT: '解析超时，请缩短对账周期后重试。',
  INVALID_RESPONSE: '核对结果格式异常，无法展示，请重新核对。',
  CSRF_FAILED: '安全校验已过期，请重新选择文件。',
  ACCOUNT_SESSION_CHANGED: '账号已切换，请重新选择文件。',
  SESSION_EXPIRED: '登录已过期，请重新登录。',
  AUTH_REQUIRED: '请登录后再核对。',
}
export function message(code: string) {
  return Object.hasOwn(messages, code) ? messages[code] : '暂时无法核对，请检查网络后重试。'
}
export const money = (value?: string | null) => value == null ? '—' : maskMoney('¥' + value)
export function warningText(warning: StatementData['warnings'][number], names: Map<string, string>) {
  if (warning.code === 'UNMAPPED_FUND_CODE') return (names.get(warning.field) ?? '未知基金') + ' · ' + message(warning.code)
  const cny = warning.field === 'market_value'
  return message(warning.code) + '（' + (cny ? '参考市值' : '份额') + '），账单 '
    + (cny ? money(warning.reported) : warning.reported) + '，明细 ' + (cny ? money(warning.computed) : warning.computed)
}
export function txValue(row: TxDiff, field: DiffField, side: 'statement' | 'pam') {
  const tx = row.statement
  const value = side === 'pam' ? row.pam?.[field]
    : field === 'shares' ? tx?.confirmed_shares : field === 'nav' ? tx?.unit_nav
      : field === 'confirm_date' ? tx?.confirmation_date : tx?.[field]
  return field === 'amount' || field === 'fee' ? money(value) : value ?? '—'
}
