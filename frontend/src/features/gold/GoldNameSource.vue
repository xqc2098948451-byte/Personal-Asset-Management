<script setup lang="ts">
import { useGoldIdentity } from './names'
defineProps<{ code: string | null | undefined }>()
const identity = useGoldIdentity()
</script>
<template><small v-if="identity(code)"><a v-if="identity(code)?.source" :href="identity(code)?.source?.url" :title="identity(code)?.source?.observed_at" target="_blank" rel="noopener noreferrer">当前名称资料 · {{ identity(code)?.source?.observed_at.slice(0, 10) }} UTC</a><span v-else>目录名称，当前资料待采集</span></small></template>
