<script setup lang="ts">
import { ref } from 'vue'
import { metric, readEnvelope, type Metric } from '../read/contracts'
import { day, integer, nullable, oneOf, record, shape } from '../read/decode'
import { percent } from '../read/format'
import { useResource, type ReadTransport } from '../read/resource'

const props = defineProps<{ client: ReadTransport; runId: string }>()
const windows = ['1M', '3M', '6M', '1Y', 'YTD', 'ALL'] as const
const period = ref<typeof windows[number]>('ALL')
const decode = shape({
  window: oneOf(...windows), convention: oneOf('EOD_EXTERNAL_FLOW'),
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
  <section class="bento-card performance" aria-label="真实绩效" :aria-busy="busy">
    <header>
      <h2>真实绩效</h2>
      <select v-model="period" aria-label="绩效区间">
        <option v-for="item in windows" :key="item" :value="item">{{ item }}</option>
      </select>
      <small v-if="data?.window === period && data.start_date && !error">{{ data.start_date }} 至 {{ data.end_date }}</small>
    </header>
    <p v-if="error" role="alert">绩效读取失败 <button type="button" @click="refresh()">重试</button></p>
    <p v-else-if="busy" role="status">正在读取绩效…</p>
    <template v-else-if="data?.window === period">
      <dl>
        <div><dt>时间加权收益率（TWR）</dt><dd>{{ display(data.twr) }}</dd></div>
        <div><dt>年化资金加权收益率（MWR）</dt><dd>{{ display(data.annualized_mwr) }}</dd></div>
        <div><dt>最大回撤</dt><dd>{{ display(data.max_drawdown) }}</dd></div>
        <div v-if="data.max_drawdown.value !== null"><dt>最大回撤恢复情况</dt>
          <dd v-if="data.recovery_date">{{ data.recovery_date }} 恢复，用时 {{ data.duration_days }} 天</dd>
          <dd v-else-if="data.trough_date">尚未恢复，已 {{ data.unrecovered_days }} 天</dd>
          <dd v-else>区间内无回撤</dd>
        </div>
      </dl>
      <small><template v-if="data.peak_date">峰值 {{ data.peak_date }}，谷底 {{ data.trough_date }}。 </template>按日末调整工资、其他收入和支出，回撤按 TWR 曲线计算。</small>
    </template>
  </section>
</template>

<style scoped>
.performance { display: grid; gap: 12px; }
header { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
h2, dl, dd, p { margin: 0; }
h2 { font-size: 1rem; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 185px), 1fr)); gap: 12px; }
dt, small { font-size: .8rem; color: var(--pam-muted, inherit); }
dd { margin-top: 4px; font-weight: 600; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
</style>
