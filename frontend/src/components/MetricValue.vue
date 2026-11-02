<script setup lang="ts">
import type { MetricDTO } from '../api/types'
import { fixedDecimal, label as unitLabel, percent, reason } from '../features/read/format'
defineProps<{ metric: MetricDTO; label?: string; compact?: boolean; decimals?: number }>()
</script>

<template>
  <div class="metric-value">
    <span v-if="label" class="metric-label">{{ label }}</span>
    <p><strong data-metric-value>{{ metric.value === null ? '—' : ['fraction', 'DECIMAL_RATE'].includes(metric.unit) ? percent(metric.value, decimals ?? 2) : ['fund_units', 'NAV_PER_FUND_UNIT'].includes(metric.unit) ? metric.value : fixedDecimal(metric.value, decimals ?? 2) }}</strong> <span>{{ unitLabel(metric.unit) }}</span></p>
    <p v-if="metric.value === null" class="status-explanation">无法可靠评估：{{ reason(metric.not_evaluated_reason) }}</p>
  </div>
</template>
