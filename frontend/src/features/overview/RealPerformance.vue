<script setup lang="ts">
import ChartPanel from '../../components/ChartPanel.vue'
import { maskMoney } from '../theme/privacy'
import { computed, ref } from 'vue'
import { performancePeriods, type PerformancePeriod } from './trend'
import { metric, readEnvelope, type Metric } from '../read/contracts'
import { decimal, day, list, text, bool, integer, nullable, oneOf, record, shape } from '../read/decode'
import { percent } from '../read/format'
import { useResource, type ReadTransport } from '../read/resource'

const props = defineProps<{
  client: ReadTransport
  runId: string
  period?: PerformancePeriod
  hidePeriodControls?: boolean
}>()
const emit = defineEmits<{ 'update:period': [PerformancePeriod] }>()
const windows = ['1M', '3M', '6M', '1Y', 'YTD', 'ALL'] as const
const internalPeriod = ref<PerformancePeriod>('ALL')
const period = computed({
  get: () => props.period ?? internalPeriod.value,
  set: (value: PerformancePeriod) => {
    internalPeriod.value = value
    emit('update:period', value)
  },
})
const decode = shape({
  curve: v => v == null ? [] : list(shape({ date: day, twr: decimal }))(v),
  benchmarks: v => v == null ? [] : list(shape({ name: text, currency: text, price_only: bool,
    curve: list(shape({ date: day, rate: decimal })) }))(v),
  basis: v => v == null ? null : oneOf('PERSONAL_TOTAL')(v),
  observation_count: v => v == null ? null : integer(v), max_gap_days: v => v == null ? null : integer(v),
  unattributed_cash_change: v => v == null ? null : decimal(v),
  window: oneOf(...windows), convention: oneOf('EOD_EXTERNAL_FLOW'),
  twr_is_approximated: v => v == null ? false : bool(v),
  start_date: nullable(day), end_date: nullable(day), twr: metric, annualized_mwr: metric,
  max_drawdown: metric, peak_date: nullable(day), trough_date: nullable(day),
  recovery_date: nullable(day), duration_days: nullable(integer), unrecovered_days: nullable(integer),
})
const { value: data, busy, error, refresh } = useResource(async () => {
  const selected = period.value
  const body = record(await props.client.request('/api/v1/performance/?window=' + selected))
  const result = body.run_id === null && body.schema_version === 'asset-read-v1'
    ? decode(body.data) : readEnvelope(body, 'asset-read-v1', decode).data
  if (result.window !== selected || (body.run_id !== null && body.run_id !== props.runId)) throw new Error()
  return result
}, { key: () => 'performance:' + props.runId + ':' + period.value, transport: props.client })

const benchmarks = computed(() => {
  const result = data.value
  if (!result) return []
  const dates = new Set(result.curve.map(point => point.date))
  return result.benchmarks.map(row => {
    const start = row.curve[0]?.date, end = row.curve.at(-1)?.date
    const aligned = row.curve.length >= 2 && start === result.start_date && end === result.end_date &&
      row.curve.every((point,i) => dates.has(point.date) && (!i || point.date > row.curve[i-1]!.date))
    return { ...row, start, end, aligned }
  })
})
const chart = computed(() => {
  const result = data.value
  if (!result || result.curve.length < 2 || result.twr.state !== 'EVALUATED') return null
  const dates = result.curve.map(p => p.date)
  const values = result.curve.map(p => percent(p.twr, 6))
  const series: { name: string; values: (string | null)[] }[] = [{ name: '累计 TWR', values }]
  const bases: string[] = []
  for (const row of benchmarks.value) {
    const points = new Map(row.curve.map(p => [p.date, percent(p.rate, 6)]))
    const overlap = dates.filter(d => points.has(d))
    if (!row.aligned || !row.price_only || overlap.length < 2 || overlap.length !== points.size) continue
    bases.push(row.name + '（' + row.currency + '）从 ' + overlap[0] + ' 起算，至 ' + overlap.at(-1))
    series.push({ name: row.name, values: dates.map(d => points.get(d) ?? null) })
  }
  for (const [name, date] of [['回撤峰值', result.peak_date], ['回撤谷底', result.trough_date]] as const) {
    if (date && result.trough_date) series.push({ name, values: dates.map((d, i) => d === date ? values[i]! : null) })
  }
  return { title: '累计收益率', provenance: [], strategy_version_ref: null, unit: '%', dates, series, description: '按估值日展示，缺失日期不补值。',
    basis: bases.length ? bases.join('；') + '。价格指数不含分红，未折算汇率。' : '' }
})
const reasons: Record<string, string> = {
  INSUFFICIENT_POINTS: '至少需要两个估值日', INVALID_DATE_SPAN: '估值跨度不足一天',
  NON_POSITIVE_BASE: '期初资产非正', MISSING_VALUATION: '缺少估值',
  NEGATIVE_ADJUSTED_VALUE: '扣除净流入后资产为负', MULTIPLE_ROOTS: '年化收益率有多个解',
  NO_CONVERGENCE: '未找到可靠的年化收益率',
}
function display(item: Metric) {
  if (item.state === 'EVALUATED' && item.value !== null) return percent(item.value, 2) + '%'
  return reasons[item.not_evaluated_reason ?? ''] ?? '暂无法计算'
}
</script>

