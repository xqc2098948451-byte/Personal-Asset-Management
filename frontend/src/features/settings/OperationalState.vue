<script setup lang="ts">
import { label } from '../read/format'
import { operationalReason } from './format'
defineProps<{ status: string; reason?: string | null }>()
</script>
<template><span class="operational-state"><span role="status" class="status-badge" :data-state="status">{{ status === 'QUEUED' ? '排队中' : label(status) }}</span><small v-if="reason">{{ operationalReason(reason) }}</small><details v-if="reason"><summary>技术依据</summary>{{ reason }}</details></span></template>
<style scoped>
.status-badge[data-state="HEALTHY"], .status-badge[data-state="SUCCEEDED"] { background: #e8f3ec; color: #34674b; }
.status-badge[data-state="PARTIAL"], .status-badge[data-state="RUNNING"], .status-badge[data-state="QUEUED"] { background: #fff5da; color: #805d1a; }
.status-badge[data-state="DEGRADED"], .status-badge[data-state="FAILED"] { background: #fbe7e9; color: #a52c3a; }
.status-badge[data-state="SKIPPED"] { background: #eeedf9; color: #635985; }
small { display: block; margin-top: 5px; overflow-wrap: anywhere; }
</style>
