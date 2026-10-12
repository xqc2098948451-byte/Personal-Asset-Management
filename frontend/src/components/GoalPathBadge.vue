<script setup lang="ts">
import { computed } from 'vue'
import type { GoalPathStatus } from '../api/types'
const props = defineProps<{ status: GoalPathStatus; reason?: string }>()
const labels: Record<GoalPathStatus, string> = { AHEAD: '领先于假设路径', ON_TRACK: '符合假设路径',
  BEHIND: '落后于假设路径', NOT_EVALUATED: '目标路径无法评估' }
const label = computed(() => labels[props.status] ?? '状态不可用')
</script>

<template>
  <span class="goal-path"><span role="status" class="status-badge" :data-state="status" :aria-label="`目标路径：${label}`">目标 · {{ label }}</span><span v-if="reason"> · {{ reason }}</span></span>
</template>
