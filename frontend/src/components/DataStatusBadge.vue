<script setup lang="ts">
import { computed } from 'vue'
import type { DataStatus } from '../api/types'
const props = defineProps<{ status: DataStatus | null; asOfDate?: string | null; reason?: string; hideUnavailable?: boolean }>()
const labels: Record<DataStatus, string> = { FRESH: '数据有效', STALE: '数据陈旧', MISSING: '数据缺失', CONFLICT: '数据冲突' }
const label = computed(() => props.status === null ? '字段状态未提供' : labels[props.status] ?? '状态不可用')
</script>

<template>
  <span class="data-status"><span v-if="!hideUnavailable || status !== null" role="status" class="status-badge" :data-state="status" :aria-label="`数据状态：${label}`">数据 · {{ label }}</span>
    <span v-if="asOfDate" class="data-date">数据日期 {{ asOfDate }}</span>
    <span v-else-if="status === 'STALE'" class="data-date">数据日期未知</span>
    <span v-if="reason"> · {{ reason }}</span>
  </span>
</template>
