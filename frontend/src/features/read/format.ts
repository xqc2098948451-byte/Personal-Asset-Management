import type { Json } from './decode'
export const names: Record<string, string> = { equity: '股票', bond: '债券', gold: '黄金', cash: '投资现金',
  sp500: 'S&P 500', nasdaq100: 'Nasdaq 100', china_low_vol_dividend: '中国低波红利', EMERGENCY: '应急现金',
  INVESTMENT: '投资现金', PENDING_ALLOCATION: '待分配现金', ALLOCATION: '配置', BOND_DURATION: '债券久期',
  BOND_YTM: '债券收益率', LIQUIDITY: '流动性', EXECUTION: '执行约束', portfolio: '组合',
  HEALTHY: '正常', PARTIAL: '部分可用', DEGRADED: '异常', UNKNOWN: '未知', NOT_AVAILABLE: '不可用',
  RUNNING: '运行中', SUCCEEDED: '成功', FAILED: '失败', SKIPPED: '已跳过', READY: '待确认',
  NOT_EVALUATED: '无法可靠评估', GREEN: '区间内', YELLOW: '需关注', RED: '需人工检查', INFO: '信息',
  NORMAL: '正常', CONSTRAINED: '受限', SUSPENDED: '暂停', LIMITED: '限额申购', AVAILABLE: '可用',
  UNAVAILABLE: '不可用', DAILY: '每日', WEEKLY: '每周', MONTHLY: '每月',
  NEW_CASH: '新增资金', COUPON_OR_MATURITY: '票息或自然到期资金', EXISTING_ASSETS: '已有资产',
  CNY: '元', fraction: '%', DECIMAL_RATE: '%', years: '年', YEARS: '年', months: '个月',
  fund_units: '份', CNY_PER_1BP: '元 / 1bp', CNY_PER_100_FACE: '元 / 每百元面额', NAV_PER_FUND_UNIT: '元 / 份',
  NOT_APPLICABLE: '不适用', ORIGINAL: '原件', CURRENT_CORRECTED_VIEW: '当前更正视图',
  MARKET_RECOVERED: '市场状态恢复', STRATEGY_SUPERSEDED: '策略版本替代',
}
export const label = (value: string | null | undefined): string => value == null || value === '' ? '未提供' : names[value] ?? value
/** Decimal shift for presentation only, never Number() on monetary text. */
export function percent(value: string | null): string {
  if (value === null) return '—'
  const negative = value.startsWith('-'), raw = negative ? value.slice(1) : value
  const [whole = '0', fraction = ''] = raw.split('.')
  const scale = Math.max(fraction.length - 2, 0)
  const digits = (whole + fraction.padEnd(2, '0')).replace(/^0+(?=\d)/, '').padStart(scale + 1, '0')
  return `${negative ? '-' : ''}${scale ? `${digits.slice(0, -scale) || '0'}.${digits.slice(-scale)}` : digits}`
}
export const amount = (value: string | null | undefined, unit = 'CNY') => value == null ? '未提供' : `${['fraction', 'DECIMAL_RATE'].includes(unit) ? percent(value) : value} ${label(unit)}`
export function reason(value: string | null | undefined): string {
  const messages: Record<string, string> = { GOAL_DISABLED: '目标已关闭', INPUT_MISSING: '输入数据缺失',
    FIELD_LEVEL_STATUS_NOT_AVAILABLE: '字段状态未提供', CASHFLOW_INPUT_UNAVAILABLE: '现金流输入不足',
    MATURITY_STRUCTURE_NOT_PERSISTED_IN_RUN: '当前估值批次未保存期限结构',
    DURATION_CONTRIBUTION_NOT_PERSISTED_IN_RUN: '当前估值批次未保存久期贡献',
    DV01_CONTRIBUTION_NOT_PERSISTED_IN_RUN: '当前估值批次未保存 DV01 贡献',
    LIQUIDITY_ASSESSMENT_NOT_PERSISTED_IN_RUN: '当前估值批次未保存流动性评估',
    INDEX_DISPLAY_OUTPUT_NOT_PERSISTED_IN_RUN: '当前估值批次未保存指数展示数据',
    BACKUP_PROVIDER_NOT_IMPLEMENTED_WU039: '备份与恢复提供方尚未接入', NEVER_RUN: '尚无运行记录',
    NO_MAINTENANCE_RECORD: '尚无维护记录', NO_CONFIRMATION_RECORD: '尚无人工确认记录', NO_LEASE: '尚无调度租约',
    NO_SNAPSHOT_RECORD: '尚无月度快照', CLEANUP_DISABLED: '清理未启用', NO_RELEASE_RECORD: '尚无发布记录' }
  return value ? `${messages[value] ?? '服务端原因'}（${value}）` : '原因未提供'
}
export function explain(value: Json, unit?: string): string {
  if (value === null) return '未提供'
  if (typeof value === 'string') return unit && /^-?\d+(?:\.\d+)?$/.test(value) ? amount(value, unit) : label(value)
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'number') return String(value)
  if (Array.isArray(value)) return value.map(item => explain(item, unit)).join('、') || '无记录'
  if ('$decimal' in value) return explain(value.$decimal!, unit)
  if ('lower' in value || 'upper' in value) return `${explain(value.lower ?? null, typeof value.unit === 'string' ? value.unit : unit)} ～ ${explain(value.upper ?? null, typeof value.unit === 'string' ? value.unit : unit)}`
  return '见具体说明'
}
export function chinaToday() {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const get = (kind: string) => parts.find(part => part.type === kind)!.value
  return `${get('year')}-${get('month')}-${get('day')}`
}
