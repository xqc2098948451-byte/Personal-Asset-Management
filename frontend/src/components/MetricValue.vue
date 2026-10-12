<script setup lang="ts">
import type { MetricDTO } from '../api/types'
import DataStatusBadge from './DataStatusBadge.vue'
defineProps<{ metric: MetricDTO; label?: string }>()
</script>

<template>
  <div class="metric-value">
    <span v-if="label" class="metric-label">{{ label }}</span>
    <p><strong data-metric-value>{{ metric.value === null ? '—' : metric.value }}</strong> <span>{{ metric.unit }}</span></p>
    <p v-if="metric.value === null" class="status-explanation">无法可靠评估：{{ metric.not_evaluated_reason ?? '原因未提供' }}</p>
    <DataStatusBadge :status="metric.data_status" :as-of-date="metric.as_of_date" />
    <details><summary>数据依据</summary><ul v-if="metric.provenance.length"><li v-for="source in metric.provenance" :key="`${source.reference.entity_type}:${source.reference.id}:${source.reference.version}`">{{ source.source_kind }} · {{ source.reference.entity_type }} · {{ source.reference.id }} · 版本 {{ source.reference.version ?? '未提供' }}</li></ul><p v-else>暂无来源记录</p></details>
  </div>
</template>
