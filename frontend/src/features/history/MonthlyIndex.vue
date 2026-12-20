<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../../api/client'
import { useResource, type ReadTransport } from '../read/resource'
import { readDetail, type HistoryItem } from './contracts'
import { historyMetric, reportMoney } from './presentation'

const props = defineProps<{ items: HistoryItem[]; active?: string; transport: ReadTransport; disabled: boolean }>()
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
    <table role="table"><thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">报告期</th><th scope="col" role="columnheader">业务日期</th><th scope="col" role="columnheader">总资产（元）</th><th scope="col" role="columnheader">完整性</th></tr></thead>
      <tbody role="rowgroup"><tr role="row" v-for="item in items" :key="item.artifact_id" :class="{ selected: active === item.artifact_id }">
        <th scope="row" role="rowheader">
          <button type="button" :aria-current="active === item.artifact_id ? 'true' : undefined" :data-artifact="item.artifact_id" :disabled="disabled" @click="$emit('select', item)">{{ item.period?.slice(0,4) }} 年 {{ Number(item.period?.slice(5)) }} 月</button>
        </th>
        <td role="cell"><span class="mobile-label" aria-hidden="true" data-label="业务日期"></span>{{ (item.summary ? item.summary.valuation_date : summaries.value.value?.[item.artifact_id]?.date) ?? '—' }}</td><td role="cell"><span class="mobile-label" aria-hidden="true" data-label="总资产（元）"></span>{{ reportMoney(item.summary ? item.summary.personal_total : summaries.value.value?.[item.artifact_id]?.total) }}</td>
        <td role="cell" class="archive-integrity"><span class="archive-status" :data-integrity="item.integrity_status" :class="{ complete: item.integrity_status === 'VALID' && item.coverage_status === 'COMPLETE' }">{{ item.integrity_status !== 'VALID' ? '原件异常' : item.coverage_status === 'COMPLETE' ? '完整' : '部分覆盖' }}</span></td>
      </tr></tbody>
    </table>
  </div>
  <p v-if="failed" role="status">部分原件摘要读取失败。 <button type="button" :disabled="summaries.busy.value" @click="summaries.refresh">重试读取</button></p>
</template>

<style scoped>
.monthly-index { max-height: 245px; overflow: auto; }
table { width: 100%; margin: 0; min-width: 0; font-size: 12.5px; font-variant-numeric: tabular-nums; }
.monthly-index :is(th,td) { padding: 4px 8px; vertical-align: middle; }
.monthly-index thead th { background: var(--pam-surface); color: var(--pam-muted); border: 0; }
tbody tr { position: relative; }
tbody tr.selected, tbody tr:hover { background: var(--pam-accent-soft); }
tbody button { padding: 4px 0; border: 0; background: transparent; color: var(--pam-ink); font-weight: 650; }
tbody button::after { content: ''; position: absolute; inset: 0; }
.archive-status { color: var(--pam-warning); font-size: 11px; }
.archive-status.complete { color: var(--pam-success); }
.archive-status[data-integrity=INVALID] { color: var(--pam-danger); }
.mobile-label { display: none; }
@media(max-width:650px) {
  table, tbody { display: block; }
  thead { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden; }
  .monthly-index tbody tr { display: grid; grid-template-columns: auto minmax(0,1fr); align-items: center; border-bottom: 1px solid var(--pam-border-soft); padding: 4px 6px; }
  .monthly-index tbody :is(td,th) { border: 0; padding: 0; font-size: 11px; overflow-wrap: anywhere; }
  .archive-integrity { grid-area: 1/2; justify-self: end; }
  .monthly-index tbody td:nth-child(3) { text-align: end; }
  td:nth-child(3) .mobile-label { display: inline; color: var(--pam-muted); }
  .mobile-label::before { content: attr(data-label); }
}
</style>
