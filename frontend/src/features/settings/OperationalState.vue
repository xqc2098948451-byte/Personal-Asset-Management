<script setup lang="ts">
import { label } from '../read/format'
import { operationalReason } from './format'
defineProps<{ status: string; reason?: string | null }>()
</script>
<template><span class="operational-state"><span role="status" class="badge status-badge" :data-state="status">{{ status === 'QUEUED' ? '排队中' : label(status) }}</span><small v-if="reason">{{ operationalReason(reason) }}</small><details v-if="reason"><summary>技术依据</summary>{{ reason }}</details></span></template>
<style scoped>
.status-badge { border-radius: var(--pam-pill-radius); }
.operational-state details { margin-top: 5px; }
.operational-state summary { color: var(--pam-link); }
.status-badge[data-state="HEALTHY"], .status-badge[data-state="SUCCEEDED"] { background: var(--pam-success-soft); color: var(--pam-success); border-color: var(--pam-success-border); }
.status-badge[data-state="PARTIAL"], .status-badge[data-state="SKIPPED"] { background: var(--pam-partial-soft); color: var(--pam-partial); border-color: var(--pam-partial-border); }
.status-badge[data-state="RUNNING"], .status-badge[data-state="QUEUED"] { background: var(--pam-warning-soft); color: var(--pam-warning); border-color: var(--pam-warning-border); }
.status-badge[data-state="DEGRADED"], .status-badge[data-state="FAILED"] { background: var(--pam-danger-soft); color: var(--pam-danger); border-color: var(--pam-danger-border); }
small { display: block; margin-top: 5px; overflow-wrap: anywhere; }
</style>
