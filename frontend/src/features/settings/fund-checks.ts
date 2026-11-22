import { day, decimal, integer, list, nullable, oneOf, period, shape, text, invalid } from '../read/decode'
import type { Decoded, Decoder } from '../read/decode'
const checkedAt: Decoder<string> = value => typeof value === 'string' && Number.isFinite(Date.parse(value)) && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : invalid()
const metric = shape({ expected: nullable(decimal), reported: nullable(decimal), difference: nullable(decimal), status: oneOf('MATCH', 'DIFFERENCE', 'NOT_EVALUATED') })
export const checkSchedule = shape({ application_date: day, expected_confirmation_date: nullable(day), waiting_open_days: nullable(integer), reason: nullable(text) })
export const checkComparison = shape({ units: metric, total_cost: metric, market_value: metric, unrealized_pl: metric, unrealized_return: metric })
export const fundChecksData = shape({ rule_status: text, upcoming: list(shape({ plan_id: text, fund_code: text, module: oneOf('equity', 'gold'), amount: decimal, fee_status: oneOf('FEE_CONFIRMED', 'FEE_UNCONFIRMED'), confirmation: nullable(checkSchedule) })),
  rows: list(shape({ id: text, checked_at: value => value === undefined || value === null ? null : checkedAt(value), fund_code: text, module: oneOf('equity', 'gold'), period, as_of_date: day,
  comparison: checkComparison,
  prediction: shape({ reasons: list(text), applications: list(shape({ date: day, amount: decimal,
    confirmation: checkSchedule })) }) })) })
export type FundChecksData = Decoded<typeof fundChecksData>
export type FundCheck = FundChecksData['rows'][number]
export const checkFields = [{ key: 'units', title: '份额', unit: 'fund_units' }, { key: 'total_cost', title: '总成本', unit: 'CNY' },
  { key: 'market_value', title: '当前市值', unit: 'CNY' }, { key: 'unrealized_pl', title: '浮动盈亏', unit: 'CNY' },
  { key: 'unrealized_return', title: '浮动收益率', unit: 'fraction' }] as const
export const checkReasons: Record<string, string> = { FEE_UNCONFIRMED: '实际渠道申购费用尚未核实，份额和收益暂不可核验',
  BASELINE_MISSING_OR_UNRESOLVED: '尚无可用的上次持仓基线，或基线含未处理在途数据',
  REPORTED_PENDING_BASIS_UNRESOLVED: '本次人工确认含在途数据，需先核对成本与份额归属口径',
  BASELINE_WINDOW_UNSUPPORTED: '基线间隔超出支持范围', APPLICATION_NAV_MISSING: '申请日的官方单位净值缺失',
  VALUATION_DATE_OR_NAV_MISSING: '市值对应的净值日期或官方净值缺失', APPLICATION_CALENDAR_UNKNOWN: '部分申请日期的开放日历未知',
  CALENDAR_UNKNOWN: '确认等待期间的开放日历未知', APPLICATION_DAY_CLOSED: '申请日未开放', CONFIRMATION_RULE_UNKNOWN: '该基金尚无确认时效规则' }
export const checkStatus = (value: string) => value === 'MATCH' ? '一致' : value === 'DIFFERENCE' ? '存在差异' : '无法核验'
