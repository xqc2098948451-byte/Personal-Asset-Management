<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { checkComparison, checkFields, checkReasons, checkSchedule } from '../settings/fund-checks'
import { bool, day, decimal, list, nullable, oneOf, record, shape, text } from '../read/decode'
import type { Decoded } from '../read/decode'
import type { ConfirmationPreview, InTransit, ManualTransport } from './types'

const props = defineProps<{ transport: ManualTransport; holdingId: string; asOf: string; navDate?: string; generation: number; reload: number;
  preview?: ConfirmationPreview | null; saved?: string }>()
const emit = defineEmits<{ basis: [value: string | null, transit?: InTransit]; use: [units: string, market: string, profit: string, nav: string | null] }>()
const expected = shape({ units: nullable(decimal), total_cost: nullable(decimal), market_value: nullable(decimal),
  unrealized_pl: nullable(decimal), unrealized_return: nullable(decimal) })
const wire = shape({ holding_id: text, as_of_date: day, nav_date: nullable(day), mode: oneOf('HISTORICAL','CURRENT'),
  basis_hash: text, baseline_date: nullable(day), baseline_revision_id: nullable(text),
  day_nav: nullable(shape({ value: decimal })), plan: nullable(shape({ amount: shape({ value: decimal }), effective_date: day,
    active: bool })), in_transit: record,
  prediction: shape({ expected, reasons: list(text), applications: list(shape({ date: day, amount: decimal, confirmation: checkSchedule })) }),
  records: list(shape({ id: text, as_of_date: day, checked_at: text, comparison: checkComparison,
    reported: nullable(shape({ nav_date: nullable(day) })) })) })
const data = ref<Decoded<typeof wire> | null>(null)
const error = ref(false), retry = ref(0)
const fields = checkFields.filter(field => field.key !== 'unrealized_return')
const shown = computed(() => props.preview?.fund_check?.comparison ?? data.value?.records.find(row => (row.reported?.nav_date ?? null) === (props.navDate || null))?.comparison)
watch(() => [props.holdingId, props.asOf, props.navDate, props.generation, props.reload, props.saved, retry.value], async (_, __, cleanup) => {
  let active = true
  cleanup(() => { active = false })
  data.value = null; error.value = false; emit('basis', null)
  if (!props.asOf) return
  const params = new URLSearchParams({ as_of: props.asOf })
  if (props.navDate) params.set('nav_date', props.navDate)
  try {
    const reply = await props.transport.request<{ data: unknown }>(`/api/v1/holdings/${props.holdingId}/fund-check/?${params}`)
    const item = wire(reply.data)
    if (item.holding_id !== props.holdingId || item.as_of_date !== props.asOf || item.nav_date !== (props.navDate || null)
        || !/^[0-9a-f]{64}$/.test(item.basis_hash) || item.records.some(row => row.as_of_date !== props.asOf)) throw new Error()
    if (!active) return
    data.value = item; emit('basis', item.basis_hash, item.in_transit as InTransit)
  } catch { if (active) error.value = true }
}, { immediate: true })
function useRecord(row: Decoded<typeof wire>['records'][number]) {
  const c = row.comparison
  if (c.units.reported !== null && c.market_value.reported !== null && c.unrealized_pl.reported !== null && row.reported) {
    emit('use', c.units.reported, c.market_value.reported, c.unrealized_pl.reported, row.reported.nav_date)
  }
}
</script>
<template>
  <section class="manual-fund-check" aria-label="所选日期校对">
    <p v-if="error" role="alert">所选日期的校对资料读取失败。 <button type="button" @click="retry++">重新读取</button></p>
    <p v-else-if="!data" role="status">正在读取所选日期。</p>
    <template v-else>
      <h3>{{ asOf }} · {{ data.mode === 'HISTORICAL' ? '历史校对' : '持仓校对' }}</h3>
      <p v-if="data.mode === 'HISTORICAL'">保存本日校对证据，当前持仓继续使用较新的确认。</p>
      <p>模拟基线 {{ data.baseline_date ?? '未知' }} · 当日单位净值 {{ data.day_nav?.value ?? '未知' }}</p>
      <p v-if="data.plan">当日计划 {{ data.plan.amount.value }} 元 · {{ data.plan.effective_date }} 生效 · {{ data.plan.active ? '启用' : '停用' }}</p>
      <div class="check-table calibration-ledger"><table><thead><tr><th>指标</th><th>模拟值</th><th>实际值</th><th>差额（实际 − 模拟）</th></tr></thead>
        <tbody><tr class="kv-row" v-for="field in fields" :key="field.key"><th scope="row">{{ field.title }}（{{ field.unit === 'CNY' ? '元' : '份' }}）</th>
          <td>{{ shown ? shown[field.key].expected ?? '未知' : data.prediction.expected[field.key] ?? '未知' }}</td>
          <td>{{ shown?.[field.key].reported ?? '未知' }}</td><td>{{ shown?.[field.key].difference ?? '未知' }}</td></tr></tbody>
      </table></div>
      <p v-for="reason in data.prediction.reasons" :key="reason">{{ checkReasons[reason] ?? '计算依据尚不完整' }}</p>
      <details v-if="data.prediction.applications.length"><summary>模拟申购明细（{{ data.prediction.applications.length }}）</summary>
        <ul><li v-for="a in data.prediction.applications" :key="a.date">{{ a.date }} · {{ a.amount }} 元 · 预计确认 {{ a.confirmation.expected_confirmation_date ?? '未知' }}</li></ul></details>
      <details v-if="data.records.length"><summary>当日校对记录（{{ data.records.length }}）</summary>
        <article v-for="r in data.records" :key="r.id"><strong>{{ r.checked_at }}</strong>
          <p v-for="f in fields" :key="f.key">{{ f.title }} · 模拟 {{ r.comparison[f.key].expected ?? '未知' }} · 实际 {{ r.comparison[f.key].reported ?? '未知' }} · 差额 {{ r.comparison[f.key].difference ?? '未知' }}</p>
          <button v-if="r.reported && !saved" type="button" @click="useRecord(r)">采用此次实际值</button></article>
      </details>
    </template>
  </section>
</template>
<style scoped>
.manual-fund-check { border-top: 1px solid var(--pam-border); margin-top: 16px; padding-top: 8px; }
.check-table { overflow-x: auto; }
.check-table table { width: 100%; min-width: 0; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
.check-table th, .check-table td { border-bottom: 1px solid var(--pam-border); padding: 8px 5px; text-align: right; overflow-wrap: anywhere; }
.check-table thead th { white-space: normal; }
.check-table th:first-child { text-align: left; }
</style>
