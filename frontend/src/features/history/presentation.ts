import type { ChartData } from '../../api/types'
import type { Detail, HistoryItem, Report, Snapshot } from './contracts'
import type { Json } from '../read/decode'
import { label, fixedDecimal } from '../read/format'
export const metricTitles: Record<string, string> = {
  'finance.net_assets': '净资产', 'cashflow.balance': '现金余额', 'allocation.personal_total': '总资产', 'allocation.strategic_base': '投资资产', 'allocation.equity': '股票市值', 'allocation.bond': '债券市值', 'allocation.gold': '黄金市值',
  'allocation.emergency_cash': '应急现金', 'allocation.active_cash': '投资现金', 'allocation.pending_cash': '待分配现金', 'weight.equity': '股票比例', 'weight.bond': '债券比例', 'weight.gold': '黄金比例', 'weight.cash': '投资现金比例',
  'weight.sp500': 'S&P 500 权益内部比例', 'weight.nasdaq100': 'Nasdaq 100 权益内部比例', 'weight.china_low_vol_dividend': '中国低波红利权益内部比例',
  'bond_portfolio.ytm': '债券 YTM', 'bond_portfolio.duration': '债券修正久期', 'bond_portfolio.dv01': '债券 DV01', 'goal.current_assets': '长期目标当前资产', 'goal.target_assets': '长期目标目标资产', 'goal.completion': '长期目标完成比例',
  'goal.emergency_coverage_months': '生活费覆盖月数', 'goal.projected_assets': '长期目标规划资产', 'goal.remaining_years': '长期目标剩余时间',
}
export function reportPeriodTitle(kind: 'ANNUAL' | 'SEMIANNUAL', start: string, end: string) {
  const year = start.slice(0, 4)
  if (kind === 'ANNUAL' && start === year + '-01' && end === year + '-12') return year + ' 年度'
  if (kind === 'SEMIANNUAL') {
    if (start === year + '-01' && end === year + '-06') return year + ' 年上半年'
    if (start === year + '-07' && end === year + '-12') return year + ' 年下半年'
  }
  return start + ' 至 ' + end + (kind === 'ANNUAL' ? ' 年度' : ' 半年度')
}
export const itemTitle = (item: HistoryItem) => item.artifact_kind === 'SNAPSHOT' ? `${item.period} 月度报告` : `${item.report_start_period} 至 ${item.report_end_period} ${item.report_kind === 'ANNUAL' ? '年度报告' : '半年度报告'}`
export function accountText(data: Json, field: string) { const value = data && !Array.isArray(data) && typeof data === 'object' ? data[field] : null; return typeof value === 'string' ? label(value) : '未提供' }
export function accountAmount(data: Json, field: string) {
  if (!data || Array.isArray(data) || typeof data !== 'object' || !(field in data)) return ''
  const value = data[field], names: Record<string, string> = { amount_minor: '金额', total_cost_minor: '总成本', units_scaled: '份额', face_amount_minor: '面额' }
  if (typeof value !== 'number' || !Number.isSafeInteger(value)) return `${names[field]}：不可可靠显示`
  const scale = field === 'units_scaled' ? 6 : 2, digits = String(Math.abs(value)).padStart(scale + 1, '0')
  return `${names[field]}：${value < 0 ? '-' : ''}${digits.slice(0, -scale)}.${digits.slice(-scale)} ${field === 'units_scaled' ? '份' : '元'}`
}
export function months(detail: Detail): Array<{ period: string; snapshot: Snapshot | null }> {
  const effective = detail.effective
  if (!effective || detail.integrity_status !== 'VALID') return []
  if ('period' in effective) return [{ period: effective.period, snapshot: effective }]
  return effective.expected_periods.map(period => ({ period, snapshot: effective.periods[period]?.frozen_payload ?? null }))
}
export function reportOf(detail: Detail | null): Report | null { return detail?.effective && 'expected_periods' in detail.effective ? detail.effective : null }
export function trend(detail: Detail): ChartData {
  const points = months(detail)
  return { title: '总资产变化', description: '选定历史视图的冻结月度数值；缺月保留空段。资产变化不等于精确投资收益。', unit: '元', dates: points.map(row => row.period),
    series: ['allocation.personal_total', 'finance.net_assets'].map(key => ({
      name: metricTitles[key]!, values: points.map(row => {
        const metric = row.snapshot?.publication?.metrics.find(m => m.metric_key === key)
        return metric?.state === 'EVALUATED' ? metric.value : null
      }),
    })),
    basis: detail.mode === 'ORIGINAL' ? '原始历史；沿用各月当时策略与数据日期' : '明确更正视图；原估值结果未重算', strategy_version_ref: null,
    provenance: [{ source_kind: detail.mode === 'ORIGINAL' ? '原件' : '更正视图', reference: { entity_type: detail.artifact_kind === 'SNAPSHOT' ? 'monthly_snapshot' : 'historical_report', id: detail.artifact_id, version: null } }] }
}

export function historyMetric(snapshot: Snapshot | null, key: string) {
  const metric = snapshot?.publication?.metrics.find(item => item.metric_key === key && item.unit === 'CNY')
  return metric?.state === 'EVALUATED' ? metric.value : null
}
export function reportMoney(value: string | null | undefined) {
  if (value == null) return '—'
  const [whole, cents] = fixedDecimal(value, 2).split('.')
  return whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + cents
}
/** Difference of two values from the same frozen publication, before display rounding. */
export function reportDifference(first: string | null, second: string | null) {
  if (first === null || second === null) return null
  const scale = Math.max(first.split('.')[1]?.length ?? 0, second.split('.')[1]?.length ?? 0)
  function integer(value: string) {
    const [whole, fraction = ''] = value.split('.')
    return BigInt(whole! + fraction.padEnd(scale, '0'))
  }
  const n = integer(first) - integer(second)
  if (scale === 0) return String(n)
  const digits = (n < 0n ? -n : n).toString().padStart(scale + 1, '0')
  return (n < 0n ? '-' : '') + digits.slice(0, -scale) + '.' + digits.slice(-scale)
}
