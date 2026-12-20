<script setup lang="ts">
import { computed, ref } from 'vue'
import { sameRun, type Envelope } from '../read/contracts'
import { useResource, type ReadTransport } from '../read/resource'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { cashAmount, checkNames, filters, readReconciliation, transitGroups } from './reconciliation'

const props = defineProps<{ transport: ReadTransport; cash: Envelope<unknown> }>()
const selection = ref({ filter: 'all', offset: 0 })
const path = computed(() => '/api/v1/cash/reconciliation/?filter=' + selection.value.filter + '&limit=20&offset=' + selection.value.offset)
const page = useResource(async () => {
  const result = readReconciliation(await props.transport.request(path.value))
  sameRun(props.cash, result)
  return result
}, { key: () => props.cash.run_id + path.value, transport: props.transport, freshForMs: 0 })
defineExpose({ refresh: page.refresh })
const data = computed(() => page.value.value?.data)
const paging = computed(() => page.value.value?.page)
const status = { PASS: '通过', FAIL: '失败', UNKNOWN: '待核验', NOT_APPLICABLE: '不适用' }
const metrics = computed(() => {
  const bridge = data.value?.cash_bridge
  return { 总账余额: bridge?.ledger_balance_minor, 绑定扣款净额: bridge?.bound_deduction_net_minor,
    校对已吸收: bridge?.balance_check_absorbed_minor, 可用余额: bridge?.available_minor,
    剩余固定支出: data.value?.cash_budget?.remaining_fixed_minor, 剩余定投预算: data.value?.dca_budget?.remaining_minor }
})
</script>

<template>
  <section class="bento-card asset-card reconciliation">
    <h2>资金对账 <small>估值日 {{ cash.valuation_date }} · 单位元</small></h2>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="data && paging">
      <p v-if="data.reason || data.state !== 'READY'" class="read-error">账本待核验 · {{ data.reason || data.state }}</p>
      <dl><div v-for="(amount, name) in metrics" :key="name"><dt>{{ name }}</dt><dd>{{ cashAmount(amount) }}</dd></div></dl>
      <h3>核验结果</h3>
      <ul><li v-for="(check, name) in data.checks" :key="name" :class="{ warning: check.status === 'FAIL' }">
        {{ checkNames[name] ?? name }} · {{ status[check.status] }} <small v-if="check.reason">{{ check.reason }}</small>
      </li></ul>
      <h3>在途资金 <small>三类来源可能重叠，分列不汇总</small></h3>
      <dl><div v-for="group in transitGroups(data.in_transit)" :key="group.title">
        <dt>{{ group.title }}</dt>
        <dd v-if="!group.items?.length">{{ group.items ? '暂无' : '待核验' }}</dd>
        <dd v-for="(item, index) in group.items" :key="index">{{ item.label }} · {{ cashAmount(item.amount) }}</dd>
      </div></dl>
      <header><h3>现金流水</h3>
        <select aria-label="流水分类" :value="selection.filter" @change="selection = { filter: ($event.target as HTMLSelectElement).value, offset: 0 }">
          <option v-for="(label, key) in filters" :key="key" :value="key">{{ label }}</option>
        </select>
      </header>
      <div class="table-scroll" tabindex="0" role="region" aria-label="现金流水">
        <table><thead><tr><th>日期 / 分类</th><th>摘要</th><th>金额</th><th>变动前</th><th>变动</th><th>变动后</th></tr></thead>
          <tbody><tr v-for="row in data.events" :key="row.id">
            <th>{{ row.as_of_date }}<small>{{ filters[row.category] }}{{ row.classification_basis === 'LABEL' ? '（按标签）' : '' }}</small></th>
            <td>{{ row.label || row.kind }}</td><td data-label="金额">{{ cashAmount(row.amount_minor) }}</td>
            <td data-label="变动前">{{ row.balance_before_minor === null ? '—' : cashAmount(row.balance_before_minor) }}</td>
            <td data-label="变动">{{ row.delta_minor === null ? '—' : cashAmount(row.delta_minor) }}</td><td data-label="变动后">{{ cashAmount(row.balance_after_minor) }}</td>
          </tr></tbody>
        </table>
      </div>
      <footer>共 {{ paging.count }} 笔
        <button type="button" :disabled="!paging.offset" @click="selection.offset = Math.max(0, paging.offset - paging.limit)">上一页</button>
        <button type="button" :disabled="paging.offset + paging.limit >= paging.count" @click="selection.offset = paging.offset + paging.limit">下一页</button>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.reconciliation { min-width: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
h2, h3 { margin: 12px 0; }
small, dt { color: var(--pam-muted); font-size: 12px; font-weight: 400; }
dl, ul { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr)); gap: 8px; padding: 0; list-style: none; }
dl div { padding: 12px; background: var(--pam-paper); border: 1px solid var(--pam-border-soft); border-radius: var(--pam-radius); }
dd { margin: 4px 0 0; font-weight: 600; }
.warning { color: var(--pam-warning); }
table { width: 100%; min-width: 610px; }
th small { display: block; }
td, th { text-align: right; padding: 8px; }
th:first-child, td:first-of-type { text-align: left; }
header, footer { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
footer { justify-content: flex-end; margin-top: 12px; }
button, select { padding: 8px 12px; color: var(--pam-link); background: var(--pam-paper); border: 1px solid var(--pam-border-soft); border-radius: var(--pam-radius); }
button:disabled { opacity: .5; }
@media (max-width: 650px) {
  .reconciliation table, tbody { display: block; min-width: 0; }
  thead { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden; }
  tbody tr { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); margin-bottom: 7px; padding: 7px; border: 1px solid var(--pam-border-soft); background: var(--pam-paper); border-radius: var(--pam-radius); }
  tbody th { font-weight: 600; }
  tbody :is(th, td) { padding: 4px; font-size: 12.5px; white-space: normal; text-align: left; }
  td[data-label]::before { content: attr(data-label); display: block; color: var(--pam-muted); font-size: 12px; }
}
</style>
