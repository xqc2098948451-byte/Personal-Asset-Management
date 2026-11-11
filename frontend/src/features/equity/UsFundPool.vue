<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { useResource, problem, type ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { sameRun } from '../read/contracts'
import { label } from '../read/format'
import { when } from '../settings/format'
import { readPool, filterPool } from './pool'
import { createPoolFeeReader, sortPoolByFee, type FeeOrder } from './fee-sort'
import { decodeReturns, type Index } from '../fund-returns/contracts'
import { sortPoolByDeviation, percent, reasonText, type PoolOrder } from '../fund-returns/sort'
import { fundName } from './fund-names'
import { purchaseLimit } from './purchase-limit'
import { periodLabel, type ReturnKind } from './pool-presentation'

const props = defineProps<{ bucket: 'sp500' | 'nasdaq100'; kind: ReturnKind;
  context?: Parameters<typeof sameRun>[0]; transport?: ReadTransport }>()
const emit = defineEmits<{ 'update:kind': [value: ReturnKind] }>()
const client = props.transport ?? api
const offset = ref(0), pageSize = 10, purchaseStatus = ref('ALL'), limitInfo = ref('ALL')
const feeOrder = ref<FeeOrder>('DEFAULT'), returnOrder = ref<PoolOrder>('DEFAULT')
const index = computed<Index>(() => props.bucket === 'nasdaq100' ? 'NASDAQ100' : 'SP500')
const pool = useResource(() => readPool(client, props.bucket), { key: () => `equity:pool:${props.bucket}:${props.context?.run_id ?? ''}:${props.context?.data_generation ?? ''}`, transport: client })
const poolProblem = computed(() => {
  if (!props.context || !pool.value.value || pool.value.value.selectedBucket !== props.bucket) return ''
  try { sameRun(props.context, pool.value.value); return '' } catch (cause) { return problem(cause) }
})
const poolValue = computed(() => !poolProblem.value && pool.value.value?.selectedBucket === props.bucket ? pool.value.value : null)
const returns = useResource(async () => {
  const selected = index.value, kind = props.kind
  const data = decodeReturns(await client.request(`/api/v1/equity/fund-returns/?index=${selected}&kind=${kind}`), selected)
  if (data.bounds?.kind !== (kind === 'quarter' ? 'QUARTERLY' : 'ANNUAL')) throw new Error('INVALID_RESPONSE')
  return { index: selected, kind, data }
}, { key: () => `equity:returns:${index.value}:${props.kind}`, transport: client })
const currentReturns = computed(() => returns.value.value?.index === index.value && returns.value.value.kind === props.kind
  ? returns.value.value.data : null)
const returnRows = computed(() => new Map((currentReturns.value?.rows ?? []).map(row => [row.code, row])))
const filtered = computed(() => filterPool(poolValue.value?.data.members ?? [], purchaseStatus.value, limitInfo.value))
const feePoolKey = computed(() => poolValue.value ? JSON.stringify([poolValue.value.selectedBucket,
  poolValue.value.data.snapshot_version, poolValue.value.data.manifest_hash,
  poolValue.value.data.members.map(row => row.share_code)]) : '')
const readPoolFeeRates = createPoolFeeReader(client)
let feeGeneration = 0
const fees = useResource(async (): Promise<{ key: string; rates: Record<string, string | null>; failed: string[] }> => {
  const key = feePoolKey.value, selected = poolValue.value
  if (!key || !selected) return { key: '', rates: {}, failed: [] as string[] }
  const own = ++feeGeneration, session = api.state.sessionEpoch
  const current = () => own === feeGeneration && feePoolKey.value === key && props.bucket === selected.selectedBucket && session === api.state.sessionEpoch
  const result = await readPoolFeeRates(selected.data.members, current)
  const previous = fees.value.value
  if (current() && previous?.key === key) for (const code of result.failed) {
    result.rates[code] = previous.rates[code] ?? null
  }
  return { key: current() ? key : '', ...result }
}, { key: () => `equity:pool-fees:${feePoolKey.value}`, transport: client })
const currentFees = computed(() => fees.value.value?.key === feePoolKey.value ? fees.value.value : null)
const sorted = computed(() => returnOrder.value === 'DEFAULT'
  ? sortPoolByFee(filtered.value, currentFees.value?.rates ?? {}, feeOrder.value)
  : sortPoolByDeviation(filtered.value, currentReturns.value?.rows ?? [], returnOrder.value))
const visible = computed(() => sorted.value.slice(offset.value, offset.value + pageSize))
watch([index, () => props.kind], () => { offset.value = 0 })
watch(feeOrder, order => { offset.value = 0; if (order !== 'DEFAULT') returnOrder.value = 'DEFAULT' })
watch(returnOrder, order => { offset.value = 0; if (order !== 'DEFAULT') feeOrder.value = 'DEFAULT' })
watch([purchaseStatus, limitInfo], () => { offset.value = 0 })
watch(filtered, rows => { if (poolValue.value && offset.value >= rows.length) offset.value = 0 })
onBeforeUnmount(() => { feeGeneration++ })
async function refresh() {
  const previousKey = feePoolKey.value
  await Promise.all([pool.refresh(), returns.refresh()])
  if (feePoolKey.value && feePoolKey.value === previousKey) await fees.refresh()
}
useAutoRefresh(refresh, () => pool.busy.value || returns.busy.value || fees.busy.value)
function feeText(code: string) { const rate = currentFees.value?.rates[code]; return rate == null ? '—' : Number(rate).toFixed(2) }
function retryFees() { offset.value = 0; return fees.refresh() }
function changeKind(event: Event) { emit('update:kind', (event.target as HTMLSelectElement).value as ReturnKind) }
</script>

<template>
  <div>
    <p class="fund-pool-benchmark">收益偏差基准：{{ bucket === 'sp500' ? '标普500 · VOO' : '纳斯达克100 · QQQM' }}。采用分红再投资的 NAV 总回报，按同期汇率折算人民币。</p>
    <div class="fund-pool-filters" role="group" aria-label="基金池筛选">
      <label>偏差数据<select :value="kind" aria-label="基金池偏差数据" @change="changeKind"><option value="quarter">最近完整季度</option><option value="year">最近完整年度</option></select></label>
      <label>当前申购状态<select v-model="purchaseStatus" aria-label="基金池申购状态"><option value="ALL">全部状态</option><option value="OPEN">正常申购</option><option value="LIMITED">限额申购</option><option value="SUSPENDED">暂停申购</option><option value="UNKNOWN">未知 / 未提供</option></select></label>
      <label>限额信息<select v-model="limitInfo" aria-label="基金池限额信息"><option value="ALL">全部限额</option><option value="PROVIDED">有明确限额</option><option value="UNLIMITED">不限额</option><option value="NOT_PROVIDED">限额未提供</option></select></label>
      <button type="button" :disabled="purchaseStatus === 'ALL' && limitInfo === 'ALL'" @click="purchaseStatus = limitInfo = 'ALL'">清除筛选</button>
      <div class="fund-pool-filter-summary" role="status" aria-live="polite"><span>{{ periodLabel(currentReturns?.period) }}</span><small v-if="poolValue">筛选结果 {{ filtered.length }} / {{ poolValue.data.members.length }} 份额</small><small v-else>{{ pool.error.value || poolProblem ? '份额数量暂不可用' : '正在读取份额…' }}</small></div>
    </div>
    <ResourceFeedback :busy="pool.busy.value" :error="pool.error.value || poolProblem" :has-value="!!poolValue" :received-at="pool.receivedAt.value" @retry="pool.refresh" />
    <ResourceFeedback :busy="returns.busy.value" :error="returns.error.value" :has-value="!!currentReturns" :received-at="returns.receivedAt.value" @retry="returns.refresh" />
    <div v-if="fees.error.value || currentFees?.failed.length" class="read-actions read-note"><span>{{ fees.error.value || '部分费率读取失败；已有费率保留，缺失值为空。' }}</span><button type="button" aria-label="重新读取基金池费率" @click="retryFees">重试费率</button></div>
    <template v-if="poolValue">
      <p v-if="!poolValue.data.members.length" class="read-empty">当前范围暂无可展示份额。</p>
      <p v-else-if="!filtered.length" class="read-empty">当前筛选条件下暂无份额。</p>
      <div v-else class="table-scroll" tabindex="0" aria-label="基金池份额"><table class="pool-table unified-pool-table">
        <colgroup><col style="width:30%"><col style="width:18%"><col style="width:17%"><col style="width:17%"><col style="width:18%"></colgroup>
        <thead><tr><th>基金代码 / 基金名称</th><th>管理公司</th>
          <th class="numeric pool-fee-column" :aria-sort="feeOrder === 'ASC' ? 'ascending' : feeOrder === 'DESC' ? 'descending' : 'none'"><button type="button" class="pool-fee-sort" :aria-label="`按基金运作综合费率${feeOrder === 'ASC' ? '降序' : '升序'}排序`" @click="feeOrder = feeOrder === 'ASC' ? 'DESC' : 'ASC'">基金运作综合费率<span aria-hidden="true">{{ feeOrder === 'ASC' ? '↑' : feeOrder === 'DESC' ? '↓' : '↕' }}</span></button><small>% / 年</small></th>
          <th class="numeric pool-return-column" :aria-sort="returnOrder === 'ASC' ? 'ascending' : returnOrder === 'DESC' ? 'descending' : 'none'"><button type="button" class="pool-fee-sort" :aria-label="`按收益偏差${returnOrder === 'ASC' ? '降序' : '升序'}排序`" @click="returnOrder = returnOrder === 'ASC' ? 'DESC' : 'ASC'">收益偏差<span aria-hidden="true">{{ returnOrder === 'ASC' ? '↑' : returnOrder === 'DESC' ? '↓' : '↕' }}</span></button><small>百分点</small></th>
          <th class="purchase-column">当前申购状态 / 限额</th></tr></thead>
        <tbody><tr v-for="row in visible" :key="row.share_code"><th scope="row">{{ row.share_code }}<small class="fund-name">{{ fundName(row) }}</small></th><td>{{ row.manager_name ?? '未提供' }}</td><td class="numeric pool-fee-column">{{ feeText(row.share_code) }}</td><td class="numeric pool-return-column">{{ percent(returnRows.get(row.share_code)?.deviation_pp ?? null, true) }}<small v-if="returnRows.get(row.share_code)?.reason">{{ reasonText[returnRows.get(row.share_code)!.reason!] ?? '收益输入尚未核实' }}</small></td><td class="purchase-column">{{ label(row.purchase_status) }}<small>{{ purchaseLimit(row) }}</small><small v-if="row.catalog_check?.checked_at">公告目录复核 {{ when(row.catalog_check.checked_at) }}{{ row.catalog_check.status === 'UNCHANGED_RECONFIRMED' ? ' · 未变化' : '' }}</small><small v-else>最近公告目录复核尚未确认</small></td></tr></tbody>
      </table></div>
      <div v-if="filtered.length" class="read-actions" aria-label="基金池分页"><button type="button" :disabled="offset === 0" @click="offset -= pageSize">上一页</button><span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ filtered.length }} 份额</span><button type="button" :disabled="offset + pageSize >= filtered.length" @click="offset += pageSize">下一页</button></div>
    </template>
  </div>
</template>
