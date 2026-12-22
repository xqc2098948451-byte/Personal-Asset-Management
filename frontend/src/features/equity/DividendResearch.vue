<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { poolNav } from '../read/pool-nav'
import { api } from '../../api/client'
import FundPoolRows from '../read/FundPoolRows.vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import PurchaseFilters from '../read/PurchaseFilters.vue'
import { usePurchaseMonitor } from '../read/purchase-monitor'
import { useResource, type ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { deviationTone, fixedDecimal } from '../read/format'
import { percent } from '../fund-returns/sort'
import { sortPoolByFee, type FeeOrder } from './fee-sort'
import { dividendCatalog } from '../read/public-catalog'
import { navReason } from './dividend-research'
import { decodeDividendReturns, type DividendBenchmarkMode } from './dividend-returns'
import { feeDeviationNote, periodLabel, type ReturnKind } from './pool-presentation'
import { matchesPurchase } from './pool'

const props = withDefaults(defineProps<{ transport?: ReadTransport; kind?: ReturnKind; active?: boolean; selected?: boolean }>(), { active: true, selected: true })
const emit = defineEmits<{ 'update:kind': [value: ReturnKind] }>()
const client = props.transport ?? api
const catalog = dividendCatalog(client)
const page = useResource(catalog.load, { key: 'equity:dividend-research', transport: client,
  freshForMs: 120_000, restorePublic: catalog.restorePublic })
const selectedGroup = ref('ALL'), selectedIndex = ref('ALL'), offset = ref(0), pageSize = 10
const purchaseChannel = ref('ALL')
const purchaseStatus = ref('ALL')
const notices = usePurchaseMonitor(client, 'equity', () => props.active)
const feeOrder = ref<FeeOrder>('DEFAULT'), comparisonOrder = ref<FeeOrder>('DEFAULT')
const returnKind = ref<ReturnKind>(props.kind ?? 'quarter')
const tracksIndex = computed(() => selectedIndex.value !== 'ALL')
const benchmarkMode = computed<DividendBenchmarkMode>(() => tracksIndex.value ? 'TRACKED_TOTAL_RETURN' : 'COMMON_TOTAL_RETURN')
const comparisonLabel = computed(() => tracksIndex.value ? '跟踪偏差' : '相对收益')
const returns = useResource(async () => {
  const kind = returnKind.value, mode = benchmarkMode.value
  const data = decodeDividendReturns(await client.request(`/api/v1/equity/dividend-returns/?kind=${kind}&mode=${mode}`), mode)
  if (data.bounds.kind !== (kind === 'quarter' ? 'QUARTERLY' : 'ANNUAL')) throw new Error('INVALID_RESPONSE')
  return { kind, data }
}, { key: () => `dividend:comparison:${returnKind.value}:${benchmarkMode.value}`, transport: client })
const currentReturns = computed(() => {
  const current = returns.value.value
  return current?.kind === returnKind.value && current.data.benchmark_policy === benchmarkMode.value ? current.data : null
})
const returnRows = computed(() => new Map((currentReturns.value?.rows ?? []).map(row => [row.share_code, row])))
const methods = computed(() => Object.fromEntries((page.value.value?.methods ?? []).map(m => [m.index_code, m])))
const rows = computed(() => (page.value.value?.records ?? []).flatMap(parent => parent.shares.map(share => ({
  ...share, share_code: share.code, index_code: parent.index_code, manager_name: parent.manager_name,
}))))
const indexes = computed(() => (page.value.value?.methods ?? []).filter(method => selectedGroup.value === 'ALL' || method.rule_group === selectedGroup.value))
const groups = computed(() => [...new Set((page.value.value?.methods ?? []).map(m => m.rule_group))])
const filtered = computed(() => rows.value.filter(row => (selectedGroup.value === 'ALL' || methods.value[row.index_code]?.rule_group === selectedGroup.value)
  && (selectedIndex.value === 'ALL' || row.index_code === selectedIndex.value)
  && matchesPurchase(notices.get(row.share_code), purchaseStatus.value, purchaseChannel.value)))
const sorted = computed(() => {
  if (comparisonOrder.value === 'DEFAULT') {
    const rates = Object.fromEntries(filtered.value.map(row => [row.share_code, row.fee?.comprehensive_rate ?? null]))
    return sortPoolByFee(filtered.value, rates, feeOrder.value)
  }
  const data = returnRows.value
  const direction = comparisonOrder.value === 'ASC' ? 1 : -1
  return [...filtered.value].sort((left, right) => {
    const a = data.get(left.share_code)?.deviation_pp, b = data.get(right.share_code)?.deviation_pp
    if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1
    return (Number(a) - Number(b)) * direction
  })
})
const tableRows = computed(() => sorted.value.slice(offset.value, offset.value + pageSize).map(row => {
  const comparison = returnRows.value.get(row.share_code)
  return {
    code: row.share_code,
    name: row.share_name,
    ...poolNav(row.live_nav?.unit_nav, row, row.live_nav, navReason),
    navDate: row.live_nav?.as_of_date,
    manager: row.manager_name ?? '未提供',
    fee: row.fee?.comprehensive_rate == null
      ? feeLabel(row.fee_reason ?? row.fee?.reason ?? null) : `${fixedDecimal(row.fee.comprehensive_rate, 2)} %`,
    comparison: returnText(comparison),
    comparisonTone: comparison?.reason ? undefined : deviationTone(comparison?.deviation_pp),
    purchase: notices.get(row.share_code).cell,
  }
}))
watch([() => props.selected, () => props.kind], ([selected, kind]) => { if (selected && kind) returnKind.value = kind })
watch(returnKind, kind => { emit('update:kind', kind) })
watch(selectedGroup, () => { if (!indexes.value.some(method => method.index_code === selectedIndex.value)) selectedIndex.value = 'ALL' })
watch(benchmarkMode, () => { comparisonOrder.value = 'DEFAULT' })
watch([selectedGroup, selectedIndex, feeOrder, comparisonOrder, returnKind, purchaseStatus, purchaseChannel], () => { offset.value = 0 })
watch([filtered, sorted], ([, members]) => { if (offset.value >= members.length) offset.value = 0 })
useAutoRefresh(() => Promise.all([page.refresh(), returns.refresh(), notices.refresh()]), () => !props.active || page.busy.value || returns.busy.value || notices.state.busy.value, 60_000,
  () => !!(page.error.value || returns.error.value || notices.state.error.value))
function toggleSort(column: 'fee' | 'comparison') {
  const selected = column === 'fee' ? feeOrder : comparisonOrder
  const next = selected.value === 'ASC' ? 'DESC' : 'ASC'
  feeOrder.value = comparisonOrder.value = 'DEFAULT'
  selected.value = next
}
const returnReasonLabels: Record<string, string> = {
  OFFICIAL_REPORT_NOT_COLLECTED: '报告待核验',
  REPORT_PERIOD_NOT_COVERED: '报告未覆盖完整期间',
  REPORT_TABLE_LAYOUT_UNSUPPORTED: '报告版式待解析',
  TOTAL_RETURN_HISTORY_NOT_COLLECTED: '全收益指数待核验',
  BENCHMARK_HISTORY_PENDING: '全收益指数待核验',
  TOTAL_RETURN_MAPPING_UNVERIFIED: '指数口径待核验',
  BENCHMARK_IDENTITY_PENDING: '指数口径待核验',
  BENCHMARK_CURRENCY_PENDING: '指数币种待核验',
}
function returnText(row: ReturnType<typeof decodeDividendReturns>['rows'][number] | undefined) {
  if (row?.reason) return returnReasonLabels[row.reason] ?? '待核验'
  return percent(row?.deviation_pp ?? null, true)
}
const feeReasonLabels: Record<string, string> = {
  EID_COMPREHENSIVE_NOT_MEASURED: '官方暂无测算',
  EID_COMPREHENSIVE_NOT_DISCLOSED: '已归档概要未列费率',
  EID_COMPREHENSIVE_VALUE_AMBIGUOUS: '费率待核验',
  FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED: '概要解析失败',
  FUND_RETURN_DIVIDEND_FEE_AMBIGUOUS: '概要结果冲突',
  FUND_RETURN_DIVIDEND_FEE_GROUP_INCOMPLETE: '部分概要待取得',
  FUND_RETURN_DIVIDEND_FEE_FETCH_FAILED: '概要下载失败',
  FUND_RETURN_DIVIDEND_FEE_PUBLISH_FAILED: '费率入库失败',
  LATEST_SUMMARY_CHECK_FAILED: '概要检查失败',
}
function feeLabel(reason: string | null) {
  return reason ? feeReasonLabels[reason] ?? '费率待核验' : '待采集'
}
</script>
<template>
  <div>
    <p class="fund-pool-benchmark" :title="feeDeviationNote">{{ tracksIndex ? '跟踪偏差以所选指数的人民币全收益为基准' : '共同基准 · 中证红利全收益（H00922）' }}</p>
    <div class="fund-pool-filters" role="group" aria-label="基金池筛选">
      <label><select v-model="returnKind" aria-label="基金池偏差数据"><option value="quarter">最近完整季度</option><option value="year">最近完整年度</option></select></label>
      <label><select v-model="selectedIndex" aria-label="红利跟踪指数"><option value="ALL">全部跟踪指数</option><option v-for="index in indexes" :key="index.index_code" :value="index.index_code">{{ index.index_code }} {{ index.index_name }}</option></select></label>
      <label><select v-model="selectedGroup" aria-label="红利编制规则组"><option value="ALL">全部保留组</option><option v-for="group in groups" :key="group" :value="group">{{ group }}</option></select></label>
      <PurchaseFilters v-model:status="purchaseStatus" v-model:channel="purchaseChannel" />
      <div class="fund-pool-filter-summary" role="status"><span>{{ periodLabel(currentReturns?.period) }}</span><small v-if="page.value.value">筛选结果 {{ filtered.length }} / {{ rows.length }} 份额</small><small v-else>{{ page.error.value ? '份额数量暂不可用' : '正在读取份额…' }}</small></div>
    </div>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!page.value.value" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <ResourceFeedback :busy="returns.busy.value" :error="returns.error.value" :has-value="!!currentReturns" :received-at="returns.receivedAt.value" @retry="returns.refresh" />
    <div v-if="notices.state.error.value" class="read-actions read-note"><span>申购公告暂时无法读取。</span><button type="button" @click="notices.refresh">重试申购公告</button></div>
    <FundPoolRows v-if="page.value.value" variant="dividend" :rows="tableRows" :fee-sort="feeOrder" :comparison-sort="comparisonOrder"
      :comparison-label="comparisonLabel" :comparison-unit="tracksIndex ? '百分点' : '百分点 · H00922'" empty-text="当前筛选下暂无份额。"
      :pagination="{ label: '红利候选分页', offset, pageSize, total: sorted.length }" @sort="toggleSort" @page="offset = $event" />
  </div>
</template>
