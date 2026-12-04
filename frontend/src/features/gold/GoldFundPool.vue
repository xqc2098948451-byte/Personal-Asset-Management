<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import NavReading from '../read/NavReading.vue'
import PurchaseFilters from '../read/PurchaseFilters.vue'
import PurchaseStatusCell from '../read/PurchaseStatusCell.vue'
import { usePurchaseMonitor } from '../read/purchase-monitor'
import { matchesPurchase } from '../equity/pool'
import { useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { deviationTone, fixedDecimal } from '../read/format'
import { decodeGoldPool, goldReason, selectRows } from './pool'
import type { GoldPool, Sort } from './pool'
const props = withDefaults(defineProps<{ transport?: ReadTransport; active?: boolean }>(), { active: true })
const emit = defineEmits<{ metadata: [pool: GoldPool | null] }>()
const kind = ref<'quarter' | 'annual'>('quarter'), group = ref('all')
const purchaseStatus = ref('ALL')
const notices = usePurchaseMonitor(props.transport ?? api, 'gold', () => props.active)
const sortByFee = ref(false), direction = ref<1 | -1>(-1), page = ref(1)
const reportMode = ref<'absolute' | 'signed'>('absolute')
const comparisonKey = computed(() => group.value === 'all' ? 'common' : 'report')
const sort = computed<Sort>(() => sortByFee.value ? 'fee' : comparisonKey.value)
const sortDirection = computed(() => direction.value === 1 ? 'ascending' : 'descending')
const absoluteDeviation = computed(() => sort.value === 'report' && reportMode.value === 'absolute')
watch(comparisonKey, key => {
  reportMode.value = 'absolute'
  if (!sortByFee.value) direction.value = key === 'common' ? -1 : 1
})
const resource = useResource(async () => {
  const requested = kind.value
  const pool = decodeGoldPool(await (props.transport ?? api).request(`/api/v1/gold/fund-pool/?kind=${requested}`))
  if (pool.selected_kind !== requested) throw new Error('Wrong gold report kind')
  return pool
}, { key: () => `gold:pool:${kind.value}`, transport: props.transport ?? api })
const data = computed(() => resource.value.value)
const current = computed(() => data.value?.selected_kind === kind.value ? data.value : null)
watch(data, value => emit('metadata', value), { immediate: true })
watch([kind, group, sort, direction, reportMode, purchaseStatus], () => { page.value = 1 })
const filtered = computed(() => selectRows(current.value?.rows ?? [], {
  group: group.value, sort: sort.value, direction: direction.value, reportMode: reportMode.value,
}).filter(row => matchesPurchase(notices.get(row.code), purchaseStatus.value)))
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 10)))
watch(pages, count => { page.value = Math.min(page.value, count) })
const visible = computed(() => filtered.value.slice((page.value - 1) * 10, page.value * 10))
const selected = computed(() => current.value?.periods[kind.value])
function periodLabel(which: 'quarter' | 'annual') {
  const p = data.value?.periods[which]
  const label = p?.period.replace(/^(\d{4})Q([1-4])$/, '$1年第$2季度').replace(/^(\d{4})Y$/, '$1年度')
  return `${which === 'quarter' ? '最近季度' : '最近年度'} · ${label ?? '暂无已取得的完整报告'}`
}
function order(column: 'fee' | 'comparison') {
  const fee = column === 'fee'
  if (!fee && comparisonKey.value === 'report' && reportMode.value === 'absolute') {
    reportMode.value = 'signed'
    direction.value = 1
  } else if (sortByFee.value === fee) {
    direction.value = direction.value === 1 ? -1 : 1
  } else {
    direction.value = !fee && comparisonKey.value === 'common' ? -1 : 1
  }
  sortByFee.value = fee
}
function number(value: string | null, unit: string) { return value === null ? '—' : `${fixedDecimal(value, 2)} ${unit}` }
function deviationText(value: string | null) {
  if (value === null) return '—'
  return `${deviationTone(value) === 'positive' ? '+' : ''}${fixedDecimal(value, 2)}`
}
function refresh() { return Promise.all([resource.refresh(), notices.refresh()]) }
defineExpose({ refresh })
</script>
<template>
  <section class="common-card gold-fund-pool">
    <h2 class="visually-hidden">黄金基金池</h2>
    <p class="fund-pool-benchmark">{{ comparisonKey === 'report' ? '跟踪基准 · 各基金定期报告披露的业绩比较基准' : '共同基准 · 上海黄金交易所 Au99.99' }}</p>
    <div class="gold-filters" role="group" aria-label="基金池筛选">
      <div role="group" aria-label="黄金基金分类" class="gold-groups"><button type="button" :aria-pressed="group === 'all'" @click="group = 'all'">全部</button><button v-for="g in data?.groups ?? []" :key="g.key" type="button" :aria-pressed="group === g.key" @click="group = g.key">{{ g.name }}</button></div>
      <label class="gold-report-period"><select v-model="kind" aria-label="黄金报告期"><option value="quarter">{{ periodLabel('quarter') }}</option><option value="annual">{{ periodLabel('annual') }}</option></select></label>
      <PurchaseFilters v-model:status="purchaseStatus" />
    </div>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!current" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <div v-if="notices.state.error.value" class="read-actions read-note"><span>申购公告暂时无法读取。</span><button type="button" @click="notices.refresh">重试申购公告</button></div>
    <template v-if="current">
      <div class="table-scroll" tabindex="0" aria-label="黄金基金池明细"><table class="gold-pool-table pool-with-purchase">
        <colgroup><col style="width:28%"><col style="width:17%"><col style="width:17%"><col style="width:17%"><col style="width:21%"></colgroup>
        <thead><tr><th>基金名称 / 代码</th><th class="gold-manager">管理公司</th>
          <th class="numeric" :aria-sort="sortByFee ? sortDirection : 'none'"><button type="button" @click="order('fee')">综合费率（年化） ↕</button></th>
          <th class="numeric" :aria-sort="sortByFee ? 'none' : absoluteDeviation ? 'other' : sortDirection">
            <button type="button" @click="order('comparison')">{{ comparisonKey === 'report' ? '报告基准偏差' : 'Au99.99相对收益' }} ↕</button>
            <small>百分点</small>
          </th>
          <th class="purchase-column">当前申购状态 / 限额</th>
        </tr></thead>
        <tbody><template v-for="row in visible" :key="row.code"><tr><th scope="row">{{ row.name }}<small>{{ row.code }}</small><small v-if="row.nav?.unit_nav != null"><NavReading show-label :value="row.nav.unit_nav" :date="row.nav.as_of_date" /></small><small>{{ row.share_class === 'BASE' ? '未分级' : row.share_class + '类' }} / 人民币</small><small v-if="row.identity_reason">{{ goldReason(row.identity_reason) }}</small></th>
          <td class="gold-manager">{{ row.manager ?? '管理公司待采集' }}</td>
          <td class="numeric">{{ number(row.fees?.comprehensive_rate ?? null, '%') }}<small>{{ goldReason(row.fee_reason) }}</small></td>
          <td class="numeric" :class="deviationTone(row.comparison[comparisonKey].deviation_pp)">
            {{ deviationText(row.comparison[comparisonKey].deviation_pp) }}
            <small v-if="row.comparison[comparisonKey].reason">{{ goldReason(row.comparison[comparisonKey].reason) }}</small>
            <small v-if="comparisonKey === 'report' && row.comparison.report.benchmark_changed">期间基准变更</small>
          </td>
          <PurchaseStatusCell v-bind="notices.get(row.code).cell" />
        </tr>
        </template><tr v-if="!visible.length"><td colspan="5">没有符合条件的基金。</td></tr></tbody>
      </table></div>
      <div class="gold-pager"><span v-if="selected">{{ selected.period }} · {{ selected.start }} 至 {{ selected.end }}</span><span v-else>暂无已取得的完整{{ kind === 'quarter' ? '季度' : '年度' }}报告</span><span role="status">筛选结果 {{ filtered.length }} / {{ current.rows.length }} 份额</span><span>每页10条 · {{ absoluteDeviation ? '偏差绝对值' : sortByFee ? '数值' : '带符号数值' }}{{ direction === 1 ? '升序' : '降序' }} · 缺失最后</span><div><button type="button" :disabled="page <= 1" @click="page--">上一页</button><span>第 {{ page }} / {{ pages }} 页</span><button type="button" :disabled="page >= pages" @click="page++">下一页</button></div></div>
    </template>
  </section>
