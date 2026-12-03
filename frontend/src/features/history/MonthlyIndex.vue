<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../../api/client'
import { useResource, type ReadTransport } from '../read/resource'
import { readDetail, type HistoryItem } from './contracts'
import { historyMetric, reportMoney } from './presentation'

const props = defineProps<{ items: HistoryItem[]; transport: ReadTransport; disabled: boolean }>()
defineEmits<{ select: [item: HistoryItem] }>()
const legacyItems = computed(() => props.items.filter(item => item.integrity_status === 'VALID' && !item.summary))
const key = computed(() => 'history:monthly-list:' + legacyItems.value.map(row => row.artifact_id + ':' + row.original_hash).join(','))
const summaries = useResource(async () => {
  const items = legacyItems.value, epoch = api.state.sessionEpoch
  const result: Record<string, { date: string | null; total: string | null; failed: boolean }> = {}
  for (let i = 0; i < items.length && epoch === api.state.sessionEpoch; i += 3) {
    await Promise.all(items.slice(i,i+3).map(async item => {
      try {
        const raw = await props.transport.request('/api/v1/history/snapshots/' + item.artifact_id + '/?mode=ORIGINAL')
        const detail = readDetail(raw, item, 'ORIGINAL', 0)
        const snapshot = detail.integrity_status === 'VALID' && detail.effective && 'period' in detail.effective ? detail.effective : null
        result[item.artifact_id] = { date: snapshot?.publication?.valuation_date ?? null, total: historyMetric(snapshot,'allocation.personal_total'), failed: !snapshot }
      } catch { result[item.artifact_id] = { date: null, total: null, failed: true } }
    }))
  }
  return result
}, { key: () => key.value, transport: props.transport })
const failed = computed(() => Object.values(summaries.value.value ?? {}).some(row => row.failed))
</script>
<template>
  <div class="monthly-index" aria-label="月度报告列表" tabindex="0">
    <table><thead><tr><th>报告期</th><th>业务日期</th><th>总资产（元）</th><th>完整性</th><th>操作</th></tr></thead>
      <tbody><tr v-for="item in items" :key="item.artifact_id">
        <th scope="row">{{ item.period?.slice(0,4) }} 年 {{ Number(item.period?.slice(5)) }} 月</th>
        <td>{{ (item.summary ? item.summary.valuation_date : summaries.value.value?.[item.artifact_id]?.date) ?? '—' }}</td><td>{{ reportMoney(item.summary ? item.summary.personal_total : summaries.value.value?.[item.artifact_id]?.total) }}</td>
        <td><span class="archive-status" :class="{ complete: item.integrity_status === 'VALID' && item.coverage_status === 'COMPLETE' }">{{ item.integrity_status !== 'VALID' ? '原件异常' : item.coverage_status === 'COMPLETE' ? '完整' : '部分覆盖' }}</span></td>
        <td><button type="button" :data-artifact="item.artifact_id" :disabled="disabled" @click="$emit('select',item)">查看报告</button></td>
      </tr></tbody>
    </table>
  </div>
  <p v-if="failed" role="status">部分原件摘要读取失败。 <button type="button" :disabled="summaries.busy.value" @click="summaries.refresh">重试读取</button></p>
</template>

<style scoped>
.monthly-index { overflow:auto; }
.monthly-index table { min-width:470px; width:100%; margin:0;border-collapse:collapse;font-size:14px; }
.monthly-index th,.monthly-index td { padding:10px 0; border:0; background:transparent; text-align:left; font-variant-numeric:tabular-nums; }
.monthly-index thead th { font-size:12px; }
.monthly-index tbody tr { border-top:1px solid #dedfd8; }
.monthly-index tr>:nth-child(3),.monthly-index tr>:last-child { text-align:right; }
.monthly-index tr>:nth-child(4) { padding-left:18px; }
button { border:0; background:transparent; padding:0; color:var(--pam-link); }
.archive-status { display:inline-flex;align-items:center;gap:6px;font-size:12px;color:#765c35; }
.archive-status.complete { color:#455e50; }
.archive-status::before { content:'';width:6px;height:6px;border-radius:50%;background:currentColor; }
</style>
