<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { poolNav } from '../read/pool-nav'
import { candidateNavReason } from './contracts'
import { api } from '../../api/client'
import FundPoolRows from '../read/FundPoolRows.vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import PurchaseFilters from '../read/PurchaseFilters.vue'
import { useResource, problem, type ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { sameRun } from '../read/contracts'
import { deviationTone, fixedDecimal } from '../read/format'
import { readPool, filterPool } from './pool'
import { type createPoolFeeReader, sortPoolByFee, type FeeOrder } from './fee-sort'
import { decodeReturns, type Index } from '../fund-returns/contracts'
import { sortPoolByDeviation, percent, reasonText, type PoolOrder } from '../fund-returns/sort'
import { fundName } from './fund-names'
import { purchasePresentation } from './purchase-limit'
import { feeDeviationNote, periodLabel, type ReturnKind } from './pool-presentation'

const props = defineProps<{ bucket: 'sp500' | 'nasdaq100'; kind: ReturnKind;
  context?: Parameters<typeof sameRun>[0]; transport?: ReadTransport; active: boolean; selected: boolean;
  readFees: ReturnType<typeof createPoolFeeReader> }>()
const emit = defineEmits<{ 'update:kind': [value: ReturnKind] }>()
const client = props.transport ?? api
const offset = ref(0), pageSize = 10
const purchaseChannel = ref('ALL')
const purchaseStatus = defineModel<string>('purchaseStatus', { required: true })
const feeOrder = ref<FeeOrder>('DEFAULT'), returnOrder = ref<PoolOrder>('DEFAULT')
const index = computed<Index>(() => props.bucket === 'nasdaq100' ? 'NASDAQ100' : 'SP500')
const pool = useResource(() => readPool(client, props.bucket), { key: () => `equity:pool:${props.bucket}:${props.context?.run_id ?? ''}:${props.context?.strategy_version_id ?? ''}:${props.context?.data_generation ?? ''}`, transport: client })
const poolProblem = computed(() => {
  if (!props.context || !pool.value.value || pool.value.value.selectedBucket !== props.bucket) return ''
  try { sameRun(props.context, pool.value.value); return '' } catch (cause) { return problem(cause) }
})
const poolValue = computed(() => !poolProblem.value && pool.value.value?.selectedBucket === props.bucket ? pool.value.value : null)
const returnKind = ref(props.kind)
watch([() => props.selected, () => props.kind], ([selected, kind]) => { if (selected) returnKind.value = kind })
const returns = useResource(async () => {
  const selected = index.value, kind = returnKind.value
  const data = decodeReturns(await client.request(`/api/v1/equity/fund-returns/?index=${selected}&kind=${kind}`), selected)
  if (data.bounds?.kind !== (kind === 'quarter' ? 'QUARTERLY' : 'ANNUAL')) throw new Error('INVALID_RESPONSE')
  return { index: selected, kind, data }
}, { key: () => `equity:returns:${index.value}:${returnKind.value}`, transport: client })
const currentReturns = computed(() => returns.value.value?.index === index.value && returns.value.value.kind === returnKind.value
  ? returns.value.value.data : null)
const returnRows = computed(() => new Map((currentReturns.value?.rows ?? []).map(row => [row.code, row])))
const filtered = computed(() => filterPool(poolValue.value?.data.members ?? [], purchaseStatus.value, purchaseChannel.value))
const legacyMembers = computed(() => poolValue.value?.data.members.filter(row => row.comprehensive_rate === undefined) ?? [])
const feePoolKey = computed(() => poolValue.value && legacyMembers.value.length ? JSON.stringify([poolValue.value.selectedBucket,
  poolValue.value.data.snapshot_version, poolValue.value.data.manifest_hash,
  legacyMembers.value.map(row => row.share_code)]) : '')
let feeGeneration = 0
// The legacy batch cancels with this view and retains its own previous fee results.
const fees = useResource(async (): Promise<{ key: string; rates: Record<string, string | null>; failed: string[] }> => {
  const key = feePoolKey.value, selected = poolValue.value
  if (!key || !selected) return { key: '', rates: {}, failed: [] as string[] }
  const own = ++feeGeneration, session = api.state.sessionEpoch
  const current = () => own === feeGeneration && feePoolKey.value === key && props.bucket === selected.selectedBucket && session === api.state.sessionEpoch
  const result = await props.readFees(legacyMembers.value, current)
  const previous = fees.value.value
  if (current() && previous?.key === key) for (const code of result.failed) {
    result.rates[code] = previous.rates[code] ?? null
  }
  return { key: current() ? key : '', ...result }
}, { key: () => `equity:pool-fees:${feePoolKey.value}`, transport: client, coalesce: false })
const currentFees = computed(() => fees.value.value?.key === feePoolKey.value ? fees.value.value : null)
const feeRates = computed(() => {
  const rates = { ...currentFees.value?.rates }
  for (const row of poolValue.value?.data.members ?? []) {
    if (row.comprehensive_rate !== undefined) rates[row.share_code] = row.comprehensive_rate
  }
  return rates
})
const sorted = computed(() => returnOrder.value === 'DEFAULT'
  ? sortPoolByFee(filtered.value, feeRates.value, feeOrder.value)
  : sortPoolByDeviation(filtered.value, currentReturns.value?.rows ?? [], returnOrder.value))
const tableRows = computed(() => sorted.value.slice(offset.value, offset.value + pageSize).map(row => {
  const comparison = returnRows.value.get(row.share_code)
  const checkedAt = row.catalog_check?.checked_at
  return {
    code: row.share_code,
    name: fundName(row),
    ...poolNav(row.candidate_nav?.value, row, row.candidate_nav, candidateNavReason),
    navDate: row.candidate_nav?.as_of_date,
    manager: row.manager_name ?? '未提供',
    fee: feeText(row.share_code),
    comparison: percent(comparison?.deviation_pp ?? null, true),
    comparisonTone: deviationTone(comparison?.deviation_pp),
    comparisonDetails: comparison?.reason ? [reasonText[comparison.reason] ?? '收益输入尚未核实'] : undefined,
    purchase: {
      ...purchasePresentation(row),
      checkedAt,
      checkNote: row.catalog_check?.status === 'UNCHANGED_RECONFIRMED' && checkedAt ? '未变化' : undefined,
    },
  }
}))
watch([index, returnKind], () => { offset.value = 0 })
watch(feeOrder, order => { offset.value = 0; if (order !== 'DEFAULT') returnOrder.value = 'DEFAULT' })
watch(returnOrder, order => { offset.value = 0; if (order !== 'DEFAULT') feeOrder.value = 'DEFAULT' })
watch([purchaseStatus, purchaseChannel], () => { offset.value = 0 })
watch(filtered, rows => { if (poolValue.value && offset.value >= rows.length) offset.value = 0 })
onBeforeUnmount(() => { feeGeneration++ })
async function refresh() {
  const previousKey = feePoolKey.value
  await Promise.all([pool.refresh(), returns.refresh()])
  if (feePoolKey.value && feePoolKey.value === previousKey) await fees.refresh()
}
useAutoRefresh(refresh, () => !props.active || pool.busy.value || returns.busy.value || fees.busy.value)
function feeText(code: string) { const rate = feeRates.value[code]; return rate == null ? '—' : `${fixedDecimal(rate, 2)} %` }
function toggleSort(column: 'fee' | 'comparison') {
  const order = column === 'fee' ? feeOrder : returnOrder
  order.value = order.value === 'ASC' ? 'DESC' : 'ASC'
}
function retryFees() { offset.value = 0; return fees.refresh() }
function changeKind(event: Event) { emit('update:kind', (event.target as HTMLSelectElement).value as ReturnKind) }
</script>

<template>
  <div>
    <p class="fund-pool-benchmark" :title="feeDeviationNote">{{ bucket === 'sp500' ? '标普500 · VOO' : '纳斯达克100 · QQQM' }} · NAV 总回报（分红再投资，折算人民币）</p>
    <div class="fund-pool-filters" role="group" aria-label="基金池筛选">
      <label><select :value="kind" aria-label="基金池偏差数据" @change="changeKind"><option value="quarter">最近完整季度</option><option value="year">最近完整年度</option></select></label>
      <PurchaseFilters v-model:status="purchaseStatus" v-model:channel="purchaseChannel" />
      <div class="fund-pool-filter-summary" role="status" aria-live="polite"><span>{{ periodLabel(currentReturns?.period) }}</span><small v-if="poolValue">筛选结果 {{ filtered.length }} / {{ poolValue.data.members.length }} 份额</small><small v-else>{{ pool.error.value || poolProblem ? '份额数量暂不可用' : '正在读取份额…' }}</small></div>
    </div>
    <ResourceFeedback :busy="pool.busy.value" :error="pool.error.value || poolProblem" :has-value="!!poolValue" :received-at="pool.receivedAt.value" @retry="pool.refresh" />
    <ResourceFeedback :busy="returns.busy.value" :error="returns.error.value" :has-value="!!currentReturns" :received-at="returns.receivedAt.value" @retry="returns.refresh" />
    <div v-if="fees.error.value || currentFees?.failed.length" class="read-actions read-note"><span>{{ fees.error.value || '部分费率读取失败；已有费率保留，缺失值为空。' }}</span><button type="button" aria-label="重新读取基金池费率" @click="retryFees">重试费率</button></div>
    <FundPoolRows v-if="poolValue" variant="us" :rows="tableRows" :fee-sort="feeOrder" :comparison-sort="returnOrder"
      comparison-label="收益偏差" :empty-text="poolValue.data.members.length ? '当前筛选条件下暂无份额。' : '当前范围暂无可展示份额。'"
      :pagination="{ label: '基金池分页', offset, pageSize, total: filtered.length }" @sort="toggleSort" @page="offset = $event" />
  </div>
</template>
