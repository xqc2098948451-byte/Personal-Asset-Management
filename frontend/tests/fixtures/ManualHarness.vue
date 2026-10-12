<script setup lang="ts">
import { onMounted, ref, nextTick } from 'vue'
import { api } from '../../src/api/client'
import ManualConfirmationDrawer from '../../src/features/manual/ManualConfirmationDrawer.vue'
import type { ManualModule } from '../../src/features/manual/types'
const requested = new URLSearchParams(location.search).get('module')
const module = ref<ManualModule>(['equity', 'gold', 'bond', 'cash'].includes(requested ?? '') ? requested as ManualModule : 'gold')
const open = ref(false), authenticated = ref(false), archiveId = ref<string>()
onMounted(async () => { authenticated.value = await api.checkSession() })
async function archive(id: string) { open.value = false; await nextTick(); archiveId.value = id; open.value = true }
function confirmation() { archiveId.value = undefined; open.value = true }
</script>
<template>
  <main><h1>共享人工确认 · 隔离测试夹具</h1>
    <p>仅用于共享组件的 synthetic owner/SQLite 浏览器验证。资产页独立接入留在 WU-032 至 WU-035。</p>
    <button v-if="authenticated" @click="confirmation">打开人工确认</button><p v-else>需要有效 owner 会话。</p>
    <ManualConfirmationDrawer v-model="open" :module="module" period="2026-10" as-of="2026-10-12"
      :archive-holding-id="archiveId" :transport="api" @archive-request="archive" />
  </main>
</template>
