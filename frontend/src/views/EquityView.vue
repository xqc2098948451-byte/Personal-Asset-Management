<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import MarketReferenceCards from '../components/MarketReferenceCards.vue'
import FundReturnComparison from '../components/FundReturnComparison.vue'
import DividendResearch from '../features/equity/DividendResearch.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { equityData, eligibility, availability, businessState } from '../features/equity/contracts'
import { filterPool, readPool } from '../features/equity/pool'
import { createPoolFeeReader, sortPoolByFee, type FeeOrder } from '../features/equity/fee-sort'
import { decodeReturns,type Index } from '../features/fund-returns/contracts'
import { sortPoolByDeviation,percent,reasonText,type PoolOrder } from '../features/fund-returns/sort'
import { displayFund, fundName } from '../features/equity/fund-names'
import { purchaseLimit } from '../features/equity/purchase-limit'
import { readEnvelope, sameRun } from '../features/read/contracts'
import { amount, explain, label, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const showDividendResearch = ref(false)
const manual = ref<InstanceType<typeof ManualControls>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/equity/'), 'asset-read-v1', equityData))
const pageSize = 10
const holdingBucket = ref('ALL'), holdingOffset = ref(0)
const holdingBuckets = [{ value: 'ALL', name: '全部' }, { value: 'sp500', name: '标普500' },
  { value: 'nasdaq100', name: '纳斯达克100' }, { value: 'china_low_vol_dividend', name: '中国低波红利' }]
const bucket = ref('sp500'), offset = ref(0), purchaseStatus = ref('ALL'), limitInfo = ref('ALL')
const feeOrder = ref<FeeOrder>('DEFAULT')
const returnIndex = computed<Index>(() => bucket.value === 'nasdaq100' ? 'NASDAQ100' : 'SP500')
const returnPeriod = ref(''), returnOrder = ref<PoolOrder>('DEFAULT')
const returns = useResource(async () => {
  const index = returnIndex.value, period = returnPeriod.value
  return decodeReturns(await client.request(`/api/v1/equity/fund-returns/?index=${index}${period ? '&period=' + encodeURIComponent(period) : ''}`), index, period || undefined)
})
const currentReturns = computed(() => {
  const result = returns.value.value
  return result?.index === returnIndex.value && (!returnPeriod.value || result.period === returnPeriod.value) ? result : null
})
const returnRows = computed(() => new Map((currentReturns.value?.rows ?? []).map(row => [row.code, row])))
watch(returnIndex, () => { returnPeriod.value = '' }, { flush: 'sync' })
watch([returnIndex, returnPeriod], () => { offset.value = 0; void returns.refresh() })
watch(returnOrder, order => { offset.value = 0; if (order !== 'DEFAULT') feeOrder.value = 'DEFAULT' })
useAutoRefresh(returns.refresh, () => returns.busy.value)
const pool = useResource(() => readPool(client, bucket.value))
watch(bucket, () => { offset.value = 0; void pool.refresh() })
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
const cnyHoldings = computed(() => (data.value?.holdings ?? []).filter(row => displayFund(row.asset_code)))
const cnyPlans = computed(() => (data.value?.dca_plans ?? []).filter(row => displayFund(row.fund_code)
  && !data.value?.holdings.some(h => h.holding_id === row.holding_id && !displayFund(h.asset_code))))
const filteredHoldings = computed(() => cnyHoldings.value.filter(row => holdingBucket.value === 'ALL' || row.classification === holdingBucket.value))
const visibleHoldings = computed(() => filteredHoldings.value.slice(holdingOffset.value, holdingOffset.value + pageSize))
watch(holdingBucket, () => { holdingOffset.value = 0 })
watch(filteredHoldings, rows => { if (data.value && holdingOffset.value >= rows.length) holdingOffset.value = 0 })
const poolProblem = computed(() => { if (!value.value || !pool.value.value) return ''; try { sameRun(value.value, pool.value.value); return '' } catch (cause) { return problem(cause) } })
const poolValue = computed(() => poolProblem.value ? null : pool.value.value)
const filteredMembers = computed(() => filterPool(poolValue.value?.data.members ?? [], purchaseStatus.value, limitInfo.value))
const feePoolKey = computed(() => poolValue.value ? JSON.stringify([poolValue.value.selectedBucket,
  poolValue.value.data.snapshot_version, poolValue.value.data.manifest_hash,
  poolValue.value.data.members.map(row => row.share_code)]) : '')
const readPoolFeeRates = createPoolFeeReader(client)
let feeGeneration = 0
const fees = useResource(async () => {
  const key = feePoolKey.value, selected = poolValue.value
  if (!key || !selected) return { key: '', rates: {}, failed: [] as string[] }
  const own = ++feeGeneration, session = api.state.sessionEpoch
  const current = () => own === feeGeneration && feePoolKey.value === key && bucket.value === selected.selectedBucket && session === api.state.sessionEpoch
  const result = await readPoolFeeRates(selected.data.members, current)
  return { key: current() ? key : '', ...result }
})
const currentFees = computed(() => fees.value.value?.key === feePoolKey.value && !fees.error.value ? fees.value.value : null)
const sortedMembers = computed(() => returnOrder.value === 'DEFAULT'
  ? sortPoolByFee(filteredMembers.value, currentFees.value?.rates ?? {}, feeOrder.value)
  : sortPoolByDeviation(filteredMembers.value, currentReturns.value?.rows ?? [], returnOrder.value))
const visibleMembers = computed(() => sortedMembers.value.slice(offset.value, offset.value + pageSize))
watch([feePoolKey, bucket], ([key]) => {
  feeGeneration++
  offset.value = 0
  if (key && bucket.value === poolValue.value?.selectedBucket
    && (fees.busy.value || fees.value.value?.key !== key)) void fees.refresh()
})
watch(feeOrder, order => { offset.value = 0; if (order !== 'DEFAULT') returnOrder.value = 'DEFAULT' })
onBeforeUnmount(() => { feeGeneration++ })
async function retryFees() { offset.value = 0; await fees.refresh() }
function feeText(code: string) {
  const rate = currentFees.value?.rates[code]
  if (rate != null) return `${rate}% / 年`
  if (fees.busy.value) return '读取中…'
  if (fees.error.value || currentFees.value?.failed.includes(code)) return '读取失败'
  return '未提供'
}
function returnHint(code: string) {
  const row = returnRows.value.get(code)
  if (row) return row.reason ? reasonText[row.reason] : ''
  if (returns.busy.value) return '读取中…'
  if (returns.error.value) return '收益对比读取失败'
  return '未取得本期对比资料'
}
function bucketDistance(name: string): { value: string; hint: string } {
  const position = intervalPosition(data.value?.bucket_weights[name]?.value, data.value?.target_ranges[name])
  if (position) return { value: amount(position.distance, 'fraction', 2),
    hint: position.direction === 'LOW' ? '低于目标下限' : position.direction === 'HIGH' ? '高于目标上限' : '处于目标区间内' }
  const captured = data.value?.deviations.find(row => row.scope === name)
  return { value: amount(captured?.deviation, 'fraction', 2), hint: reason(captured?.reason) }
}
watch([purchaseStatus, limitInfo], () => { offset.value = 0 })
watch(filteredMembers, members => { if (poolValue.value && offset.value >= members.length) offset.value = 0 })
function move(direction: number) { offset.value += direction * pageSize }
function clearFilters() { purchaseStatus.value = 'ALL'; limitInfo.value = 'ALL' }
async function refresh() {
  const previousKey = feePoolKey.value
  await Promise.all([page.refresh(), pool.refresh()])
  if (feePoolKey.value && feePoolKey.value === previousKey) await fees.refresh()
}
useAutoRefresh(refresh, () => page.busy.value || pool.busy.value || fees.busy.value)
</script>
<template><div class="read-page">
  <MarketReferenceCards group="equity" :transport="client" />
  <ManualControls ref="manual" contextual module="equity" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>总览</h2><div class="metric-grid"><MetricValue compact label="股票市值" :metric="data.market_value" /><MetricValue compact label="总成本" :metric="data.total_cost" /><MetricValue compact label="浮动盈亏" :metric="data.unrealized_pl" /></div>
      <div class="metric-grid"><MetricValue compact label="浮动收益率" :metric="data.unrealized_return" :decimals="2" /><MetricValue compact label="占投资资产比例" :metric="data.current_weight" /><div><h3>股票目标区间</h3><p>{{ explain(data.target_range, 'fraction') }}</p></div></div>
      <div class="table-scroll" tabindex="0" aria-label="权益战略桶"><table><caption class="visually-hidden">权益战略桶</caption><thead><tr><th>战略桶</th><th>当前比例</th><th>目标区间</th><th>偏离 / 距目标</th></tr></thead><tbody>
        <tr v-for="name in ['sp500', 'nasdaq100', 'china_low_vol_dividend']" :key="name"><th scope="row">{{ label(name) }}</th><td>{{ amount(data.bucket_weights[name]?.value, 'fraction', 2) }}</td><td>{{ data.target_ranges[name] ? explain(data.target_ranges[name]!, 'fraction') : '未提供' }}</td><td>{{ bucketDistance(name).value }}<small>{{ bucketDistance(name).hint }}</small></td></tr>
      </tbody></table></div>
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>持仓基金</h2><button type="button" @click="manual?.addHolding()">添加</button></div>
      <div class="read-actions index-choices holding-bucket-options" role="group" aria-label="持仓基金战略桶筛选">
        <span>战略桶</span><button v-for="option in holdingBuckets" :key="option.value" type="button" :aria-pressed="holdingBucket === option.value" @click="holdingBucket = option.value">{{ option.name }}</button>
      </div>
      <p v-if="data.holdings.length && !filteredHoldings.length" class="read-empty">该战略桶暂无持仓。</p>
      <HoldingsTable v-else compact editable hide-classification hide-archive :transport="client" :rows="visibleHoldings" @edit="manual?.editHolding($event)" />
      <div v-if="filteredHoldings.length" class="read-actions" aria-label="持仓基金分页">
        <button type="button" :disabled="holdingOffset === 0" @click="holdingOffset -= pageSize">上一页</button>
        <span>第 {{ Math.floor(holdingOffset / pageSize) + 1 }} 页 · 共 {{ filteredHoldings.length }} 只基金</span>
        <button type="button" :disabled="holdingOffset + pageSize >= filteredHoldings.length" @click="holdingOffset += pageSize">下一页</button>
      </div>
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>定投状态</h2><button type="button" @click="manual?.addDca()">添加</button></div>
      <DcaTable editable :rows="cnyPlans" :holdings="cnyHoldings" @edit="manual?.editDca($event)" /></section>
    <section class="common-card"><h2>基金池</h2><p class="read-note">官方直销资格、V1 规则默认与当前申购约束属于不同证据层级。限购可申购不等于暂停；官网未见限制公告不等于官网当前正面确认。</p>
      <div class="read-actions index-choices" role="group" aria-label="基金池指数范围"><span>指数范围</span><button type="button" :aria-pressed="bucket === 'sp500'" :disabled="pool.busy.value" @click="bucket = 'sp500'">标普500</button><button type="button" :aria-pressed="bucket === 'nasdaq100'" :disabled="pool.busy.value" @click="bucket = 'nasdaq100'">纳斯达克100</button></div>
      <FundReturnComparison :index="returnIndex" :data="currentReturns" v-model:period="returnPeriod" v-model:order="returnOrder" />
      <ResourceFeedback :busy="returns.busy.value" :error="returns.error.value" :has-value="!!currentReturns" :received-at="returns.receivedAt.value" @retry="returns.refresh" />
      <ResourceFeedback :busy="pool.busy.value" :error="pool.error.value || poolProblem" :has-value="!!poolValue" :received-at="pool.receivedAt.value" @retry="pool.refresh" />
      <template v-if="poolValue"><p>当前资料：{{ label(poolValue.selectedBucket) }} · {{ poolValue.data.coverage.complete ? '已核验本次官方快照覆盖' : '覆盖不完整或不可评估' }}</p>
        <p class="read-note">{{ poolValue.data.constraint_source?.coverage === 'COMPLETE' ? '本次约束覆盖已核验' : '约束覆盖部分可用或未核验' }}。该状态不替代份额池的覆盖。</p>
        <p class="read-notice">基金池与当前行情为独立来源资料，不是估值输入或买入建议。</p>
        <div class="read-actions" role="group" aria-label="基金池筛选">
          <label>申购状态 <select v-model="purchaseStatus" aria-label="基金池申购状态" :disabled="pool.busy.value">
            <option value="ALL">全部状态</option><option value="OPEN">正常申购</option><option value="LIMITED">限额申购</option><option value="SUSPENDED">暂停申购</option><option value="UNKNOWN">未知 / 未提供</option>
          </select></label>
          <label>限额信息 <select v-model="limitInfo" aria-label="基金池限额信息" :disabled="pool.busy.value">
            <option value="ALL">全部限额</option><option value="PROVIDED">已提供限额</option><option value="NOT_PROVIDED">未提供限额</option>
          </select></label>
          <button type="button" :disabled="purchaseStatus === 'ALL' && limitInfo === 'ALL'" @click="clearFilters">清除筛选</button>
          <span role="status" aria-live="polite">筛选结果 {{ filteredMembers.length }} / {{ poolValue.data.members.length }} 份额</span>
        </div>
        <div v-if="fees.busy.value || fees.error.value || currentFees?.failed.length" class="read-actions read-note" aria-live="polite">
          <span v-if="fees.busy.value" role="status">正在读取基金运作综合费率…</span>
          <span v-else-if="fees.error.value" role="status">{{ fees.error.value }}</span>
          <span v-else-if="currentFees?.failed.length" role="status">{{ feeOrder === 'DEFAULT' ? '部分费率读取失败，可重试。' : '部分费率读取失败，未核实的费率排在最后。' }}</span>
          <button v-if="!fees.busy.value && (fees.error.value || currentFees?.failed.length)" type="button" aria-label="重新读取基金池费率" @click="retryFees">重试费率</button>
        </div>
        <p v-if="!poolValue.data.members.length" class="read-empty">当前范围暂无可展示份额，覆盖状态保持原值。</p>
        <p v-else-if="!filteredMembers.length" class="read-empty">当前筛选条件下暂无份额，可清除筛选后查看全部。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="官方直销份额池"><table class="pool-table"><thead><tr><th>份额代码 / 基金名称</th><th>管理人 / 份额</th><th class="numeric pool-fee-column" :aria-sort="feeOrder === 'ASC' ? 'ascending' : feeOrder === 'DESC' ? 'descending' : 'none'"><button type="button" class="pool-fee-sort" :aria-label="`按基金运作综合费率${feeOrder === 'ASC' ? '降序' : '升序'}排序`" :disabled="pool.busy.value" @click="feeOrder = feeOrder === 'ASC' ? 'DESC' : 'ASC'">基金运作综合费率<span aria-hidden="true">{{ feeOrder === 'ASC' ? '↑' : feeOrder === 'DESC' ? '↓' : '↕' }}</span></button></th><th class="pool-return-column" :aria-sort="returnOrder === 'ASC' ? 'ascending' : returnOrder === 'DESC' ? 'descending' : returnOrder === 'ABS' ? 'other' : 'none'"><button type="button" class="pool-fee-sort" :disabled="pool.busy.value || returns.busy.value" :aria-label="`按收益偏差${returnOrder === 'ASC' ? '降序' : '升序'}排序`" @click="returnOrder = returnOrder === 'ASC' ? 'DESC' : 'ASC'">收益偏差（百分点）<span aria-hidden="true">{{ returnOrder === 'ASC' ? '↑' : returnOrder === 'DESC' ? '↓' : '↕' }}</span></button></th><th>业务可购状态</th><th>官方直销资格</th><th>当前可申购证据</th><th>当前申购状态 / 限额</th></tr></thead><tbody>
          <tr v-for="row in visibleMembers" :key="row.share_code"><th scope="row">{{ row.share_code }}<small class="fund-name">{{ fundName(row) }}</small></th><td>{{ row.manager_name }}<small>{{ row.share_class }} / {{ row.currency }}</small></td><td class="numeric pool-fee-column">{{ feeText(row.share_code) }}</td><td class="pool-return-column">{{ percent(returnRows.get(row.share_code)?.deviation_pp ?? null, true) }}<small v-if="returnHint(row.share_code)">{{ returnHint(row.share_code) }}</small></td><td>{{ businessState(row.business_state) }}</td><td>{{ eligibility(row) }}<small v-if="row.policy_id">规则 {{ row.policy_version }} · 生效 {{ row.policy_effective_date }}</small></td><td>{{ availability(row) }}</td>
            <td>{{ label(row.purchase_status) }}<small>{{ purchaseLimit(row) }}</small><small v-if="row.purchase_status_reason">{{ row.purchase_status_reason === 'CONFLICTING_DISCLOSURES' ? '公告规则冲突，当前申购条件未确认' : reason(row.purchase_status_reason) }}</small></td>
            </tr>
        </tbody></table></div><div v-if="filteredMembers.length" class="read-actions" aria-label="基金池分页"><button type="button" :disabled="pool.busy.value || fees.busy.value || offset === 0" @click="move(-1)">上一页</button><span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ filteredMembers.length }} 份额</span><button type="button" :disabled="pool.busy.value || fees.busy.value || offset + pageSize >= filteredMembers.length" @click="move(1)">下一页</button></div>
      </template>
      <p class="read-note">收益偏差包含费用、税务、汇率和估值时点等差异，不等同于纯跟踪误差；缺项不填零，排序时放在最后。</p>
    </section>
    <section v-if="!showDividendResearch" class="common-card"><h2>A 股红利指数候选</h2>
      <p class="read-note">按已确认的指数编制规则查看场外份额、净值和运作费率。</p>
      <button type="button" @click="showDividendResearch = true">查看红利候选</button>
    </section>
    <DividendResearch v-else :transport="client" />
  </template>
</div></template>
<style scoped>
.holding-bucket-options { flex-wrap: nowrap; overflow-x: auto; }
.holding-bucket-options > * { flex-shrink: 0; }
.pool-table .pool-fee-column { min-width: 190px; padding-right: 28px; }
.pool-table { min-width: 1400px; }
.pool-table .pool-return-column { min-width: 180px; text-align: center; padding-inline: 20px; }
.pool-fee-sort { display: inline-flex; align-items: center; gap: 8px; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; cursor: pointer; }
.pool-fee-sort:hover { color: var(--pam-accent); }
</style>
