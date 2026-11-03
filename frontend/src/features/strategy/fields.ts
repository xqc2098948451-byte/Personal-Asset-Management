/** Closed WU-004 schema v1 metadata, with no runtime target/default values. */
export type Value = string | number | boolean | string[] | number[] | null
export type FieldType = 'decimal' | 'integer' | 'boolean' | 'enum' | 'currency' | 'enum_list' | 'integer_list' | 'identifier' | 'date'
export interface FieldSpec {
  type: FieldType; unit: string; label: string; group: string; nullable: boolean
  scale: number | null; minimum: number | null; maximum: number | null; choices: readonly string[]
  percentagePoints?: boolean
}
const spec = (type: FieldType, unit: string, label: string, group: string,
  extra: Partial<FieldSpec> = {}): FieldSpec => ({ type, unit, label, group, nullable: true,
    scale: null, minimum: null, maximum: null, choices: [], ...extra })
const fraction = { scale: 6, minimum: 0, maximum: 1000000 }
const years = { scale: 6, minimum: 0 }
export const parameterFields: Record<string, FieldSpec> = {}
export const groupSwitchFields: Record<string, FieldSpec> = {
  'settings.allocation.enabled': spec('boolean', 'boolean', '顶层配置区间', '启用设置', { nullable: false }),
  'settings.equity.enabled': spec('boolean', 'boolean', '股票子类区间', '启用设置', { nullable: false }),
  'settings.bond.enabled': spec('boolean', 'boolean', '债券控制', '启用设置', { nullable: false }),
  'settings.cash.enabled': spec('boolean', 'boolean', '现金口径', '启用设置', { nullable: false }),
  'settings.rebalance.enabled': spec('boolean', 'boolean', '再平衡检查', '启用设置', { nullable: false }),
}
for (const [group, title, buckets] of [
  ['allocation', '顶层配置区间', { equity: '股票', bond: '债券', gold: '黄金', investment_cash: '主动投资现金' }],
  ['equity', '股票子类区间', { sp500: '标普500', nasdaq100: '纳斯达克100', china_low_vol_dividend: '中国低波红利' }],
] as const) {
  for (const [bucket, label] of Object.entries(buckets)) for (const [side, name] of [['lower', '下限'], ['upper', '上限']]) {
    parameterFields[`${group}.${bucket}.${side}`] = spec('decimal', 'fraction', `${label} ${name}`, title, { ...fraction, nullable: false })
    parameterFields[`${group}.${bucket}.${side}_tolerance`] = spec('decimal', 'fraction', `${label} ${name}容忍`, title,
      { ...fraction, percentagePoints: true })
  }
}
for (const [part, name] of Object.entries({ target: '目标', lower: '下限', upper: '上限', lower_tolerance: '下限容忍', upper_tolerance: '上限容忍' })) {
  parameterFields[`bond.duration.${part}`] = spec('decimal', 'years', `修正久期 ${name}`, '债券控制', years)
}
parameterFields['bond.ytm.mode'] = spec('enum', 'mode', 'YTM 控制模式', '债券控制',
  { choices: ['MARKET_MEDIAN', 'FIXED_RANGE', 'DISABLED', 'WEIGHTED_BENCHMARK'] })
for (const [part, name] of Object.entries({ lower: '下限', upper: '上限', lower_tolerance: '下限容忍', upper_tolerance: '上限容忍' })) {
  parameterFields[`bond.ytm.${part}`] = spec('decimal', 'fraction', `YTM ${name}`, '债券控制',
    part.endsWith('tolerance') ? { ...fraction, percentagePoints: true } : { scale: 6 })
}
for (const [part, type, unit, name, extra] of [
  ['currency', 'currency', 'currency_code', '参考币种', {}],
  ['bond_types', 'enum_list', 'bond_type', '参考债券类型', { choices: ['GOVERNMENT', 'LOCAL_GOVERNMENT', 'CHINA_DEVELOPMENT_BANK', 'AGRICULTURAL_DEVELOPMENT_BANK', 'EXPORT_IMPORT_BANK'] }],
  ['maturity_lower', 'decimal', 'years', '剩余期限下限', years],
  ['maturity_upper', 'decimal', 'years', '剩余期限上限', years],
  ['minimum_sample_size', 'integer', 'count', '最低样本数', { minimum: 1, maximum: 100000 }],
] as const) parameterFields[`bond.ytm.reference.${part}`] = spec(type, unit, `YTM 中位数 ${name}`, '债券控制', extra)
parameterFields['cash.emergency.include_in_strategic_denominator'] = spec('boolean', 'boolean', '现金余额计入战略分母', '现金口径', { nullable: false })
for (const [scope, label] of Object.entries({ equity_market: '股票市场', gold_market: '黄金市场', abc_quote: '农行报价', manual_holdings: '手工持仓', cash: '现金', qdii_nav: 'QDII 净值' })) {
  const choices = scope === 'qdii_nav' ? ['DISCLOSURE_CADENCE'] : ['manual_holdings', 'cash'].includes(scope)
    ? ['CALENDAR_DAYS'] : ['TRADING_DAYS', 'CALENDAR_DAYS']
  parameterFields[`freshness.${scope}.basis`] = spec('enum', 'freshness_basis', `${label} 新鲜度口径`, '数据新鲜度', { nullable: false, choices })
  parameterFields[`freshness.${scope}.max_age`] = spec('integer', 'days', `${label} 最大数据年龄`, '数据新鲜度', { minimum: 0, maximum: 36500 })
  parameterFields[`freshness.${scope}.calendar`] = spec('identifier', 'calendar_id', `${label} 交易日历版本`, '数据新鲜度')
}
parameterFields['freshness.qdii_nav.disclosure_reference'] = spec('identifier', 'disclosure_rule_id', 'QDII 披露周期规则版本', '数据新鲜度')
parameterFields['rebalance.interval_months'] = spec('integer', 'months', '再平衡间隔', '再平衡', { nullable: false, minimum: 1, maximum: 12 })
parameterFields['rebalance.months'] = spec('integer_list', 'month_of_year', '再平衡月份（逗号分隔）', '再平衡', { nullable: false, minimum: 1, maximum: 12 })

