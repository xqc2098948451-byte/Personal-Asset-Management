/** User-facing checks mirror the existing schema; server validation remains authoritative. */
import { inputValue, unitLabel } from './fields'
import type { FieldSpec, Value } from './fields'
import type { Candidate } from './model'

export function fieldValueHint(spec: FieldSpec): string {
  const bound = (value: number) => {
    if (spec.type !== 'decimal') return String(value)
    const scale = spec.scale ?? 0, text = String(Math.abs(value)).padStart(scale + 1, '0')
    const decimal = (value < 0 ? '-' : '') + (scale ? `${text.slice(0, -scale)}.${text.slice(-scale)}` : text)
    return inputValue(decimal, spec)
  }
  if (spec.type === 'decimal' || spec.type === 'integer') {
    const unit = unitLabel(spec)
    const range = spec.minimum !== null && spec.maximum !== null
      ? `范围为 ${bound(spec.minimum)}–${bound(spec.maximum)} ${unit}。`
      : spec.minimum !== null ? `不能小于 ${bound(spec.minimum)} ${unit}。` : ''
    return spec.type === 'integer' ? `请输入有效整数。${range}`
      : `请输入有效数值，最多 ${Math.max(0, (spec.scale ?? 0) - (spec.unit === 'fraction' ? 2 : 0))} 位小数。${range}`
  }
  if (spec.type === 'date') return '请输入有效日期（年-月-日），请核对月份及当月天数。'
  if (spec.type === 'integer_list') return `请输入不重复的整数，使用逗号分隔；每项范围为 ${spec.minimum}–${spec.maximum}。`
  if (spec.type === 'currency') return '请输入三位大写币种代码，例如 CNY。'
  if (spec.type === 'identifier') return '请使用小写字母开头的标识，仅含小写字母、数字或下划线，最多64个字符。'
  return '请选择有效选项；必填项不能为空，列表选项不能重复。'
}

