import { privacyMode } from '../theme/privacy'
import type { Json } from './decode'
export const names: Record<string, string> = { equity: '股票', bond: '债券', gold: '黄金', cash: '投资现金',
  sp500: 'S&P 500', nasdaq100: 'Nasdaq 100', china_low_vol_dividend: '中国低波红利', EMERGENCY: '现金余额（旧记录）',
  INVESTMENT: '投资现金', PENDING_ALLOCATION: '待分配现金', FIXED_EXPENSE: '固定支出', ALLOCATION: '配置', BOND_DURATION: '债券久期',
  BOND_YTM: '债券收益率', LIQUIDITY: '流动性', EXECUTION: '执行约束', portfolio: '组合', bond_portfolio: '债券组合',
  HEALTHY: '正常', PARTIAL: '部分可用', DEGRADED: '异常', UNKNOWN: '未知', NOT_AVAILABLE: '不可用',
  RUNNING: '运行中', SUCCEEDED: '成功', FAILED: '失败', SKIPPED: '已跳过', READY: '待确认',
  NOT_EVALUATED: '无法可靠评估', GREEN: '区间内', YELLOW: '需关注', RED: '需人工检查', INFO: '信息',
  NORMAL: '正常', CONSTRAINED: '受限', SUSPENDED: '暂停', LIMITED: '限额申购', AVAILABLE: '可用',
  UNAVAILABLE: '不可用', DAILY: '每日', WORKDAY: '每个工作日', WEEKLY: '每周', MONTHLY: '每月',
  NEW_CASH: '新增资金', COUPON_OR_MATURITY: '票息或自然到期资金', EXISTING_ASSETS: '已有资产',
  CNY: '元', CNY_PER_MONTH: '元/月', fraction: '%', DECIMAL_RATE: '%', years: '年', YEARS: '年', months: '个月',
  fund_units: '份', CNY_PER_1BP: '元 / 1bp', CNY_PER_100_FACE: '元 / 每百元面额', NAV_PER_FUND_UNIT: '元 / 份',
  NOT_APPLICABLE: '不适用', ORIGINAL: '原件', CURRENT_CORRECTED_VIEW: '当前更正视图',
  MARKET_RECOVERED: '市场状态恢复', STRATEGY_SUPERSEDED: '策略版本替代',
  YES: '是', NO: '否', HOLDING: '基金持仓', CASH: '现金', NONE: '无', MISSING: '缺失', CONFLICT: '冲突',
  COMPLETE: '完整', INCOMPLETE: '不完整', MARKET_MEDIAN: '已停用的旧模式', WEIGHTED_BENCHMARK: '加权基准', FIXED_RANGE: '固定区间', DISABLED: '关闭',
  account: '账户事实', nav: '基金净值', valuation_reference: '估值参考',
}
export const label = (value: string | null | undefined): string => value == null || value === '' ? '未提供' : value.startsWith('holding_') ? '持仓' : names[value] ?? value
export function deviationTone(value: string | null | undefined) {
  const sign = Math.sign(Number(value))
  return sign === 1 ? 'positive' : sign === -1 ? 'negative' : undefined
}

