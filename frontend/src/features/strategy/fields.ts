/** Exact versioned field metadata; defaults apply only to explicit group resets. */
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
  { choices: ['WEIGHTED_BENCHMARK', 'FIXED_RANGE', 'DISABLED'] })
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
] as const) parameterFields[`bond.ytm.reference.${part}`] = spec(type, unit, `YTM 旧参考 ${name}`, '债券控制', extra)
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

export const benchmarkFields: Record<string, FieldSpec> = {}
export const curveLabels: Record<string, string> = { CYCC000: '国债', CYCC021: '国开债', CYCC023: '农发行债', CYCC024: '进出口银行债', CYCC84A: '地方政府债 AAA' }
export const tenorLabels: Record<string, string> = { '3':'3个月', '6':'6个月', '12':'1年', '24':'2年', '36':'3年', '60':'5年', '84':'7年', '120':'10年' }
for (const [group, labels] of Object.entries({ curve: curveLabels, tenor: tenorLabels }))
  for (const [key, label] of Object.entries(labels)) benchmarkFields[`bond.benchmark.${group}.${key}`] = spec('decimal', 'fraction', label, '债券基准', { ...fraction, nullable:false })
export const legacyWeights: Record<string, string> = Object.fromEntries([
  ...Object.keys(curveLabels).map((key,i)=>[`bond.benchmark.curve.${key}`, ['0.4','0.25','0.1','0.1','0.15'][i]!]),
  ...['3','6','12','24','36','60','84','120'].map((key,i)=>[`bond.benchmark.tenor.${key}`, ['0.05','0.05','0.15','0.15','0.25','0.2','0.1','0.05'][i]!]),
])
export const conservativeDefaults: Record<string, Value> = {
  ...Object.fromEntries(Object.entries({ allocation:{equity:['0.2','0.3'],bond:['0.5','0.6'],gold:['0','0.1'],investment_cash:['0.1','0.2']},equity:{sp500:['0.45','0.55'],nasdaq100:['0.1','0.2'],china_low_vol_dividend:['0.3','0.4']} }).flatMap(([group,buckets])=>Object.entries(buckets).flatMap(([bucket,bounds])=>[
    [`${group}.${bucket}.lower`,bounds[0]], [`${group}.${bucket}.upper`,bounds[1]], [`${group}.${bucket}.lower_tolerance`,group==='allocation'?'0.02':'0.03'], [`${group}.${bucket}.upper_tolerance`,group==='allocation'?'0.02':'0.03'],
  ]))),
  'cash.emergency.include_in_strategic_denominator':true,
  'bond.duration.target':'2', 'bond.duration.lower':'1', 'bond.duration.upper':'3', 'bond.duration.lower_tolerance':'0.25', 'bond.duration.upper_tolerance':'0.25',
  'bond.ytm.mode':'WEIGHTED_BENCHMARK', 'bond.ytm.lower':null,'bond.ytm.upper':null,'bond.ytm.lower_tolerance':'0.002','bond.ytm.upper_tolerance':'0.002',
  ...Object.fromEntries(Object.keys(curveLabels).map((key,i)=>[`bond.benchmark.curve.${key}`,['0.5','0.2','0.1','0.1','0.1'][i]!])),
  ...Object.fromEntries(['3','6','12','24','36','60','84','120'].map((key,i)=>[`bond.benchmark.tenor.${key}`,['0.1','0.15','0.25','0.25','0.15','0.05','0.03','0.02'][i]!])),
}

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
  OFF: '关闭', MANUAL: '手动', AUTO: '自动', CNY: '人民币', MARKET_MEDIAN: '已停用的旧模式', WEIGHTED_BENCHMARK: '加权基准', FIXED_RANGE: '固定区间', DISABLED: '禁用', TRADING_DAYS: '交易日',
  CALENDAR_DAYS: '自然日', DISCLOSURE_CADENCE: '披露周期', GOVERNMENT: '国债', LOCAL_GOVERNMENT: '地方政府债',
  CHINA_DEVELOPMENT_BANK: '国家开发银行债', AGRICULTURAL_DEVELOPMENT_BANK: '农业发展银行债', EXPORT_IMPORT_BANK: '进出口银行债',
}
export function unitLabel(field: FieldSpec) {
  if (['date', 'boolean', 'enum', 'enum_list'].includes(field.type)) return ''
  return field.unit === 'fraction' ? field.percentagePoints ? '百分点' : '%' :
    ({ years: '年', currency: '元', days: '日', months: '月', count: '个', month_of_year: '月份' } as Record<string, string>)[field.unit] ?? field.unit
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
  if (field.type === 'date') return String(value)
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

const share = (label: string, group: string) => spec('decimal', 'fraction', label, group, { ...fraction, nullable: false })
export const v4Fields: Record<string, FieldSpec> = {
  'survival.tier1_cash_months': spec('integer', 'months', '第一层现金', '生存底线', { nullable:false, minimum:1, maximum:8 }),
  'survival.tier2_total_months': spec('integer', 'months', '第二层累计保障（6–8）', '生存底线', { nullable:false, minimum:6, maximum:8 }),
  'survival.short_bond_max_days': spec('integer', 'days', '短债剩余期限上限', '生存底线', { nullable:false, minimum:1, maximum:365 }),
  'asymmetric.strategic_share': share('战略份额', '资金分配'),
  'asymmetric.tactical_share': share('战术份额', '资金分配'),
  'asymmetric.tactical_derivatives_enabled': spec('boolean','boolean','战术衍生品（第二阶段预留）','资金分配',{ nullable:false }),
  'bond.barbell.short_share': share('短债', '杠铃配置'),
  'bond.barbell.med_share': share('中期债', '杠铃配置'),
  'bond.barbell.long_share': share('长债', '杠铃配置'),
  'goal.downshift_mode': spec('enum','mode','降档方式','目标降档',{ nullable:false, choices:['OFF','MANUAL','AUTO'] }),
  'goal.downshift_rearm_ratio': { ...share('恢复阈值', '目标降档'), minimum:1, maximum:999999 },
}
export const allFields = { ...parameterFields, ...groupSwitchFields, ...benchmarkFields, ...v4Fields }
const currentFields = Object.fromEntries(Object.entries(allFields).filter(([key]) =>
  !['rebalance.', 'settings.rebalance.', 'allocation.investment_cash.'].some(prefix => key.startsWith(prefix))))
export function versionFields(version: number) {
  return version === 4 ? currentFields : { ...parameterFields, ...(version >= 2 ? groupSwitchFields : {}),
    ...(version === 3 ? benchmarkFields : {}) }
}
