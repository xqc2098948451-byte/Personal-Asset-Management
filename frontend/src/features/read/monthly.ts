import type { ChartData, DataStatus, InvestmentRiskStatus } from '../../api/types'
import { ApiError } from '../../api/client'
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

export async function loadMonthly(transport: ReadTransport): Promise<{ points: MonthlyPoint[]; partial: boolean }> {
  const raw = await transport.request('/api/v1/history/?limit=100&offset=0')
  const response = shape({ schema_version: text, data: list(json), pagination })(raw)
  if (response.schema_version !== 'history-read-v1') throw new ApiError(0, 'INVALID_RESPONSE')
  const items = response.data.map(value => ({ meta: historyItem(value), raw: record(value) }))
    .filter(item => item.meta.artifact_kind === 'SNAPSHOT')
    .map(item => ({ ...item.meta, period: period(item.raw.period) })).sort((a, b) => a.period.localeCompare(b.period)).slice(-12)
  if (!items.length) return { points: [], partial: response.pagination.count > response.data.length }
  if (new Set(items.map(item => item.period)).size !== items.length) throw new ApiError(0, 'INVALID_RESPONSE')
  const last = items.at(-1)!.period, [year, month] = last.split('-').map(Number)
  const end = year! * 12 + month! - 1
  let partial = response.pagination.count > response.data.length
  const points = await Promise.all(Array.from({ length: 12 }, async (_, index): Promise<MonthlyPoint> => {
    const n = end - 11 + index, current = `${Math.floor(n / 12)}-${String(n % 12 + 1).padStart(2, '0')}`
    const row = items.find(item => item.period === current)
    const result: MonthlyPoint = { period: current, snapshotId: row?.artifact_id ?? null, strategyId: null,
      originalHash: row?.original_hash ?? null, dataDate: null, values: {}, problem: null,
      dataStatus: null, riskStatus: null, coverageStatus: null, missingReasons: [] }
    if (!row) { partial = true; return { ...result, problem: '尚无该月原始快照' } }
    try {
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
      for (const metric of payload.publication?.metrics ?? []) result.values[metric.metric_key] = metric.value
      result.problem = payload.publication ? null : '历史估值不可用'
      return result
    } catch (cause) { partial = true; return { ...result, problem: problem(cause) } }
  }))
  return { points, partial }
}
export function monthlyChart(points: readonly MonthlyPoint[], keys: readonly { key: string; name: string }[], title: string): ChartData {
  return { title, description: '最近十二个月的原始月度快照；缺月和不可用指标保留空段。资产变化不等于精确投资收益。',
    unit: '元', dates: points.map(row => row.period), series: keys.map(series => ({ name: series.name,
      values: points.map(row => row.values[series.key] ?? null) })),
    basis: '月度原件；各月保留当时策略和数据日期', strategy_version_ref: null,
    provenance: points.filter(row => row.snapshotId).map(row => ({ source_kind: '原始月度快照',
      reference: { entity_type: 'monthly_snapshot', id: row.snapshotId!, version: null } })) }
}
