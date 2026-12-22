import type { ChartData, DataStatus, InvestmentRiskStatus } from '../../api/types'
import { ApiError } from '../../api/client'
import { readListSummary } from '../history/contracts'
import { bool, day, decimal, json, list, nullable, oneOf, period, record, shape, text } from './decode'
import { dataStatus, pagination, riskStatus } from './contracts'
import { problem } from './resource'
import type { ReadTransport } from './resource'

export const historyItem = shape({ artifact_kind: oneOf('SNAPSHOT', 'REPORT'), artifact_id: text,
  coverage_status: text, original_hash: text, manifest_hash: text, strategy_bindings: json,
  has_corrections: bool, integrity_status: text })
export const historicMetric = shape({ metric_key: text, value: nullable(decimal), unit: text,
  state: oneOf('EVALUATED', 'NOT_EVALUATED'), as_of_date: nullable(day), not_evaluated_reason: nullable(text) })
export const snapshotPayload = shape({ period, period_end: day, captured_at: text, strategy: nullable(json),
  coverage_status: text, missing_reasons: list(text), data_status: dataStatus, investment_risk_status: riskStatus,
  publication: nullable(shape({ run_id: text, valuation_date: day, metrics: list(historicMetric) })) })
export type MonthlyPoint = { period: string; snapshotId: string | null; strategyId: string | null;
  originalHash: string | null; dataDate: string | null; values: Record<string, string | null>; problem: string | null;
  dataStatus: DataStatus | null; riskStatus: InvestmentRiskStatus | null; coverageStatus: string | null; missingReasons: string[] }

export async function monthlySources(transport: ReadTransport) {
  const decode = shape({ schema_version: oneOf('history-read-v1'), data: list(json), pagination })
  const items = new Map<string, ReturnType<typeof historyItem> & { summary: ReturnType<typeof readListSummary> }>()
  let offset = 0, count: number | null = null
  do {
    const page = decode(await transport.request(`/api/v1/history/?limit=100&offset=${offset}&category=SNAPSHOT`))
    if (page.pagination.offset !== offset || (count !== null && count !== page.pagination.count)
      || offset + page.data.length > page.pagination.count || (!page.data.length && offset < page.pagination.count)) {
      throw new ApiError(0, 'INVALID_RESPONSE')
    }
    count = page.pagination.count
    for (const value of page.data) {
      const meta = historyItem(value)
      if (meta.artifact_kind !== 'SNAPSHOT') continue
      const row = record(value), month = period(row.period)
      if (items.has(month)) throw new ApiError(0, 'INVALID_RESPONSE')
      items.set(month, { ...meta, summary: readListSummary(row) })
    }
    offset += page.data.length
  } while (offset < count)
  return items
}

function monthNumber(key: string) {
  const [year, month] = key.split('-').map(Number)
  return year! * 12 + month! - 1
}

export async function loadMonthly(transport: ReadTransport, range: 'year' | 'all' = 'year'): Promise<{ points: MonthlyPoint[]; partial: boolean }> {
  const items = await monthlySources(transport)
  const months = [...items.keys()].sort()
  if (!months.length) return { points: [], partial: false }
  const end = monthNumber(months.at(-1)!)
  const start = range === 'all' ? monthNumber(months[0]!) : end - 11
  let partial = false
  async function loadPoint(n: number): Promise<MonthlyPoint> {
    const current = `${Math.floor(n / 12).toString().padStart(4, '0')}-${String(n % 12 + 1).padStart(2, '0')}`
    const row = items.get(current)
    const result: MonthlyPoint = { period: current, snapshotId: row?.artifact_id ?? null, strategyId: null,
      originalHash: row?.original_hash ?? null, dataDate: null, values: {}, problem: null,
      dataStatus: null, riskStatus: null, coverageStatus: null, missingReasons: [] }
    if (!row) { partial = true; return { ...result, problem: '尚无该月原始快照' } }
    if (row.integrity_status !== 'VALID') { partial = true; return { ...result, problem: '历史原件未通过完整性验证' } }
    try {
      if (row.summary) {
        const summary = row.summary, strategy = record(row.strategy_bindings)[current]
        result.strategyId = strategy == null ? null : text(record(strategy).id)
        result.dataDate = summary.valuation_date
        result.dataStatus = summary.data_status; result.riskStatus = summary.investment_risk_status
        result.coverageStatus = row.coverage_status; result.missingReasons = summary.missing_reasons
        if (summary.data_status !== 'FRESH' || row.coverage_status !== 'COMPLETE') partial = true
        result.values = { ...summary.trend_metrics, 'allocation.personal_total': summary.personal_total }
        result.problem = summary.valuation_date ? null : '历史估值不可用'
        return result
      }
      const response = shape({ schema_version: text, data: shape({ artifact_id: text, mode: oneOf('ORIGINAL'),
        integrity_status: oneOf('VALID'), original_hash: text, effective_hash: text, effective: snapshotPayload }) })(
          await transport.request(`/api/v1/history/snapshots/${row.artifact_id}/?mode=ORIGINAL`))
      const detail = response.data, payload = detail.effective
      if (response.schema_version !== 'history-read-v1' || detail.artifact_id !== row.artifact_id || payload.period !== current
        || detail.original_hash !== row.original_hash || detail.effective_hash !== row.original_hash) throw new ApiError(0, 'INVALID_RESPONSE')
      const strategy = payload.strategy === null ? null : record(payload.strategy)
      result.strategyId = strategy === null ? null : text(strategy.id)
      result.dataDate = payload.publication?.valuation_date ?? null
      result.dataStatus = payload.data_status; result.riskStatus = payload.investment_risk_status
      result.coverageStatus = payload.coverage_status; result.missingReasons = payload.missing_reasons
      if (payload.data_status !== 'FRESH' || payload.coverage_status !== 'COMPLETE') partial = true
      for (const metric of payload.publication?.metrics ?? []) result.values[metric.metric_key] = metric.state === 'EVALUATED' ? metric.value : null
      result.problem = payload.publication ? null : '历史估值不可用'
      return result
    } catch (cause) { partial = true; return { ...result, problem: problem(cause) } }
  }
  const points: MonthlyPoint[] = []
  for (let first = start; first <= end; first += 4) {
    points.push(...await Promise.all(Array.from({ length: Math.min(4, end - first + 1) }, (_, index) => loadPoint(first + index))))
  }
  return { points, partial }
}
export function monthlyChart(points: readonly MonthlyPoint[], keys: readonly { key: string; name: string }[], title: string): ChartData {
  return { title, description: '按月末原件展示，缺月和不可用指标保留空段。',
    unit: '元', dates: points.map(row => row.period), series: keys.map(series => ({ name: series.name,
      values: points.map(row => row.values[series.key] ?? null) })),
    basis: '月度原件；各月保留当时策略和数据日期', strategy_version_ref: null,
    provenance: points.filter(row => row.snapshotId).map(row => ({ source_kind: '原始月度快照',
      reference: { entity_type: 'monthly_snapshot', id: row.snapshotId!, version: null } })) }
}
