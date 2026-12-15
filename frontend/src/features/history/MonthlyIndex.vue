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
    <table role="table"><thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">报告期</th><th scope="col" role="columnheader">业务日期</th><th scope="col" role="columnheader">总资产（元）</th><th scope="col" role="columnheader">完整性</th><th scope="col" role="columnheader">操作</th></tr></thead>
      <tbody role="rowgroup"><tr role="row" v-for="item in items" :key="item.artifact_id">
        <th scope="row" role="rowheader">{{ item.period?.slice(0,4) }} 年 {{ Number(item.period?.slice(5)) }} 月</th>
        <td role="cell"><span class="mobile-label" aria-hidden="true" data-label="业务日期"></span>{{ (item.summary ? item.summary.valuation_date : summaries.value.value?.[item.artifact_id]?.date) ?? '—' }}</td><td role="cell"><span class="mobile-label" aria-hidden="true" data-label="总资产（元）"></span>{{ reportMoney(item.summary ? item.summary.personal_total : summaries.value.value?.[item.artifact_id]?.total) }}</td>
        <td role="cell" class="archive-integrity"><span class="archive-status" :data-integrity="item.integrity_status" :class="{ complete: item.integrity_status === 'VALID' && item.coverage_status === 'COMPLETE' }">{{ item.integrity_status !== 'VALID' ? '原件异常' : item.coverage_status === 'COMPLETE' ? '完整' : '部分覆盖' }}</span></td>
        <td role="cell" class="archive-action"><button type="button" :data-artifact="item.artifact_id" :disabled="disabled" @click="$emit('select',item)">查看报告</button></td>
      </tr></tbody>
    </table>
  </div>
  <p v-if="failed" role="status">部分原件摘要读取失败。 <button type="button" :disabled="summaries.busy.value" @click="summaries.refresh">重试读取</button></p>
</template>

<style scoped>
.monthly-index { min-width: 0; border-radius: var(--pam-control-radius); }
.monthly-index table { min-width: 0; margin: 0; }
.monthly-index :is(th, td) { padding: 11px 8px; vertical-align: middle; }
.monthly-index thead th { border-top: 0; background: var(--pam-glass-inset); }
.monthly-index tbody th { color: var(--pam-ink); }
.monthly-index tbody tr:last-child > * { border-bottom: 0; }
.monthly-index tr > :nth-child(3), .monthly-index tr > :last-child { text-align: right; }
button { background: var(--pam-accent-soft); border-color: var(--pam-border-soft); border-radius: var(--pam-pill-radius); color: var(--pam-link); white-space: nowrap; }
.archive-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border: 1px solid var(--pam-warning-border);
  border-radius: var(--pam-pill-radius);
  background: var(--pam-warning-soft);
  color: var(--pam-warning);
  font-size: 11px;
}
.archive-status.complete { color: var(--pam-success); background: var(--pam-success-soft); border-color: var(--pam-success-border); }
.archive-status[data-integrity="INVALID"] { color: var(--pam-danger); background: var(--pam-danger-soft); border-color: var(--pam-danger-border); }
.archive-status::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.mobile-label { display: none; }
@media (max-width: 650px) {
  table { display: block; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  tbody { display: grid; gap: 8px; }
  .monthly-index tbody tr { background: var(--pam-glass-inset); box-shadow: var(--pam-glass-rim); display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 5px 10px; padding: 10px 12px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); }
  .monthly-index tbody tr > * { min-width: 0; padding: 0; border: 0; text-align: left; }
  .monthly-index tbody th { grid-area: 1 / 1; align-self: center; font-size: 14px; }
  .archive-integrity { grid-area: 1 / 2; justify-self: end; }
  .archive-action { grid-column: 1 / -1; justify-self: end; }
  .mobile-label { display: block; color: var(--pam-muted); }
  .mobile-label::before { content: attr(data-label); }
  button { min-height: 44px; }
}
</style>
