<script setup lang="ts">
import type { MetricDTO } from '../../api/types'
import { amount, reason } from './format'
defineProps<{ metric: MetricDTO | null; date?: boolean; compact?: boolean; decimals?: number }>()
</script>
<template><span v-if="metric">{{ amount(metric.value, metric.unit, decimals ?? 2) }}<small v-if="metric.value === null">{{ reason(metric.not_evaluated_reason) }}</small></span><span v-else>未提供</span></template>
