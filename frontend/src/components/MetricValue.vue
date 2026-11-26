<script setup lang="ts">
import { computed } from 'vue'
import type { MetricDTO } from '../api/types'
import { fixedDecimal, label as unitLabel, percent, reason } from '../features/read/format'
const props = defineProps<{ metric: MetricDTO; label?: string; compact?: boolean; decimals?: number; signed?: boolean }>()
const displayValue = computed(() => {
  const { value, unit } = props.metric
  if (value === null) return '—'
  if (['fraction', 'DECIMAL_RATE'].includes(unit)) return percent(value, props.decimals ?? 2)
  if (['fund_units', 'NAV_PER_FUND_UNIT'].includes(unit)) return value
  return fixedDecimal(value, props.decimals ?? 2)
})
const tone = computed(() => {
  if (!props.signed) return undefined
  const value = Number(displayValue.value)
  return value > 0 ? 'signed-positive' : value < 0 ? 'signed-negative' : 'signed-neutral'
})
</script>

<template>
  <div class="metric-value">
    <span v-if="label" class="metric-label">{{ label }}</span>
    <p><strong data-metric-value :class="tone">{{ displayValue }}</strong> <span>{{ unitLabel(metric.unit) }}</span></p>
    <p v-if="metric.value === null" class="status-explanation">无法可靠评估：{{ reason(metric.not_evaluated_reason) }}</p>
  </div>
</template>

<style scoped>
.metric-value strong.signed-positive { color: var(--pam-success); }
.metric-value strong.signed-negative { color: var(--pam-danger); }
.metric-value strong.signed-neutral { color: var(--pam-ink); }
</style>
