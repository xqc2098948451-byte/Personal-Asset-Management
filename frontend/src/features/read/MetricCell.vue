<script setup lang="ts">
import { computed } from 'vue'
import type { MetricDTO } from '../../api/types'
import { amount, reason } from './format'
const props = defineProps<{ metric: MetricDTO | null; date?: boolean; compact?: boolean; decimals?: number; signed?: boolean }>()
const sign = computed(() => Math.sign(Number(props.metric?.value ?? 0)))
</script>
<template><span v-if="metric" :class="{ 'signed-metric': signed, positive: signed && sign === 1, negative: signed && sign === -1 }">{{ amount(metric.value, metric.unit, decimals ?? 2) }}<small v-if="metric.value === null">{{ reason(metric.not_evaluated_reason) }}</small></span><span v-else :class="{ 'signed-metric': signed }">未提供</span></template>
<style scoped>
.signed-metric { color: var(--pam-ink); }
.signed-metric.positive { color: var(--pam-success); }
.signed-metric.negative { color: var(--pam-danger); }
</style>
