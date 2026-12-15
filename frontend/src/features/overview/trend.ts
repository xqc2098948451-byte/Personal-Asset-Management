import type { AssetTrendChartData } from '../../charts/options'
import type { AssetCategory, DailyAssetPoint } from '../read/daily-assets'
import type { MonthlyPoint } from '../read/monthly'
import { reportDifference } from '../history/presentation'

export const assetCategories = {
  net_worth: { label: '净资产', monthlyKey: 'finance.net_assets' },
  total_assets: { label: '总资产', monthlyKey: 'allocation.personal_total' },
  equity: { label: '股票', monthlyKey: 'allocation.equity' },
  bond: { label: '债券', monthlyKey: 'allocation.bond' },
  gold: { label: '黄金', monthlyKey: 'allocation.gold' },
  cash: { label: '现金', monthlyKey: 'allocation.cash_total' },
} satisfies Record<AssetCategory, { label: string; monthlyKey: string }>

export const trendPeriods = [
  { value: '30d', label: '近30天' }, { value: '3m', label: '近3月' },
  { value: '6m', label: '近6月' }, { value: 'all', label: '使用以来' },
] as const
export type TrendPeriod = typeof trendPeriods[number]['value']

export const performancePeriods = [
  { value: '1M', label: '1月' }, { value: '3M', label: '3月' },
  { value: '6M', label: '6月' }, { value: '1Y', label: '1年' },
  { value: 'YTD', label: '今年' }, { value: 'ALL', label: '全部' },
] as const
export type PerformancePeriod = typeof performancePeriods[number]['value']

function monthEnd(month: string) {
  const date = new Date(month + '-01T00:00:00Z')
  date.setUTCMonth(date.getUTCMonth() + 1, 0)
  return date
}

export function trendEnd(valuationDate: string, daily: readonly DailyAssetPoint[], monthly: readonly MonthlyPoint[]) {
  const lastMonth = monthly.at(-1)
  if (daily.length || !lastMonth) return valuationDate
  const monthDate = monthEnd(lastMonth.period).toISOString().slice(0, 10)
  return monthDate > valuationDate ? monthDate : valuationDate
}

export function windowStart(day: string, period: TrendPeriod) {
  if (period === 'all') return ''
  const date = new Date(day + 'T00:00:00Z')
  if (period === '30d') date.setUTCDate(date.getUTCDate() - 29)
  else {
    const dayOfMonth = date.getUTCDate()
    date.setUTCMonth(date.getUTCMonth() - (period === '3m' ? 3 : 6), 1)
    const last = monthEnd(date.toISOString().slice(0, 7)).getUTCDate()
    date.setUTCDate(Math.min(dayOfMonth, last))
  }
  return date.toISOString().slice(0, 10)
}

export function preLaunchMonths(monthly: readonly MonthlyPoint[], daily: readonly DailyAssetPoint[], start: string, end: string) {
  const launch = daily[0]?.business_date
  return monthly.filter(row => {
    const day = monthEnd(row.period).toISOString().slice(0, 10)
    return day >= start && day <= end && (!launch || day < launch)
  })
}

export function assetTrend(title: string, category: AssetCategory, daily: readonly DailyAssetPoint[],
  monthly: readonly MonthlyPoint[] = [], start = '', overview = false): AssetTrendChartData {
  const { label, monthlyKey } = assetCategories[category]
  const dailyPoints = daily.flatMap((row, index) => row.business_date < start ? [] : [{
    date: row.business_date, value: row[category],
    delta: reportDifference(row[category], daily[index - 1]?.[category] ?? null),
  }])
  return {
    title, unit: '元', description: monthly.length ? '日度估值和早期月末原始快照。' : '按估值业务日展示，缺失金额保留空段。',
    dates: [...monthly.map(row => row.period), ...dailyPoints.map(row => row.date)],
    series: [{ name: label, values: [...monthly.map(row => row.values[monthlyKey] ?? null), ...dailyPoints.map(row => row.value)] }],
    basis: monthly.length ? '日度估值；早期使用月末原件' : '日度估值', strategy_version_ref: null, provenance: [],
    assetTrend: { deltas: [...monthly.map(() => null), ...dailyPoints.map(row => row.delta)], overview },
  }
}
