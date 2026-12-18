import { maskMoney } from '../theme/privacy'
import type { ChartData } from '../../api/types'
import type { Detail, HistoryItem, Report, Snapshot } from './contracts'
import { day } from '../read/decode'
import type { Json } from '../read/decode'
import { showMinor } from '../finance/contracts'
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
  return maskMoney(whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + cents)
}
function scaled(value: string, scale: number) {
  const [whole, fraction = ''] = value.split('.')
  return BigInt(whole! + fraction.padEnd(scale, '0'))
}

/** Percentage of period-end gross assets, rounded only after exact division. */
export function grossShare(value: string | null, total: string | null) {
  if (value === null || total === null) return null
  const scale = Math.max(value.split('.')[1]?.length ?? 0, total.split('.')[1]?.length ?? 0)
  const divisor = scaled(total, scale), numerator = scaled(value, scale) * 10000n
  if (divisor <= 0n) return null
  const rounded = ((numerator < 0n ? -numerator : numerator) + divisor / 2n) / divisor
  return showMinor(numerator < 0n ? -rounded : rounded) + '%'
}

export function frozenPositions(snapshot: Snapshot | null) {
  const rows: { id: string; name: string; amount: string | null; basis: string; date: string | null }[] = []
  for (const { reference, module, data } of snapshot?.accounts ?? []) {
    if (!data || typeof data !== 'object' || Array.isArray(data) || data.operation === 'ARCHIVE') continue
    const id = reference.id
    if (reference.entity_type === 'cash_position_revision') {
      if (data.cash_kind === 'FIXED_EXPENSE') continue
      const minor = data.amount_minor
      const known = typeof minor === 'number' && Number.isSafeInteger(minor) && minor >= 0 ||
        typeof minor === 'string' && /^\d+$/.test(minor)
      const amount = known && data.currency === 'CNY' && ['EMERGENCY','INVESTMENT','PENDING_ALLOCATION'].includes(String(data.cash_kind))
        ? showMinor(minor as string | number) : null
      let date: string | null = null
      if (typeof data.as_of_date === 'string' && data.as_of_date <= snapshot!.period_end) {
        try { date = day(data.as_of_date) } catch { /* Legacy revisions can lack a verified business date. */ }
      }
      rows.push({ id, basis:'最近校对余额', date, name: typeof data.storage_label === 'string' && data.storage_label ? data.storage_label : '现金记录 · ' + id.slice(0,8), amount })
    } else if (reference.entity_type === 'holding_revision' || reference.entity_type === 'bond_holding_revision') {
      const prefix = reference.entity_type === 'bond_holding_revision' ? 'bond' : 'fund'
      const name = { equity:'股票基金', gold:'黄金基金', bond:'债券' }[module] ?? '持仓'
      const key = prefix+'.'+id+'.market_value'
      const metric = snapshot?.publication?.metrics.find(row => row.metric_key === key && row.unit === 'CNY')
      rows.push({ id, name: name+' · '+id.slice(0,8), basis:'冻结持仓估值', date:metric?.as_of_date ?? null, amount: historyMetric(snapshot,key) })
    }
  }
  return rows
}

/** Difference of two values from the same frozen publication, before display rounding. */
export function reportDifference(first: string | null, second: string | null) {
  if (first === null || second === null) return null
  const scale = Math.max(first.split('.')[1]?.length ?? 0, second.split('.')[1]?.length ?? 0)
  const n = scaled(first, scale) - scaled(second, scale)
  return unscale(n, scale)
}

export function reportSum(parts: (string | null | undefined)[]) {
  const values = parts.filter((value): value is string => value != null)
  if (values.length !== parts.length) return null
  const scale = Math.max(0, ...values.map(value => value.split('.')[1]?.length ?? 0))
  return unscale(values.reduce((total, value) => total + scaled(value, scale), 0n), scale)
}

function unscale(n: bigint, scale: number) {
  if (scale === 0) return String(n)
  const digits = (n < 0n ? -n : n).toString().padStart(scale + 1, '0')
  return (n < 0n ? '-' : '') + digits.slice(0, -scale) + '.' + digits.slice(-scale)
}

type FrozenChange = { change:string|null }
type BridgeReview = {
  totals:{gross:FrozenChange; net:FrozenChange}
  assets:Array<FrozenChange & {scope:string}>
  pending_investment?:FrozenChange|null
  simulated_pending_investment?:FrozenChange|null
  cash_reconciliation?:FrozenChange|null
  cash_movements:Record<string,string>|null
  unexplained_cash_change:string|null
}
export function wealthBridge(review: BridgeReview|null) {
  const gross_change = review?.totals.gross.change ?? null
  const net_change = review?.totals.net.change ?? null
  const assets = (['equity','bond','gold','cash'] as const).map(scope => {
    const rows = review?.assets.filter(row => row.scope === scope)
    return { scope, change: rows?.length === 1 ? rows[0]!.change : null }
  })
  const pending_investment_change = review?.pending_investment?.change ?? null
  const cash_reconciliation_change = review?.cash_reconciliation?.change ?? null
  const movements = review?.cash_movements ?? null
  // Frozen ledgers are sparse. Only a present ledger implies zero for absent categories.
  const sum = (...keys:string[]) => movements && reportSum(keys.map(key => movements[key] ?? '0'))
  const external_flow_F = sum('SALARY','INCOME','EXPENSE')
  const internal_flow_I = sum('INVESTMENT_BUY','INVESTMENT_SELL','BOND_COUPON','BOND_REDEMPTION')
  const residual_R = movements && assets[3]?.change != null ? review?.unexplained_cash_change ?? null : null
  return {
    layer1: { gross_change, net_change, debt_impact: reportDifference(net_change, gross_change) },
    layer2: { assets, pending_investment_change, cash_reconciliation_change,
      real_sum: reportSum([...assets.map(row => row.change), pending_investment_change, cash_reconciliation_change]),
      simulated_pending_investment_change: review?.simulated_pending_investment?.change ?? null },
    layer3: { external_flow_F, internal_flow_I, residual_R, movements },
  }
}
