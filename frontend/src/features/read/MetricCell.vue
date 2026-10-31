<script setup lang="ts">
import type { MetricDTO } from '../../api/types'
import { amount, reason } from './format'
defineProps<{ metric: MetricDTO | null; date?: boolean; compact?: boolean; decimals?: number }>()
</script>
<template><span v-if="metric">{{ amount(metric.value, metric.unit, decimals) }}<small v-if="metric.value === null">{{ reason(metric.not_evaluated_reason) }}</small><small v-if="date">{{ metric.as_of_date ?? '日期未提供' }}</small><details v-if="!compact && metric.not_evaluated_reason"><summary>技术依据</summary>{{ metric.not_evaluated_reason }}</details></span><span v-else>未提供</span></template>
