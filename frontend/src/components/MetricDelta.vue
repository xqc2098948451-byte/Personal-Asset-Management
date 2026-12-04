<script setup lang="ts">
import { computed } from 'vue'
import { deviationTone } from '../features/read/format'
import { reportMoney } from '../features/history/presentation'

const props = defineProps<{ value?: string | null; date?: string; label?: string }>()
const tone = computed(() => deviationTone(props.value))
</script>

<template>
  <span v-if="value != null" class="metric-delta" :class="tone" :title="'较上一估值日 ' + (date ?? '')">
    <span class="visually-hidden">较上一估值日 </span>{{ label ? label + ' ' : '' }}{{ tone === 'positive' ? '+' : '' }}{{ reportMoney(value) }} 元
  </span>
</template>

<style scoped>
.metric-delta { padding: 1px 4px; border-radius: 4px; color: var(--pam-muted); background: var(--pam-inset); font: 500 12px/1.4 var(--pam-font); }
.metric-delta.positive { color: var(--pam-success); background: var(--pam-success-soft); }
.metric-delta.negative { color: var(--pam-danger); background: var(--pam-danger-soft); }
</style>
