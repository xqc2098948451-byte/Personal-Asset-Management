import { ApiError } from '../../api/client'
import { bool, day, integer, invalid, list, nullable, oneOf, shape, text } from '../read/decode'
import type { Decoder, Decoded } from '../read/decode'

const timestamp: Decoder<string> = value => typeof value === 'string'
  && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value)
  && Number.isFinite(Date.parse(value)) ? value : invalid()
const clock: Decoder<string> = value => typeof value === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value) ? value : invalid()
const officialUrl: Decoder<string> = value => {
  const input = text(value)
  try {
    const parsed = new URL(input)
    if (parsed.protocol === 'https:' && !parsed.username && !parsed.password && !parsed.hash) return input
  } catch { /* Invalid public URL. */ }
  return invalid()
}
const optional = <T>(decode: Decoder<T>): Decoder<T | null> => value => value === undefined ? null : nullable(decode)(value)
const coverage = shape({ start: day, end: day })
const check = shape({ id: text, source_key: text, url: officialUrl,
  status: oneOf('ATTEMPT', 'SUCCESS', 'FAILED', 'NOT_MODIFIED'), request_key: text, reason: text,
  slot_at: timestamp, checked_at: timestamp, document_id: nullable(text), revision_id: nullable(text) })
const revision = shape({ calendar_id: text, year: integer, revision_id: text, version: text, observed_at: timestamp,
  complete: bool, coverage_start: day, coverage_end: day, timezone: text, document_ids: list(text), source_urls: list(officialUrl) })
const updates = shape({ status: oneOf('DISABLED', 'UNKNOWN', 'DEGRADED', 'PARTIAL', 'ACTIVE'), reason: text,
  runtime: nullable(shape({ enabled: bool, epoch: text, cache_max_age_seconds: integer,
    read_error: nullable(text), last_read_succeeded: bool })),
  store: nullable(shape({ revisions: list(revision), checks: list(check), last_check: nullable(check),
    last_activation: nullable(timestamp), uncovered: list(shape({ calendar_id: text, year: integer, reason: text })) })) })
const calendar = shape({ identifier: text, group: text, market: text, timezone: text, version: text,
  fund_code: nullable(text), purpose: oneOf('MARKET', 'SUBSCRIPTION'), coverage,
  coverage_periods: optional(list(coverage)), today: shape({ date: day, status: oneOf('OPEN', 'CLOSED', 'UNKNOWN'), reason: text }),
  evidence: list(shape({ url: officialUrl, published_on: nullable(day), reviewed_on: day, scope: text })),
  components: list(shape({ identifier: text, market: text, timezone: text, version: text })),
  early_closes: optional(list(shape({ date: day, time: clock }))), today_early_close: optional(clock) })
const data = shape({ evaluated_at: timestamp, groups: list(shape({ group: text, calendars: list(calendar) })),
  updates: optional(updates), subscription_constraints: shape({ status: text, reason: text }),
  nav_disclosure: shape({ status: text, reason: text }) })

export function readCalendars(value: unknown) {
  const envelope = shape({ schema_version: text, data })(value)
  if (envelope.schema_version !== 'trading-calendars-read-v1') throw new ApiError(0, 'INVALID_RESPONSE')
  return envelope.data
}
export type CalendarData = Decoded<typeof data>
export type CalendarMonitorState = { status: 'DISABLED' | 'UNKNOWN' | 'DEGRADED' | 'PARTIAL' | 'ACTIVE'; reason: string; checkedAt: string | null;
  currentUnknown?: string[]; futureYears?: number[] }

export const calendarName = (identifier: string) => ({ cn_interbank_bond: '银行间债券', abc_counter_bond: '银行柜台债券',
  cn_sse: '上海证券交易所', cn_sge: '上海黄金交易所', us_nyse: '纽约证券交易所', us_nasdaq: '纳斯达克',
  cn_fund_subscription: '境内基金申购', cn_sse_fund_subscription: '上交所基金申购', cn_sge_fund_subscription: '黄金基金申购',
  fund_017641_subscription: '017641 基金申购', fund_019172_subscription: '019172 基金申购',
  fund_017641_extra_closures: '017641 基金附加休市', fund_019172_extra_closures: '019172 基金附加休市',
} as Record<string, string>)[identifier] ?? identifier
export const calendarReason = (code: string) => code.startsWith('CALENDAR_REVISION_UNRESOLVED:')
  ? '官方资料存在冲突或年度依据不完整，更新尚未生效' : ({
  ANNUAL_EVIDENCE_MISSING: '年度安排尚未取得完整证据', ANNUAL_INCOMPLETE: '年度安排解析不完整',
  CALENDAR_AUTO_REFRESH_DISABLED: '自动更新未启用，使用已核验的有限覆盖版本',
  CALENDAR_RUNTIME_UNAVAILABLE: '日历运行状态无法读取', CALENDAR_STATUS_UNAVAILABLE: '更新记录无法读取，当前状态无法判断',
  CALENDAR_RUNTIME_READ_FAILED: '运行日历读取失败，当前版本需要核对', CALENDAR_SOURCE_CHECK_FAILED: '最近官方来源检查失败，保留此前合格版本',
  OFFICIAL_NOTICE_UNRESOLVED: '官方临时通知尚未核验，受影响日期暂无法确认',
  CALENDAR_NOTICE_UNRESOLVED: '官方临时通知尚未解析或核验，受影响日期暂无法确认',
  CALENDAR_NOT_CHECKED: '尚无本轮官方日历检查记录', CALENDAR_CHECK_INCOMPLETE: '本轮官方日历检查尚未完成',
  CALENDAR_CHECKS_UNAVAILABLE: '官方日历检查记录无法读取，当前结果未知',
  CALENDAR_NOT_PUBLISHED: '尚无已发布日历版本', CALENDAR_PUBLISHED: '已使用已发布版本',
  OUTSIDE_CALENDAR_COVERAGE: '该日期超出已核验覆盖范围', CALENDAR_UNKNOWN: '日历尚未核验',
  TRADING_DAY: '开放日', NON_TRADING_DAY: '休市日',
} as Record<string, string>)[code] ?? (code ? '日历结果待核对，请查看官方来源' : '未提供原因')