<template>
  <section class="performance" aria-label="真实绩效" :aria-busy="busy">
    <div v-if="!props.hidePeriodControls" class="trend-periods" role="group" aria-label="绩效区间">
      <button v-for="item in performancePeriods" :key="item.value" type="button" :aria-pressed="period === item.value" @click="period = item.value">{{ item.label }}</button>
    </div>
    <p v-if="error" role="alert">绩效读取失败 <button type="button" @click="refresh()">重试</button></p>
    <p v-else-if="busy" role="status">正在读取绩效…</p>
    <template v-else-if="data?.window === period">
      <small v-if="data.start_date && data.end_date">个人总资产 · {{ data.start_date }} 至 {{ data.end_date }}</small>
      <div class="basis">
        <small v-if="data.twr_is_approximated && data.twr.state === 'EVALUATED'">含缺日估值近似</small>
        <small>组合 · 人民币 CNY</small><small>累计 TWR</small><small>年化 MWR · ACT/365</small>
      </div>
      <small v-for="row in benchmarks" :key="row.name">
        {{ row.name }}（{{ row.currency }}）从 {{ row.start ?? '—' }} 起算，至 {{ row.end ?? '—' }} ·
        {{ row.aligned ? '起止日对齐' : '日期未对齐，不叠加' }} · {{ row.currency === 'CNY' ? '同币种' : '币种不同，仅作走势参考' }}
        {{ row.price_only ? ' · 价格指数不含分红' : ' · 非价格指数，不叠加' }}
      </small>
      <small v-if="benchmarks.length">未折算汇率。币种或区间不同，不能直接比较收益率。</small>
      <ChartPanel v-if="chart" compact :chart="chart" collapsed-table height="auto" />
      <small v-if="!data.benchmarks.length || (chart && !chart.basis)">本区间暂无可比指数</small>
      <dl>
        <div><dt>时间加权收益率（TWR）</dt><dd>{{ display(data.twr) }}</dd></div>
        <div><dt>年化资金加权收益率（MWR）<small v-if="data.start_date && data.end_date && Date.parse(data.end_date) - Date.parse(data.start_date) < 365 * 86400000" class="tag">短期年化</small></dt><dd>{{ display(data.annualized_mwr) }}</dd></div>
        <div><dt>最大回撤</dt><dd>{{ display(data.max_drawdown) }}</dd></div>
        <div v-if="data.max_drawdown.value !== null"><dt>最大回撤恢复情况</dt>
          <dd v-if="data.recovery_date">{{ data.recovery_date }} 恢复，用时 {{ data.duration_days }} 天</dd>
          <dd v-else-if="data.trough_date">尚未恢复，已 {{ data.unrecovered_days }} 天</dd>
          <dd v-else>区间内无回撤</dd>
        </div>
      </dl>
      <small>期初基数非正时不计算 TWR。短于一年的 MWR 会放大短期波动，不代表全年实际收益。</small>
      <small v-if="data.unattributed_cash_change === null || /[1-9]/.test(data.unattributed_cash_change)">
        未归因现金变动 {{ data.unattributed_cash_change === null ? '缺少校对依据' : maskMoney(data.unattributed_cash_change) + ' 元' }}。余额校对和负债变化可能影响收益率。
      </small>
      <details>
        <summary>计算口径</summary>
        <p>连续多日缺少估值且期间有外部现金流时，TWR 在下一次有估值的日期近似衔接。</p>
        <p>{{ data.observation_count ?? '—' }} 个估值日 · 最大间隔 {{ data.max_gap_days ?? '—' }} 天</p>
        <p>按日末调整工资、其他收入和支出，回撤按 TWR 曲线计算。</p>
        <p v-if="data.peak_date">峰值 {{ data.peak_date }}，谷底 {{ data.trough_date ?? '—' }}</p>

      </details>
    </template>
  </section>
</template>

<style scoped>
.basis { display:flex; flex-wrap:wrap; gap:6px; }
.basis small { color:var(--pam-link); background:var(--pam-accent-soft); border-radius:var(--pam-pill-radius); padding:3px 8px; }
.performance { overflow-wrap:anywhere; display: grid; grid-template-columns:minmax(0,1fr); gap: 8px; }
.performance :deep(.chart-panel) { min-width:0; padding:0; border:0; box-shadow:none; }
.performance :deep(.chart-canvas) { height: 220px; }
@media (max-width: 650px) { .performance :deep(.chart-canvas) { height: 190px; } }
.performance { container-type: inline-size; }
.trend-periods { width: fit-content; }
@container (max-width: 350px) {
  .performance .trend-periods { display: grid; width: 100%; grid-template-columns: repeat(3, 1fr); border-radius: var(--pam-radius); }
}
.tag { background: var(--pam-inset); padding: 2px 5px; border-radius: var(--pam-control-radius); white-space: nowrap; }
details { color: var(--pam-muted); font-size: 12px; }
summary { cursor: pointer; color: var(--pam-link); }
dl, dd, p { margin: 0; }

dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 125px), 1fr)); gap: 8px; }
dt, small { font-size: .8rem; color: var(--pam-muted, inherit); }
dd { margin-top: 4px; font-weight: 600; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
</style>
