<script setup lang="ts">
import { privacyMode } from '../theme/privacy'
import { ref } from 'vue'
import { api } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import { downloadLedger } from './export'

const props = defineProps<{ client: ReadTransport }>()
const scope = ref('all')
const busy = ref(false), failed = ref(false), message = ref('')
async function save(format: 'JSON' | 'CSV') {
  if (busy.value) return
  const session = api.state.sessionEpoch
  busy.value = true
  failed.value = false
  message.value = '正在导出…'
  try {
    const bundle = await props.client.request('/api/v1/export/' + (scope.value==='all' ? '' : '?scope='+scope.value))
    if (api.state.sessionEpoch !== session) throw new Error()
    downloadLedger(bundle, format, scope.value)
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
  <div class="ledger-export bento-card" :aria-busy="busy">
    <strong v-if="privacyMode" role="status">隐私模式仅隐藏页面金额，导出文件仍包含真实金额。</strong>
    <label for="ledger-scope">导出范围</label>
    <select id="ledger-scope" v-model="scope" aria-label="导出范围" :disabled="busy" @change="message=''">
      <option value="all">全部账本</option><option value="cashflow">现金与流水</option>
      <option value="holdings">持仓</option><option value="settlements">结算</option>
      <option value="dca_deductions">定投扣款明细</option>
      <option value="snapshots">快照与报告</option>
    </select>
    <button type="button" :disabled="busy" @click="save('JSON')">导出 JSON</button>
    <button type="button" :disabled="busy" @click="save('CSV')">导出 CSV</button>
    <small v-if="message" :role="failed ? 'alert' : 'status'" :class="{ 'error-message': failed }">{{ message }}</small>
  </div>
</template>

<style scoped>
.ledger-export { min-width:0; flex:1 0 100%; padding:12px; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
strong { flex-basis:100%; padding:10px; border:1px solid var(--pam-warning-border); border-radius:var(--pam-control-radius); color:var(--pam-warning); background:var(--pam-warning-soft); }
label { color:var(--pam-muted); font-size:13px; }
button { min-height:40px; border-radius:var(--pam-pill-radius); border-color:var(--pam-border-soft); background:var(--pam-accent-soft); color:var(--pam-link); }
select { min-width:0; min-height:40px; padding:6px 10px; background:var(--pam-input-bg); color:inherit; border:1px solid var(--pam-border); border-radius:var(--pam-control-radius); }
@media (max-width:799px) {
  .ledger-export { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }
  .ledger-export > :not(button) { grid-column:1/-1; }
  select { width:100%; font-size:16px; }
  button,select { min-height:44px; }
}
</style>
