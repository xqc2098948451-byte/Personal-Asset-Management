<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import MarketReferenceCards from '../components/MarketReferenceCards.vue'
import FundPool from '../features/equity/FundPool.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import FundChecks from '../features/settings/FundChecks.vue'
import { useFundEvidence } from '../features/read/fund-evidence'
import type ManualControlsComponent from '../features/read/ManualControls.vue'
const ManualControls = defineAsyncComponent(() => import('../features/read/ManualControls.vue'))
import AssetTabs from '../components/AssetTabs.vue'
import InvestmentDate from '../components/InvestmentDate.vue'
import { decodeDividendResearch } from '../features/equity/dividend-research'
import { equityData } from '../features/equity/contracts'
import { displayFund } from '../features/equity/fund-names'
import { readEnvelope } from '../features/read/contracts'
import { intervalPosition } from '../features/read/interval'
import { amount, explain, percent } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControlsComponent>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/equity/'), 'asset-read-v1', equityData), { key: 'equity:overview', transport: client })
const tab = ref('holdings'), tabs = [{value:'holdings',name:'持仓'}, {value:'dca',name:'定投计划'}, {value:'pool',name:'基金池'}]
const identities = useResource(async () => decodeDividendResearch(await client.request('/api/v1/equity/dividend-research/')), { key: 'equity:dividend-research', transport: client })
const holdingIndex = ref('ALL')
const indexByCode = computed(() => new Map((identities.value.value?.records ?? []).flatMap(row => row.shares.map(share => [share.code, row.index_code] as const))))
const indexOptions = computed(() => (identities.value.value?.methods ?? []).filter(row => cnyHoldings.value.some(h => indexByCode.value.get(h.asset_code ?? '') === row.index_code)))
const pageSize = 10
const holdingBucket = ref('ALL'), holdingOffset = ref(0)
const holdingBuckets = [{ value: 'ALL', name: '全部类别' }, { value: 'sp500', name: '标普500' },
  { value: 'nasdaq100', name: '纳斯达克100' }, { value: 'china_low_vol_dividend', name: 'A股红利' }]
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
const allocationBands = computed(() => holdingBuckets.slice(1).map(item => {
  const weight = data.value?.bucket_weights[item.value]?.value
  const target = data.value?.target_ranges[item.value]
  const position = intervalPosition(weight, target)
  const direction = position?.direction ?? 'UNKNOWN'
  const label = { LOW: '偏低', HIGH: '偏高', WITHIN: '达标', UNKNOWN: '待核验' }[direction]
  const distance = position && position.direction !== 'WITHIN' ? percent(position.distance, 2) + ' 个百分点' : null
  const description = distance ? (direction === 'LOW' ? '低于目标下限' : '高于目标上限') + ' ' + distance
    : position ? '处于目标区间内' : '区间偏离待核验'
  return { ...item, weight, target, direction, status: distance ? `${label} ${distance}` : label, description }
}))
const cnyHoldings = computed(() => (data.value?.holdings ?? []).filter(row => displayFund(row.asset_code)))
const cnyPlans = computed(() => (data.value?.dca_plans ?? []).filter(row => displayFund(row.fund_code)
  && !data.value?.holdings.some(h => h.holding_id === row.holding_id && !displayFund(h.asset_code))))
const filteredHoldings = computed(() => cnyHoldings.value.filter(row => (holdingBucket.value === 'ALL' || row.classification === holdingBucket.value) && (holdingBucket.value !== 'china_low_vol_dividend' || holdingIndex.value === 'ALL' || (holdingIndex.value === 'UNKNOWN' ? !indexByCode.value.has(row.asset_code ?? '') : indexByCode.value.get(row.asset_code ?? '') === holdingIndex.value))))
const visibleHoldings = computed(() => filteredHoldings.value.slice(holdingOffset.value, holdingOffset.value + pageSize))
watch([holdingBucket, holdingIndex], () => { holdingOffset.value = 0 })
watch(filteredHoldings, rows => { if (data.value && holdingOffset.value >= rows.length) holdingOffset.value = 0 })
const { checkView, riskError, riskBusy, purchaseGaps, refreshChecks, refresh: refreshEvidence } = useFundEvidence(client, value)
async function refresh() { await Promise.all([page.refresh(), refreshEvidence()]) }
const refreshAfterSave = usePostSaveRefresh(refresh, () => value.value?.data_generation, client)
useAutoRefresh(refresh, () => page.busy.value)
</script>
<template><div class="read-page asset-page investment-page">
  <InvestmentDate :date="value?.valuation_date" />
  <MarketReferenceCards group="equity" :transport="client" />
  <section v-if="data" class="common-card equity-allocation"><h2>股票分类占比与目标</h2>