/** Decimal shift for presentation only, never Number() on monetary text. */
export function percent(value: string | null, decimalPlaces?: number): string {
  if (value === null) return '—'
  const negative = value.startsWith('-'), raw = negative ? value.slice(1) : value
  const [whole = '0', fraction = ''] = raw.split('.')
  const scale = Math.max(fraction.length - 2, 0)
  const digits = (whole + fraction.padEnd(2, '0')).replace(/^0+(?=\d)/, '').padStart(scale + 1, '0')
  if (decimalPlaces !== undefined) {
    if (!Number.isInteger(decimalPlaces) || decimalPlaces < 0 || decimalPlaces > 20) throw new RangeError('Invalid display precision')
    const shift = scale - decimalPlaces, magnitude = BigInt(digits)
    const divisor = 10n ** BigInt(Math.abs(shift))
    const rounded = shift > 0 ? magnitude / divisor + (magnitude % divisor * 2n >= divisor ? 1n : 0n) : magnitude * divisor
    const fixed = rounded.toString().padStart(decimalPlaces + 1, '0')
    return `${negative && rounded !== 0n ? '-' : ''}${decimalPlaces ? `${fixed.slice(0, -decimalPlaces)}.${fixed.slice(-decimalPlaces)}` : fixed}`
  }
  return `${negative ? '-' : ''}${scale ? `${digits.slice(0, -scale) || '0'}.${digits.slice(-scale)}` : digits}`
}
/** Round a decimal string for display without losing precision through Number. */
export function fixedDecimal(value: string, places = 2): string {
  if (!Number.isInteger(places) || places < 0 || places > 20) throw new RangeError('Invalid display precision')
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) return value
  const negative = value.startsWith('-'), raw = negative ? value.slice(1) : value
  const [whole, fraction = ''] = raw.split('.')
  const kept = fraction.padEnd(places + 1, '0')
  const magnitude = BigInt(whole + kept.slice(0, places)) + (kept[places] >= '5' ? 1n : 0n)
  const digits = magnitude.toString().padStart(places + 1, '0')
  return `${negative && magnitude !== 0n ? '-' : ''}${places ? `${digits.slice(0, -places)}.${digits.slice(-places)}` : digits}`
}
export const amount = (value: string | null | undefined, unit = 'CNY', decimalPlaces?: number) => value == null ? '未提供' : privacyMode.value && (unit.startsWith('CNY') || unit === 'fund_units') ? '****' : `${['fraction', 'DECIMAL_RATE'].includes(unit) ? percent(value, decimalPlaces) : decimalPlaces === undefined ? value : fixedDecimal(value, decimalPlaces)} ${label(unit)}`
export function reason(value: string | null | undefined): string {
  const messages: Record<string, string> = { GOAL_DISABLED: '目标已关闭', INPUT_MISSING: '输入数据缺失',
    FIELD_LEVEL_STATUS_NOT_AVAILABLE: '字段状态未提供', CASHFLOW_INPUT_UNAVAILABLE: '现金流输入不足',
    CONTRACTUAL_DATE_ESTIMATE: '未来票息及本金为合同日期测算', CASHFLOW_PARTIAL: '部分持仓现金流资料不足',
    BOND_REFERENCE_MISSING: '尚无对应债券资料', BOND_METRICS_NOT_COMPUTED: '正在等待系统计算',
    BOND_REDEMPTION_PROOF_MISSING: '尚未确认到期偿还本金', BOND_MATURITY_CONFLICT: '报价与条款的到期日不一致',
    BOND_OPTION_UNSUPPORTED: '含特殊选择权，当前计算暂不支持', BOND_INSTALLMENT_UNSUPPORTED: '分期还本债券暂不支持',
    BOND_PERPETUAL_UNSUPPORTED: '永续债券暂不支持', BOND_MATURED: '债券已到期',
    BOND_SCHEDULE_MISSING_OR_DUPLICATE: '付息日期缺失或重复', BOND_IRREGULAR_SCHEDULE_UNSUPPORTED: '付息日期不规则，暂无法计算',
    MATURITY_STRUCTURE_NOT_PERSISTED_IN_RUN: '当前估值批次未保存期限结构',
    DURATION_CONTRIBUTION_NOT_PERSISTED_IN_RUN: '当前估值批次未保存久期贡献',
    DV01_CONTRIBUTION_NOT_PERSISTED_IN_RUN: '当前估值批次未保存 DV01 贡献',
    YIELD_NO_COMPLETE_BUNDLE: '尚无同一业务日期的完整五类收盘收益率曲线',
    WEIGHTED_REFERENCE_OLDER_DATE: '沿用较早业务日期的有效加权基准',
    DURATION_BOUNDS_UNSET: '久期上下限尚未设置，目标久期无法计算',
    INDEX_DISPLAY_OUTPUT_NOT_PERSISTED_IN_RUN: '当前估值批次未保存指数展示数据',
    BACKUP_PROVIDER_NOT_IMPLEMENTED_WU039: '备份与恢复提供方尚未接入', NEVER_RUN: '尚无运行记录',
    NO_MAINTENANCE_RECORD: '尚无维护记录', NO_CONFIRMATION_RECORD: '尚无人工确认记录', NO_LEASE: '尚无调度租约',
    NO_SNAPSHOT_RECORD: '尚无月度快照', CLEANUP_DISABLED: '清理未启用', NO_RELEASE_RECORD: '尚无发布记录' }
  Object.assign(messages, { ZERO_COST: '成本为零，收益率不可评估', METRIC_NOT_PERSISTED_IN_RUN: '当前估值批次未保存此指标', NAV_MISSING: '基金净值缺失', NAV_UNRELIABLE: '基金净值证据不可靠',
    NAV_DATE_MISSING: '净值日期缺失', COST_MISSING: '成本缺失', COST_ZERO: '成本为零，收益率不可评估', COST_BASIS_UNRESOLVED: '成本口径尚未确认',
    FX_MISSING: '汇率缺失', FX_UNRELIABLE: '汇率证据不可靠', FX_PAIR_MISMATCH: '汇率币种对不一致', FX_UNIT_MISMATCH: '汇率单位不一致',
    FX_DATE_MISSING: '汇率日期缺失', FX_REFERENCE_MISSING: '汇率参考依据缺失', INPUT_AFTER_VALUATION: '输入日期晚于估值日期',
    UNIT_MISMATCH: '单位不一致', INPUT_UNRELIABLE: '输入证据不可靠', NUMERIC_RANGE: '数值超出可评估范围', NEGATIVE_NET_ASSET_PATH: '净资产为负，未将资产复利模型用于负债预测',
    IN_TRANSIT_UNRESOLVED: '在途事实尚未确认', IN_TRANSIT_OWNER_MISSING: '在途归属缺失', IN_TRANSIT_OWNER_CONFLICT: '在途归属冲突',
    IN_TRANSIT_NOT_REPRESENTED: '在途事实未完整记录', DUPLICATE_COMPONENT: '存在重复计入项目', EQUITY_BUCKET_MISSING: '权益战略桶缺失',
    ZERO_STRATEGIC_BASE: '战略投资分母为零', ZERO_EQUITY_BASE: '权益资产分母为零', TARGET_MISSING: '目标假设缺失', TARGET_NONPOSITIVE: '目标资产值无效',
    EXPENSE_MISSING: '月度生活费假设缺失', EXPENSE_NONPOSITIVE: '月度生活费假设无效', RETURN_MISSING: '长期规划收益率假设缺失',
    CONTRIBUTION_MISSING: '年度新增投入假设缺失', TIME_MISSING: '目标时间假设缺失', TIME_CONFLICT: '目标时间假设冲突',
    SERIES_UNRELIABLE: '历史序列不可靠', HISTORY_INCOMPLETE: '历史数据不完整', ADJUSTMENT_UNKNOWN: '历史调整口径未知', WINDOW_INCOMPLETE: '历史窗口不完整',
    DUPLICATE_SERIES_DATE: '历史序列日期重复', INVALID_SERIES_VALUE: '历史序列值无效', INELIGIBLE_SERIES: '历史序列不符合评估条件',
    TARGET_OR_TOLERANCE_MISSING: '目标区间或容忍带未配置', YTM_MODE_MISSING: '债券收益率评估模式未配置', EXECUTION_POLICY_MISSING: '执行约束规则未配置',
    PURCHASE_CONSTRAINT_MISSING: '申购约束证据缺失', EXACT_NAV_INPUT_UNAVAILABLE: '该基金对应的净值输入不可用',
    ACCEPTED_QUOTE_SIDE_UNAVAILABLE: '该方向没有已接受报价', ACCEPTED_MATURITY_INPUT_UNAVAILABLE: '已接受的到期合同输入不可用',
    MANUAL_REVIEW_DEVIATION: '指标偏离，需人工检查', WITHIN_TARGET: '处于目标区间内', NO_EXPOSURE: '当前没有相关资产敞口',
    RELIABLE_RED: '已知可靠事项达到人工检查阈值', RELIABLE_YELLOW: '已知可靠事项需要关注', RELIABLE_GREEN: '已知可评估事项均在区间内',
    CRITICAL_RULE_UNKNOWN: '存在关键未知规则，无法给出可靠总体判断', NO_KNOWN_EVALUATION: '尚无可可靠评估的规则',
    BEHIND: '落后于规划假设路径', STALE: '历史或当前数据陈旧', MISSING: '数据缺失', CONFLICT: '数据存在冲突',
    HISTORICAL_ASSESSMENT_INCOMPLETE: '历史评估覆盖不足' })
  if (!value) return '原因未提供'
  return value.split(';').map(part => {
    const token = part.trim().replace(/^(?:current|metric|configuration):/, '')
    return messages[token] ?? '服务端尚未提供可显示的解释，请查看技术依据'
  }).join('；')
}
export function explain(value: Json, unit?: string, decimalPlaces?: number): string {
  if (value === null) return '未提供'
  if (typeof value === 'string') return unit && /^-?\d+(?:\.\d+)?$/.test(value) ? amount(value, unit, decimalPlaces) : label(value)
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'number') return String(value)
  if (Array.isArray(value)) return value.map(item => explain(item, unit, decimalPlaces)).join('、') || '无记录'
  if ('$decimal' in value) return explain(value.$decimal!, unit, decimalPlaces)
  if ('lower' in value || 'upper' in value) return `${explain(value.lower ?? null, typeof value.unit === 'string' ? value.unit : unit, decimalPlaces)} ～ ${explain(value.upper ?? null, typeof value.unit === 'string' ? value.unit : unit, decimalPlaces)}`
  return '见具体说明'
}
export function chinaToday() {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const get = (kind: string) => parts.find(part => part.type === kind)!.value
  return `${get('year')}-${get('month')}-${get('day')}`
}

export function isExactZero(value: string | null | undefined): boolean {
  return typeof value === 'string' && /^0(?:\.0+)?$/.test(value)
}