export function crossFieldErrors(candidate: Candidate, invalid: Record<string, string>): Record<string, string> {
  const errors = { ...invalid }
  const value = (key: string): Value => candidate.parameters[key]!.value
  const has = (key: string) => value(key) !== null
  const valid = (...keys: string[]) => keys.every(key => !invalid[key])
  const add = (keys: string[], message: string) => {
    for (const key of keys) if (!errors[key]) errors[key] = message
  }
  const scaled = (key: string) => {
    const [whole, fraction = ''] = String(value(key)).split('.')
    const negative = whole!.startsWith('-')
    const integer = BigInt(whole!.replace('-', '') + fraction.padEnd(6, '0'))
    return negative ? -integer : integer
  }
  const interval = (lower: string, upper: string, required = false) => {
    if (!valid(lower, upper)) return
    if (has(lower) !== has(upper) || (required && !has(lower))) {
      add([lower, upper], required ? '此模式必须填写完整上下限，请补齐下限和上限；若不使用固定区间，请切换控制模式。'
        : '上下限需要成对填写；请补齐另一项，或同时清空这两个字段。')
    } else if (has(lower) && scaled(lower) > scaled(upper)) {
      add([lower, upper], '下限不能高于上限，请调整这两个字段。')
    }
  }
  for (const [group, title, buckets] of [
    ['allocation', '顶层配置区间', ['equity', 'bond', 'gold', ...(candidate.schema_version === 4 ? [] : ['investment_cash'])]],
    ['equity', '股票子类区间', ['sp500', 'nasdaq100', 'china_low_vol_dividend']],
  ] as const) {
    const lowers = buckets.map(bucket => `${group}.${bucket}.lower`)
    const uppers = buckets.map(bucket => `${group}.${bucket}.upper`)
    for (let i = 0; i < lowers.length; i++) interval(lowers[i]!, uppers[i]!, true)
    if (valid(...lowers, ...uppers) && [...lowers, ...uppers].every(has)) {
      if (candidate.schema_version === 4 && group === 'allocation' &&
          [...lowers, ...uppers].reduce((sum,key)=>sum+scaled(key),0n) !== 2000000n)
        add([...lowers, ...uppers], '股票、债券和黄金的区间中点须合计100%。')
      if (lowers.reduce((sum, key) => sum + scaled(key), 0n) > 1000000n)
        add(lowers, `${title}的下限合计超过100%，无法形成完整配置；请降低本组的一项或多项下限。`)
      if (uppers.reduce((sum, key) => sum + scaled(key), 0n) < 1000000n)
        add(uppers, `${title}的上限合计不足100%，无法形成完整配置；请提高本组的一项或多项上限。`)
    }
  }
  interval('bond.duration.lower', 'bond.duration.upper')
  if (has('bond.duration.target') && has('bond.duration.lower') && has('bond.duration.upper') && valid('bond.duration.target','bond.duration.lower','bond.duration.upper')) {
    if (scaled('bond.duration.target') < scaled('bond.duration.lower') || scaled('bond.duration.target') > scaled('bond.duration.upper'))
      add(['bond.duration.target','bond.duration.lower','bond.duration.upper'],'目标久期须位于上下限范围内。')
  }
  if (candidate.schema_version >= 3) for (const group of ['curve','tenor']) {
    const keys=Object.keys(candidate.parameters).filter(key=>key.startsWith(`bond.benchmark.${group}.`))
    if (valid(...keys) && keys.every(has) && keys.reduce((sum,key)=>sum+scaled(key),0n)!==1000000n)
      add(keys,'本组权重须合计100%，不会自动归一。')
  }
  const mode = value('bond.ytm.mode')
  const fixed = ['bond.ytm.lower', 'bond.ytm.upper']
  const reference = Object.keys(candidate.parameters).filter(key => key.startsWith('bond.ytm.reference.'))
  if (mode === 'MARKET_MEDIAN') add(['bond.ytm.mode'], '旧版YTM控制模式已停用，请选择加权基准、固定区间或禁用。')
  if (reference.some(has)) add(reference.filter(has), '旧参考参数已停用，请清除后保存。')
  interval(fixed[0]!, fixed[1]!, mode === 'FIXED_RANGE')
  interval('bond.ytm.reference.maturity_lower', 'bond.ytm.reference.maturity_upper')
  if (valid('bond.ytm.mode')) {
    const inactive = mode === null || mode === 'DISABLED'
      ? [...fixed, ...reference, 'bond.ytm.lower_tolerance', 'bond.ytm.upper_tolerance']
      : mode === 'WEIGHTED_BENCHMARK' ? [...fixed, ...reference] : reference
    const conflicts = inactive.filter(has)
    if (conflicts.length) add(['bond.ytm.mode', ...conflicts], mode === 'WEIGHTED_BENCHMARK'
      ? '加权基准使用当前策略权重，请清空旧固定上下限和旧参考参数；容忍值可保持未设置。'
      : mode === 'FIXED_RANGE' ? '固定区间模式不使用旧参考参数，请清除这些参数。'
        : 'YTM未配置或已禁用，请清空YTM上下限、容忍值和参考样本字段，或选择需要的控制模式。')
  }
  for (const scope of ['equity_market', 'gold_market', 'abc_quote', 'manual_holdings', 'cash', 'qdii_nav']) {
    const prefix = `freshness.${scope}`, basis = value(`${prefix}.basis`)
    if (!valid(`${prefix}.basis`)) continue
    if (basis === 'DISCLOSURE_CADENCE' && has(`${prefix}.max_age`))
      add([`${prefix}.max_age`], '披露周期口径不能填写固定日数，请清空最大数据年龄。')
    if (basis !== 'DISCLOSURE_CADENCE' && !has(`${prefix}.max_age`))
      add([`${prefix}.max_age`], '交易日或自然日口径需要填写最大数据年龄（天）。')
    if (basis === 'CALENDAR_DAYS' && has(`${prefix}.calendar`))
      add([`${prefix}.calendar`], '自然日口径不使用交易日历，请清空交易日历版本，或选择交易日口径。')
  }
  if (candidate.schema_version === 4) {
    for (const keys of [['asymmetric.strategic_share','asymmetric.tactical_share'],
      ['bond.barbell.short_share','bond.barbell.med_share','bond.barbell.long_share']]) {
      if (valid(...keys) && keys.every(has) && keys.reduce((sum,key)=>sum+scaled(key),0n) !== 1000000n)
        add(keys,'本组份额须合计100%。')
    }
    const tiers = ['survival.tier1_cash_months', 'survival.tier2_total_months']
    if (Number(value(tiers[0]!)) > Number(value(tiers[1]!))) add(tiers,'现金月数不能超过累计保障月数。')
    if (value('asymmetric.tactical_derivatives_enabled')) add(['asymmetric.tactical_derivatives_enabled'],'第二阶段开放前须关闭衍生品。')
  } else if (valid('rebalance.interval_months', 'rebalance.months')) {
    const every = value('rebalance.interval_months') as number
    const months = [...value('rebalance.months') as number[]].sort((a, b) => a - b)
    if (12 % every) add(['rebalance.interval_months'], '再平衡间隔须能整除12，请选择1、2、3、4、6或12个月。')
    else if (months.length !== 12 / every || months.some((month, index) => (months[(index + 1) % months.length]! - month + 12) % 12 !== every % 12))
      add(['rebalance.months'], '再平衡月份的数量和间隔需与再平衡间隔一致，例如每6个月可填写4,10。')
  }
  if ((candidate.goal.age_reference_age === null) !== (candidate.goal.age_reference_date === null))
    add(['goal.age_reference_age', 'goal.age_reference_date'], '年龄基准与年龄基准日期需要成对填写，或同时清空。')
  return errors
}