</template>
<style scoped>
.gold-pool-table .numeric small{white-space:normal;overflow-wrap:anywhere}
.gold-pool-table .positive{color:var(--pam-success)}
.gold-pool-table .negative{color:var(--pam-danger)}
.gold-filters{display:flex;align-items:end;flex-wrap:wrap;gap:16px;margin:20px 0}.gold-filters label{display:grid;gap:6px;font-size:.875rem;color:var(--pam-muted)}.gold-filters select{max-width:310px}.gold-groups{display:flex;gap:6px;flex-wrap:wrap}.gold-groups [aria-pressed=true]{background:var(--pam-ink);color:var(--pam-surface);border-color:var(--pam-ink)}.gold-pool-table{width:100%;min-width:900px;table-layout:fixed}.gold-pool-table th,.gold-pool-table td{padding:16px;vertical-align:top;overflow-wrap:anywhere}.gold-pool-table th:first-child{width:25%}.gold-pool-table small{display:block;font-size:.8rem;font-weight:400;color:var(--pam-muted);margin:5px 0}.gold-pool-table .numeric{text-align:right;font-variant-numeric:tabular-nums}.gold-pool-table thead button{padding:0;border:0;background:none;font:inherit;color:inherit;text-align:inherit}.gold-pool-table tbody th button{margin-top:8px}.gold-fee-detail{background:var(--pam-inset)}.gold-fee-detail pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;font-size:.8rem}.gold-pager{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:18px 0;font-size:.8rem;color:var(--pam-muted)}.gold-pager>div{display:flex;gap:12px;align-items:center}@media(max-width:640px){.gold-filters label,.gold-filters select{width:100%;max-width:100%}.gold-pager>div{width:100%;justify-content:space-between}}
.gold-fund-pool .gold-filters > .gold-report-period { width: min(100%, 210px); }
.gold-report-period select { width: 100%; white-space: nowrap; }
.gold-pool-table th.gold-manager { white-space: nowrap; }
.gold-pool-table td.gold-manager { text-wrap: balance; }
</style>
