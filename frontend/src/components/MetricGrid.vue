<script setup lang="ts">
import type { MetricDTO } from '../api/types'
import MetricValue from './MetricValue.vue'

defineProps<{ items: readonly { label: string; metric: MetricDTO; signed?: boolean; decimals?: number;
  delta?: string | null; deltaDate?: string }[] }>()
</script>

<template>
  <div class="metric-grid four asset-kpis">
    <MetricValue v-for="item in items" :key="item.label" class="bento-card" compact v-bind="item" />
  </div>
</template>