<dl class="allocation-bands">
    <div v-for="item in allocationBands" :key="item.value" :data-deviation="item.direction">
      <dt>{{ item.name }}</dt><dd :title="item.description">
      <div class="band-reading">
        <strong :data-empty="item.weight == null || undefined">{{ amount(item.weight, 'fraction', 2) }}</strong>
        <span class="band-status">{{ item.status }}</span>
      </div>
      <div class="allocation-track" aria-hidden="true">
        <i v-if="item.target?.lower != null && item.target?.upper != null" :style="{ left: Number(item.target.lower) * 100 + '%', width: (Number(item.target.upper) - Number(item.target.lower)) * 100 + '%' }"></i>
        <b v-if="item.weight != null" :style="{ left: Number(item.weight) * 100 + '%' }"></b>
      </div>
      <small>目标 {{ item.target ? explain(item.target, 'fraction') : '未设置' }}</small></dd>
    </div>
  </dl></section>
  <AssetTabs v-model="tab" :items="tabs" />
  <ManualControls ref="manual" contextual module="equity" :transport="client" :assessment="value" @saved="(_, generation) => refreshAfterSave(undefined, generation)" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <div v-show="tab === 'holdings'" data-panel="holdings" role="tabpanel" class="asset-panel">
    <section v-if="!data" class="common-card">
      <div class="entry-toolbar"><button type="button" class="add-entry" aria-label="添加持仓" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
      <p class="read-note">持仓列表和指标在取得可用估值后展示。可先录入持仓事实。</p>
    </section>
    <template v-else>
    <section class="common-card" aria-label="股票持仓摘要">
      <div class="metric-grid four">
        <MetricValue compact label="股票市值" :metric="data.market_value"
          :delta="data.previous_day_delta?.equity" :delta-date="data.previous_day_delta?.business_date" />
        <MetricValue compact label="总成本" :metric="data.total_cost" />
        <MetricValue compact signed label="浮动盈亏" :metric="data.unrealized_pl" />
        <MetricValue compact signed label="浮动收益率" :metric="data.unrealized_return" :decimals="2" />
      </div>
    </section>
    <section class="common-card"><div class="entry-toolbar"><div class="read-actions filter-choices holding-filters">
        <div class="holding-category-options" role="group" aria-label="持仓基金类别筛选">
          <button v-for="option in holdingBuckets" :key="option.value" type="button"
            :aria-pressed="holdingBucket === option.value" @click="holdingBucket = option.value">{{ option.name }}</button>
        </div>
        <label v-if="holdingBucket === 'china_low_vol_dividend'">跟踪指数 <select v-model="holdingIndex" aria-label="红利持仓跟踪指数"><option value="ALL">全部跟踪指数</option><option v-for="item in indexOptions" :key="item.index_code" :value="item.index_code">{{ item.index_name }}</option><option value="UNKNOWN">指数待核验</option></select></label>
      </div><button type="button" class="add-entry" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
      <p v-if="data.holdings.length && !filteredHoldings.length" class="read-empty">该基金类别暂无持仓。</p>
      <HoldingsTable v-else compact hide-classification :rows="visibleHoldings" :purchase-gaps="purchaseGaps" @manage="manual?.manageHolding($event)" />
      <div v-if="filteredHoldings.length > pageSize" class="read-actions" aria-label="持仓基金分页">
        <button type="button" :disabled="holdingOffset === 0" @click="holdingOffset -= pageSize">上一页</button>
        <span>第 {{ Math.floor(holdingOffset / pageSize) + 1 }} 页 · 共 {{ filteredHoldings.length }} 只基金</span>
        <button type="button" :disabled="holdingOffset + pageSize >= filteredHoldings.length" @click="holdingOffset += pageSize">下一页</button>
      </div>
    </section>
    </template>
    <div v-if="riskError && cnyHoldings.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
  </div>
  <div v-show="tab === 'dca'" data-panel="dca" role="tabpanel" class="asset-panel">
    <section class="common-card">
      <template v-if="!data">
        <div class="entry-toolbar"><button type="button" class="add-entry" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></div>
        <p class="read-note">可先录入定投计划，列表在取得可用估值后展示。</p>
      </template>
      <DcaTable v-else editable :purchase-gaps="purchaseGaps" :rows="cnyPlans" :holdings="cnyHoldings" @edit="manual?.editDca($event)" @remove="manual?.removeDca($event)" ><template #actions><button type="button" class="add-entry" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></template></DcaTable>
    </section>
    <div v-if="riskError && cnyPlans.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
    <FundChecks module="equity" section="dca" :view="checkView" @retry="refreshChecks" />
  </div>
  <div v-if="value || tab === 'pool'" v-show="tab === 'pool'" data-panel="pool" role="tabpanel">
    <FundPool :transport="client" :context="value ?? undefined" :active="tab === 'pool'" />
  </div>
</div></template>
<style scoped>
.holding-filters { min-width: 0; max-width: 100%; }
.holding-category-options { display: flex; gap: 4px; max-width: 100%; overflow-x: auto; padding: 2px; }
.holding-category-options > button { flex: none; white-space: nowrap; }
.holding-category-options > button:focus-visible { outline-offset: -2px; }
.holding-filters label, .holding-filters select { min-width: 0; }
@media (max-width: 650px) {
  :deep(.market-reference-price > small:not(.reference-date)) { display: inline-block; white-space: nowrap; }
}
</style>