export const goalFields: Record<string, FieldSpec> = {
  enabled: spec('boolean', 'boolean', '启用目标', '目标', { nullable: false }),
  target_age: spec('integer', 'years', '目标年龄', '目标', { minimum: 1, maximum: 150 }),
  age_reference_age: spec('integer', 'years', '年龄基准', '目标', { minimum: 0, maximum: 150 }),
  age_reference_date: spec('date', 'calendar_date', '年龄基准日期', '目标'),
  target_date: spec('date', 'calendar_date', '目标日期', '目标'),
  currency: spec('enum', 'currency_code', '目标币种', '目标', { nullable: false, choices: ['CNY'] }),
  target_assets: spec('decimal', 'currency', '目标资产', '目标', { scale: 2, minimum: 1 }),
  monthly_living_expense: spec('decimal', 'currency', '月生活费', '目标', { scale: 2, minimum: 0 }),
  planning_return: spec('decimal', 'fraction', '规划年收益率', '目标', { scale: 6, minimum: -999999 }),
  annual_contribution: spec('decimal', 'currency', '年度投入假设', '目标', { scale: 2, minimum: 0 }),
}
export const choiceLabels: Record<string, string> = {
  MARKET_MEDIAN: '市场中位数', WEIGHTED_BENCHMARK: '加权基准', FIXED_RANGE: '固定区间', DISABLED: '禁用', TRADING_DAYS: '交易日',
  CALENDAR_DAYS: '自然日', DISCLOSURE_CADENCE: '披露周期', GOVERNMENT: '国债', LOCAL_GOVERNMENT: '地方政府债',
  CHINA_DEVELOPMENT_BANK: '国家开发银行债', AGRICULTURAL_DEVELOPMENT_BANK: '农业发展银行债', EXPORT_IMPORT_BANK: '进出口银行债',
}
export function unitLabel(field: FieldSpec) {
  return field.unit === 'fraction' ? field.percentagePoints ? '百分点' : '%' :
    ({ years: '年', currency: 'CNY 元', days: '日', months: '月', count: '个', month_of_year: '月份' } as Record<string, string>)[field.unit] ?? field.unit
}
function shift(value: string, power: number) {
  if (!/^-?\d+(?:\.\d+)?$/.test(value) || value.length > 128) throw new TypeError('请输入精确十进制数。')
  const [whole = '0', fraction = ''] = value.replace('-', '').split('.')
  const negative = value.startsWith('-'), digits = (whole + fraction).replace(/^0+(?=\d)/, '')
  let scale = fraction.length - power, integer = BigInt(digits)
  if (scale < 0) { integer *= 10n ** BigInt(-scale); scale = 0 }
  const text = integer.toString().padStart(scale + 1, '0')
  const result = scale ? `${text.slice(0, -scale)}.${text.slice(-scale)}`.replace(/0+$/, '').replace(/\.$/, '') : text
  return negative && integer !== 0n ? '-' + result : result
}
export function inputValue(value: Value, field: FieldSpec): string {
  if (value === null) return ''
  if (field.type === 'decimal' && field.unit === 'fraction') return shift(String(value), 2)
  return Array.isArray(value) ? value.join(',') : String(value)
}
export function displayValue(value: Value, field: FieldSpec): string {
  if (value === null) return field.label.includes('容忍') ? '未设置' : '未配置'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (Array.isArray(value)) return value.map(item => choiceLabels[item] ?? item).join('、')
  if (field.type === 'enum') return choiceLabels[String(value)] ?? String(value)
  return `${inputValue(value, field)}${field.unit === 'fraction' ? field.percentagePoints ? ' 个百分点' : '%' : ' ' + unitLabel(field)}`
}
export function parseInput(text: string, field: FieldSpec): Value {
  if (text === '') { if (field.nullable) return null; throw new TypeError('此项不能为空。') }
  if (field.type === 'decimal') {
    const result = shift(text, field.unit === 'fraction' ? -2 : 0)
    if ((result.split('.')[1]?.length ?? 0) > (field.scale ?? 0)) throw new TypeError('小数精度超出字段约定。')
    return result
  }
  if (field.type === 'integer' || field.type === 'integer_list') {
    const values = text.split(',').map(item => {
      if (!/^\d+$/.test(item.trim()) || !Number.isSafeInteger(Number(item))) throw new TypeError('请输入整数。')
      return Number(item)
    })
    if (field.type === 'integer' && values.length !== 1) throw new TypeError('请输入一个整数。')
    return field.type === 'integer' ? values[0]! : values
  }
  return text
}
