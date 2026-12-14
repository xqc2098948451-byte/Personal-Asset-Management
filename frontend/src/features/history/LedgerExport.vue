<script setup lang="ts">
import { ref } from 'vue'
import { api } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import { downloadLedger } from './export'

const props = defineProps<{ client: ReadTransport }>()
const busy = ref(false), failed = ref(false), message = ref('')
async function save(format: 'JSON' | 'CSV') {
  if (busy.value) return
  const session = api.state.sessionEpoch
  busy.value = true
  failed.value = false
  message.value = '正在导出…'
  try {
    const bundle = await props.client.request('/api/v1/export/')
    if (api.state.sessionEpoch !== session) throw new Error()
    downloadLedger(bundle, format)
    message.value = format + ' 下载已发起'
  } catch {
    failed.value = true
    message.value = '导出失败，请检查登录状态后重试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="ledger-export" :aria-busy="busy">
    <button type="button" :disabled="busy" @click="save('JSON')">导出 JSON</button>
    <button type="button" :disabled="busy" @click="save('CSV')">导出 CSV</button>
    <small :role="failed ? 'alert' : 'status'" :class="{ 'error-message': failed }">{{ message }}</small>
  </div>
</template>

<style scoped>
.ledger-export { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
</style>
