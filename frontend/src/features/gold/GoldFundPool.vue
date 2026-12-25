<script lang="ts">
import { useResource, type ReadTransport } from '../read/resource'
import { decodeGoldPool } from './pool'

export function useGoldPool(transport: ReadTransport, kind: () => 'quarter' | 'annual') {
  return useResource(async () => {
    const requested = kind()
    const pool = decodeGoldPool(await transport.request(`/api/v1/gold/fund-pool/?kind=${requested}`))
    if (pool.selected_kind !== requested) throw new Error('Wrong gold report kind')
    return pool
  }, { key: () => `gold:pool:${kind()}`, transport })
}
</script>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { poolNav } from '../read/pool-nav'
import { api } from '../../api/client'
import FundPoolRows from '../read/FundPoolRows.vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import PurchaseFilters from '../read/PurchaseFilters.vue'
import { usePurchaseMonitor } from '../read/purchase-monitor'
import { matchesPurchase } from '../equity/pool'
import { deviationTone, fixedDecimal } from '../read/format'
import { goldReason, selectRows } from './pool'
import type { GoldPool, Sort } from './pool'
const props = withDefaults(defineProps<{ transport?: ReadTransport; active?: boolean }>(), { active: true })
const emit = defineEmits<{ metadata: [pool: GoldPool | null] }>()
const kind = ref<'quarter' | 'annual'>('quarter'), group = ref('all')
const purchaseChannel = ref('ALL')
const purchaseStatus = ref('ALL')
const notices = usePurchaseMonitor(props.transport ?? api, 'gold', () => props.active)
const query = ref('')
function resetFilters() {
  query.value = ''
  purchaseStatus.value = purchaseChannel.value = 'ALL'
  group.value = 'all'
  sortByFee.value = false
  direction.value = -1
  reportMode.value = 'absolute'
  page.value = 1
}
const sortByFee = ref(false), direction = ref<1 | -1>(-1), page = ref(1)
const reportMode = ref<'absolute' | 'signed'>('absolute')
const comparisonKey = computed(() => group.value === 'all' ? 'common' : 'report')
const sort = computed<Sort>(() => sortByFee.value ? 'fee' : comparisonKey.value)
const sortDirection = computed(() => direction.value === 1 ? 'ASC' : 'DESC')
const absoluteDeviation = computed(() => sort.value === 'report' && reportMode.value === 'absolute')
watch(comparisonKey, key => {
  reportMode.value = 'absolute'
  if (!sortByFee.value) direction.value = key === 'common' ? -1 : 1
})
const resource = useGoldPool(props.transport ?? api, () => kind.value)
const data = computed(() => resource.value.value)
const current = computed(() => data.value?.selected_kind === kind.value ? data.value : null)
watch(data, value => emit('metadata', value), { immediate: true })
watch([query, kind, group, sort, direction, reportMode, purchaseStatus, purchaseChannel], () => { page.value = 1 })
const filtered = computed(() => selectRows(current.value?.rows ?? [], {
  group: group.value, sort: sort.value, direction: direction.value, reportMode: reportMode.value,
}).filter(row => matchesPurchase(notices.get(row.code), purchaseStatus.value, purchaseChannel.value) &&
  [row.code, row.name, row.manager].some(value => value?.toLowerCase().includes(query.value.trim().toLowerCase()))))
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 10)))
watch(pages, count => { page.value = Math.min(page.value, count) })
const tableRows = computed(() => filtered.value.slice((page.value - 1) * 10, page.value * 10).map(row => {
  const comparison = row.comparison[comparisonKey.value]
  const nameDetails = [`${row.share_class === 'BASE' ? '未分级' : row.share_class + '类'} / 人民币`]
  if (row.identity_reason) nameDetails.push(goldReason(row.identity_reason))
  return {
    code: row.code,
    name: row.name,
    ...poolNav(row.nav?.unit_nav, row, null, goldReason),
    navDate: row.nav?.as_of_date,
    nameDetails,
    manager: row.manager ?? '管理公司待采集',
    fee: number(row.fees?.comprehensive_rate ?? null, '%'),
    feeDetail: goldReason(row.fee_reason),
    comparison: deviationText(comparison.deviation_pp),
    comparisonTone: deviationTone(comparison.deviation_pp),
    comparisonDetails: [
      comparison.reason ? goldReason(comparison.reason) : undefined,
      comparisonKey.value === 'report' && row.comparison.report.benchmark_changed ? '期间基准变更' : undefined,
    ],
    purchase: notices.get(row.code).cell,
  }
}))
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
  <section class="bento-card asset-card gold-fund-pool">
    <h2 class="visually-hidden">黄金基金池</h2>
    <p class="fund-pool-benchmark">{{ comparisonKey === 'report' ? '跟踪基准 · 各基金定期报告披露的业绩比较基准' : '共同基准 · 上海黄金交易所 Au99.99' }}</p>
    <div class="gold-filters" role="group" aria-label="基金池筛选">
      <div role="group" aria-label="黄金基金分类" class="gold-groups pam-chips"><button class="pam-chip" type="button" :aria-pressed="group === 'all'" @click="group = 'all'">全部</button><button class="pam-chip" v-for="g in data?.groups ?? []" :key="g.key" type="button" :aria-pressed="group === g.key" @click="group = g.key">{{ g.name }}</button></div>
      <label class="gold-report-period"><select v-model="kind" aria-label="黄金报告期"><option value="quarter">{{ periodLabel('quarter') }}</option><option value="annual">{{ periodLabel('annual') }}</option></select></label>
      <PurchaseFilters v-model:status="purchaseStatus" v-model:channel="purchaseChannel" />
      <label>搜索黄金基金<input v-model="query" type="search" placeholder="名称、代码或管理公司" /></label>
      <label>排序字段<select v-model="sortByFee" aria-label="黄金排序字段">
        <option :value="false">{{ comparisonKey === 'report' ? '报告基准偏差' : 'Au99.99 相对收益' }}</option>
        <option :value="true">综合费率</option>
      </select></label>
      <label v-if="comparisonKey === 'report' && !sortByFee">偏差口径<select v-model="reportMode">
        <option value="absolute">绝对偏差</option><option value="signed">带符号偏差</option>
      </select></label>
      <button type="button" aria-label="切换黄金排序方向" @click="direction = direction === 1 ? -1 : 1">{{ direction === 1 ? '升序 ↑' : '降序 ↓' }}</button>
      <button type="button" @click="resetFilters">重置全部筛选与排序</button>
    </div>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!current" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <div v-if="notices.state.error.value" class="read-actions read-note"><span>申购公告暂时无法读取。</span><button type="button" @click="notices.refresh">重试申购公告</button></div>
    <FundPoolRows v-if="current" variant="gold" :rows="tableRows" :fee-sort="sortByFee ? sortDirection : 'DEFAULT'"
      :absolute-direction="sortDirection" :comparison-sort="sortByFee ? 'DEFAULT' : absoluteDeviation ? 'ABS' : sortDirection"
      :comparison-label="comparisonKey === 'report' ? '报告基准偏差' : 'Au99.99相对收益'"
      empty-text="没有符合条件的基金。" @sort="order">
      <template #pagination>
        <div class="gold-pager">
          <span v-if="selected">{{ selected.period }} · {{ selected.start }} 至 {{ selected.end }}</span>
          <span v-else>暂无已取得的完整{{ kind === 'quarter' ? '季度' : '年度' }}报告</span>
          <span role="status">筛选结果 {{ filtered.length }} / {{ current.rows.length }} 份额</span>
          <span>每页10条 · {{ absoluteDeviation ? '偏差绝对值' : sortByFee ? '数值' : '带符号数值' }}{{ direction === 1 ? '升序' : '降序' }} · 缺失最后</span>
          <div>
            <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
            <span>第 {{ page }} / {{ pages }} 页</span>
            <button type="button" :disabled="page >= pages" @click="page++">下一页</button>
          </div>
        </div>
      </template>
    </FundPoolRows>
  </section>
</template>
<style scoped>
.gold-filters { display: flex; align-items: end; flex-wrap: wrap; gap: 16px; margin: 20px 0; }
.gold-filters label { display: grid; gap: 6px; font-size: .875rem; color: var(--pam-muted); }
.gold-filters select { max-width: 310px; }
.gold-groups { display: flex; gap: 6px; flex-wrap: wrap; }
.gold-groups [aria-pressed=true] { background: var(--pam-ink); color: var(--pam-surface); border-color: var(--pam-ink); }
.gold-pager { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin: 18px 0; font-size: .8rem; color: var(--pam-muted); }
.gold-pager > div { display: flex; gap: 12px; align-items: center; }
@media (max-width: 640px) {
  .gold-filters label, .gold-filters select { width: 100%; max-width: 100%; }
  .gold-pager > div { width: 100%; justify-content: space-between; }
}
.gold-fund-pool .gold-filters > .gold-report-period { width: min(100%, 210px); }
.gold-report-period select { width: 100%; white-space: nowrap; }
</style>
