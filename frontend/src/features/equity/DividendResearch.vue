<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import PurchaseFilters from '../read/PurchaseFilters.vue'
import PurchaseStatusCell from '../read/PurchaseStatusCell.vue'
import { usePurchaseMonitor } from '../read/purchase-monitor'
import { useResource, type ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { sortPoolByFee, type FeeOrder } from './fee-sort'
import { decodeDividendResearch } from './dividend-research'
import { decodeDividendReturns, type DividendBenchmarkMode } from './dividend-returns'
import { periodLabel, type ReturnKind } from './pool-presentation'
import { matchesPurchase } from './pool'

const props = withDefaults(defineProps<{ transport?: ReadTransport; kind?: ReturnKind; active?: boolean }>(), { active: true })
const emit = defineEmits<{ 'update:kind': [value: ReturnKind] }>()
const client = props.transport ?? api
const page = useResource(async () => decodeDividendResearch(await client.request('/api/v1/equity/dividend-research/')), { key: 'equity:dividend-research', transport: client })
const selectedGroup = ref('ALL'), selectedIndex = ref('ALL'), offset = ref(0), pageSize = 10
const purchaseStatus = ref('ALL'), limitInfo = ref('ALL')
const notices = usePurchaseMonitor(client, 'equity', () => props.active)
const feeOrder = ref<FeeOrder>('DEFAULT'), deviationOrder = ref<FeeOrder>('DEFAULT'), relativeOrder = ref<FeeOrder>('DEFAULT')
const returnKind = ref<ReturnKind>(props.kind ?? 'quarter')
async function readReturns(mode: DividendBenchmarkMode) {
  const kind = returnKind.value
  const data = decodeDividendReturns(await client.request(`/api/v1/equity/dividend-returns/?kind=${kind}&mode=${mode}`), mode)
  if (data.bounds.kind !== (kind === 'quarter' ? 'QUARTERLY' : 'ANNUAL')) throw new Error('INVALID_RESPONSE')
  return { kind, data }
}
const tracked = useResource(() => readReturns('TRACKED_TOTAL_RETURN'), { key: () => `dividend:tracked:${returnKind.value}`, transport: client })
const common = useResource(() => readReturns('COMMON_TOTAL_RETURN'), { key: () => `dividend:common:${returnKind.value}`, transport: client })
const trackedData = computed(() => tracked.value.value?.kind === returnKind.value ? tracked.value.value.data : null)
const commonData = computed(() => common.value.value?.kind === returnKind.value ? common.value.value.data : null)
const periodMismatch = computed(() => !!trackedData.value && !!commonData.value && trackedData.value.period !== commonData.value.period)
const trackedRows = computed(() => new Map((periodMismatch.value ? [] : trackedData.value?.rows ?? []).map(row => [row.share_code, row])))
const commonRows = computed(() => new Map((periodMismatch.value ? [] : commonData.value?.rows ?? []).map(row => [row.share_code, row])))
const methods = computed(() => Object.fromEntries((page.value.value?.methods ?? []).map(m => [m.index_code, m])))
const rows = computed(() => (page.value.value?.records ?? []).flatMap(parent => parent.shares.map(share => ({
  ...share, share_code: share.code, index_code: parent.index_code, manager_name: parent.manager_name,
}))))
const indexes = computed(() => (page.value.value?.methods ?? []).filter(method => selectedGroup.value === 'ALL' || method.rule_group === selectedGroup.value))
const groups = computed(() => [...new Set((page.value.value?.methods ?? []).map(m => m.rule_group))])
const filtered = computed(() => rows.value.filter(row => (selectedGroup.value === 'ALL' || methods.value[row.index_code]?.rule_group === selectedGroup.value)
  && (selectedIndex.value === 'ALL' || row.index_code === selectedIndex.value)
  && matchesPurchase(notices.get(row.share_code), purchaseStatus.value, limitInfo.value)))
const sorted = computed(() => {
  if (deviationOrder.value === 'DEFAULT' && relativeOrder.value === 'DEFAULT') {
    const rates = Object.fromEntries(filtered.value.map(row => [row.share_code, row.fee?.comprehensive_rate ?? null]))
    return sortPoolByFee(filtered.value, rates, feeOrder.value)
  }
  const data = deviationOrder.value !== 'DEFAULT' ? trackedRows.value : commonRows.value
  const order = deviationOrder.value !== 'DEFAULT' ? deviationOrder.value : relativeOrder.value
  return [...filtered.value].sort((left, right) => {
    const a = data.get(left.share_code)?.deviation_pp, b = data.get(right.share_code)?.deviation_pp
    if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1
    return (Number(a) - Number(b)) * (order === 'ASC' ? 1 : -1)
  })
})
const visible = computed(() => sorted.value.slice(offset.value, offset.value + pageSize))
watch(() => props.kind, kind => { if (kind) returnKind.value = kind })
watch(returnKind, kind => { emit('update:kind', kind) })
watch(selectedGroup, () => { if (!indexes.value.some(method => method.index_code === selectedIndex.value)) selectedIndex.value = 'ALL' })
watch([selectedGroup, selectedIndex, feeOrder, deviationOrder, relativeOrder, returnKind, purchaseStatus, limitInfo], () => { offset.value = 0 })
watch(sorted, members => { if (offset.value >= members.length) offset.value = 0 })
useAutoRefresh(() => Promise.all([page.refresh(), tracked.refresh(), common.refresh(), notices.refresh()]), () => page.busy.value || tracked.busy.value || common.busy.value)
function toggleSort(column: 'fee' | 'tracked' | 'common') {
  const selected = column === 'fee' ? feeOrder : column === 'tracked' ? deviationOrder : relativeOrder
  const next = selected.value === 'ASC' ? 'DESC' : 'ASC'
  feeOrder.value = deviationOrder.value = relativeOrder.value = 'DEFAULT'
  selected.value = next
}
function ariaSort(order: FeeOrder) { return order === 'ASC' ? 'ascending' : order === 'DESC' ? 'descending' : 'none' }
function arrow(order: FeeOrder) { return order === 'ASC' ? '↑' : order === 'DESC' ? '↓' : '↕' }
function numberText(value: string | null | undefined, signed = false) {
  return value == null ? '—' : `${signed && Number(value) > 0 ? '+' : ''}${Number(value).toFixed(2)}`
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
  return numberText(row?.deviation_pp, true)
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
    <p class="fund-pool-benchmark">跟踪偏差：基金收益减各自跟踪指数的人民币全收益；相对收益：基金收益减中证红利全收益 H00922。两列均采用同一完整期间。</p>
    <div class="fund-pool-filters" role="group" aria-label="基金池筛选">
      <label><select v-model="returnKind" aria-label="基金池偏差数据"><option value="quarter">最近完整季度</option><option value="year">最近完整年度</option></select></label>
      <label><select v-model="selectedIndex" aria-label="红利跟踪指数"><option value="ALL">全部跟踪指数</option><option v-for="index in indexes" :key="index.index_code" :value="index.index_code">{{ index.index_code }} {{ index.index_name }}</option></select></label>
      <label><select v-model="selectedGroup" aria-label="红利编制规则组"><option value="ALL">全部保留组</option><option v-for="group in groups" :key="group" :value="group">{{ group }}</option></select></label>
      <PurchaseFilters v-model:status="purchaseStatus" v-model:limit="limitInfo" />
      <div class="fund-pool-filter-summary" role="status"><span>{{ periodLabel(periodMismatch ? null : (trackedData ?? commonData)?.period) }}</span><small v-if="page.value.value">筛选结果 {{ filtered.length }} / {{ rows.length }} 份额</small><small v-else>{{ page.error.value ? '份额数量暂不可用' : '正在读取份额…' }}</small></div>
    </div>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!page.value.value" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <ResourceFeedback :busy="tracked.busy.value" :error="tracked.error.value" :has-value="!!trackedData" :received-at="tracked.receivedAt.value" @retry="tracked.refresh" />
    <ResourceFeedback :busy="common.busy.value" :error="common.error.value" :has-value="!!commonData" :received-at="common.receivedAt.value" @retry="common.refresh" />
    <div v-if="notices.state.error.value" class="read-actions read-note"><span>申购公告暂时无法读取。</span><button type="button" @click="notices.refresh">重试申购公告</button></div>
    <p v-if="periodMismatch" role="alert">两种偏差的期间不一致，暂不展示偏差数值。</p>
    <template v-if="page.value.value">
      <div v-if="visible.length" class="table-scroll" tabindex="0" aria-label="A股红利指数场外份额"><table class="pool-table unified-pool-table pool-with-purchase">
        <colgroup><col style="width:24%"><col style="width:16%"><col style="width:14%"><col style="width:14%"><col style="width:14%"><col style="width:18%"></colgroup>
        <thead><tr><th>基金代码 / 基金名称</th><th>管理公司</th>
          <th class="numeric pool-fee-column" :aria-sort="ariaSort(feeOrder)"><button type="button" class="pool-fee-sort" :aria-label="`按基金运作综合费率${feeOrder === 'ASC' ? '降序' : '升序'}排序`" @click="toggleSort('fee')">基金运作综合费率<span aria-hidden="true">{{ arrow(feeOrder) }}</span></button><small>% / 年</small></th>
          <th class="numeric" :aria-sort="ariaSort(deviationOrder)"><button type="button" class="pool-fee-sort" :aria-label="`按跟踪偏差${deviationOrder === 'ASC' ? '降序' : '升序'}排序`" @click="toggleSort('tracked')">跟踪偏差<span aria-hidden="true">{{ arrow(deviationOrder) }}</span></button><small>百分点</small></th>
          <th class="numeric" :aria-sort="ariaSort(relativeOrder)"><button type="button" class="pool-fee-sort" :aria-label="`按相对收益${relativeOrder === 'ASC' ? '降序' : '升序'}排序`" @click="toggleSort('common')">相对收益<span aria-hidden="true">{{ arrow(relativeOrder) }}</span></button><small>百分点 · H00922</small></th>
          <th class="purchase-column">当前申购状态 / 限额</th>
        </tr></thead><tbody><tr v-for="row in visible" :key="row.share_code"><th scope="row">{{ row.share_name }}<small>{{ row.share_code }}</small></th><td>{{ row.manager_name ?? '未提供' }}</td><td class="numeric">{{ row.fee?.comprehensive_rate == null ? feeLabel(row.fee_reason ?? row.fee?.reason ?? null) : numberText(row.fee.comprehensive_rate) }}</td><td class="numeric">{{ returnText(trackedRows.get(row.share_code)) }}</td><td class="numeric">{{ returnText(commonRows.get(row.share_code)) }}</td>
          <PurchaseStatusCell v-bind="notices.get(row.share_code).cell" />
        </tr></tbody>
      </table></div>
      <p v-else class="read-empty">当前筛选下暂无份额。</p>
      <div v-if="sorted.length" class="read-actions" aria-label="红利候选分页"><button type="button" :disabled="offset === 0" @click="offset -= pageSize">上一页</button><span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ sorted.length }} 份额</span><button type="button" :disabled="offset + pageSize >= sorted.length" @click="offset += pageSize">下一页</button></div>
    </template>
  </div>
</template>
