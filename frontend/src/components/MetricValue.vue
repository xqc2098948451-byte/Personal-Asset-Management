<script setup lang="ts">
import type { MetricDTO } from '../api/types'
import DataStatusBadge from './DataStatusBadge.vue'
import { label as unitLabel, percent, reason } from '../features/read/format'
import type { DisplayReference, ProvenanceDTO } from '../api/types'
defineProps<{ metric: MetricDTO; label?: string; compact?: boolean; decimals?: number }>()
function source(value: ProvenanceDTO | DisplayReference): ProvenanceDTO {
  return 'reference' in value ? value : { source_kind: value.entity_type === 'market_source' ? '官方市场资料' : '已发布数据引用', reference: value }
}
</script>

<template>
  <div class="metric-value">
    <span v-if="label" class="metric-label">{{ label }}</span>
    <p><strong data-metric-value>{{ metric.value === null ? '—' : ['fraction', 'DECIMAL_RATE'].includes(metric.unit) ? percent(metric.value, decimals) : metric.value }}</strong> <span>{{ unitLabel(metric.unit) }}</span></p>
    <p v-if="metric.value === null" class="status-explanation">无法可靠评估：{{ reason(metric.not_evaluated_reason) }}</p>
    <DataStatusBadge :status="metric.data_status" :as-of-date="metric.as_of_date" :hide-unavailable="compact" />
    <details v-if="!compact"><summary>数据依据</summary><p v-if="metric.not_evaluated_reason">技术原因：{{ metric.not_evaluated_reason }}</p><ul v-if="metric.provenance.length"><li v-for="(item, index) in metric.provenance.map(source)" :key="index">{{ item.source_kind }} · {{ item.reference.entity_type }} · {{ item.reference.entity_type === 'market_source' ? '市场来源' : item.reference.id }} · 版本 {{ item.reference.version ?? '未提供' }}</li></ul><p v-else>暂无来源记录</p></details>
  </div>
</template>
