<script setup lang="ts">
import { decodeReadiness, fundLabel, pendingLabel } from '../features/equity/fundOverlap'
import { record } from '../features/read/decode'
import FundOverlapPanel from '../features/equity/FundOverlapPanel.vue'
import { routeLocationKey } from 'vue-router'
import { computed, inject, nextTick, ref, watch } from 'vue'
import { api } from '../api/client'
import { reportSum } from '../features/history/presentation'
import { maskMoney } from '../features/theme/privacy'
import { fixedDecimal } from '../features/read/format'
import FundPool from '../features/equity/FundPool.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import FundSummary from '../features/read/FundSummary.vue'
import FundAssetWorkspace from '../features/read/FundAssetWorkspace.vue'
import { useFundWorkspace } from '../features/read/fund-workspace'
import { dividendCatalog } from '../features/read/public-catalog'
import { equityData } from '../features/equity/contracts'
import { displayFund } from '../features/equity/fund-names'
import { intervalPosition } from '../features/read/interval'
import { amount, explain, percent } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const workspace = useFundWorkspace(client, 'equity', equityData)
const { tab, value, data } = workspace
const readiness = useResource(async () =>
  decodeReadiness(record(await client.request('/api/v1/equity/portfolio-disclosures/')).data),
  undefined, { immediate:false })
watch([value, workspace.page.busy], ([current, busy]) => {
  if (!current && !busy && api.state.authenticated !== false) void readiness.refresh()
})
const route = inject(routeLocationKey,null)
watch([() => route?.hash, () => !!value.value], async ([hash,loaded]) => {
  if (hash==='#fund-overlap' && loaded) {
    tab.value='overlap'
    await nextTick()
    document.getElementById('fund-overlap')?.scrollIntoView?.({block:'start'})
  }
},{immediate:true})
const catalog = dividendCatalog(client)
const identities = useResource(catalog.load, {
  key: 'equity:dividend-research', transport: client, restorePublic: catalog.restorePublic, freshForMs: 120_000,
}, { immediate: false })
const holdingIndex = ref('ALL')
const indexByCode = computed(() => new Map((identities.value.value?.records ?? []).flatMap(row => row.shares.map(share => [share.code, row.index_code] as const))))
const indexOptions = computed(() => (identities.value.value?.methods ?? []).filter(row => cnyHoldings.value.some(h => indexByCode.value.get(h.asset_code ?? '') === row.index_code)))
const pageSize = 10
const holdingBucket = ref('ALL'), holdingOffset = ref(0)
const holdingBuckets = [{ value: 'ALL', name: '全部类别' }, { value: 'sp500', name: '标普500' },
  { value: 'nasdaq100', name: '纳斯达克100' }, { value: 'china_low_vol_dividend', name: 'A股红利' }]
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
const needsDividendCatalog = computed(() => holdingBucket.value === 'china_low_vol_dividend'
  || cnyHoldings.value.some(row => row.classification === 'china_low_vol_dividend'))
watch(needsDividendCatalog, needed => { if (needed) void identities.ensure() }, { immediate: true })
const filteredHoldings = computed(() => cnyHoldings.value.filter(row => (holdingBucket.value === 'ALL' || row.classification === holdingBucket.value) && (holdingBucket.value !== 'china_low_vol_dividend' || holdingIndex.value === 'ALL' || (holdingIndex.value === 'UNKNOWN' ? !indexByCode.value.has(row.asset_code ?? '') : indexByCode.value.get(row.asset_code ?? '') === holdingIndex.value))))
function subtotal(key: 'market_value' | 'unrealized_pl') {
  const sum = reportSum(filteredHoldings.value.map(row => row[key]?.value))
  return sum === null ? '数据不全' : maskMoney(fixedDecimal(sum)) + ' 元'
}
const visibleHoldings = computed(() => filteredHoldings.value.slice(holdingOffset.value, holdingOffset.value + pageSize))
watch([holdingBucket, holdingIndex], () => { holdingOffset.value = 0 })
watch(filteredHoldings, rows => { if (data.value && holdingOffset.value >= rows.length) holdingOffset.value = 0 })
</script>
<template>
  <section v-if="!value && tab==='holdings' && readiness.value.value?.pending_holdings.length"
    id="fund-overlap" class="bento-card asset-card" role="status">
    <h2>持仓基金披露进度</h2>
    <p v-for="row in readiness.value.value.pending_holdings" :key="row.share_code">
      <strong>{{ fundLabel(row.share_code) }}</strong>
      · {{ pendingLabel(row) }}
    </p>
  </section>
  <FundAssetWorkspace hide-summary class="equity-page" module="equity" :client="client" :workspace="workspace" name="股票"
    :holdings="cnyHoldings" :plans="data ? cnyPlans : undefined">
    <template #overview>
      <FundSummary v-if="data" :data="data" module="equity" name="股票" />
      <section v-if="data" class="bento-card asset-card equity-allocation"><h2>股票分类占比与目标</h2>
    <dl class="allocation-bands">
        <div v-for="item in allocationBands" :key="item.value" :data-deviation="item.direction">
          <dt><button type="button" :aria-label="'筛选持仓：' + item.name" :aria-pressed="holdingBucket === item.value"
            @click="tab = 'holdings'; holdingBucket = holdingBucket === item.value ? 'ALL' : item.value">{{ item.name }}</button></dt><dd :title="item.description">
          <div class="band-reading">
            <strong :data-empty="item.weight == null || undefined">{{ amount(item.weight, 'fraction', 2) }}</strong>
            <span class="band-status">{{ item.status }}</span>
          </div>
          <div class="allocation-track" aria-hidden="true">
            <i v-if="item.target?.lower != null && item.target?.upper != null" :style="{ left: percent(item.target.lower) + '%', right: 'calc(100% - ' + percent(item.target.upper) + '%)' }"></i>
            <b v-if="item.weight != null" :style="{ left: percent(item.weight) + '%' }"></b>
          </div>
          <small>目标 {{ item.target ? explain(item.target, 'fraction') : '未设置' }}</small></dd>
        </div>
      </dl></section>
      <div id="equity-panel-overlap" v-show="tab === 'overlap'"
        role="tabpanel" aria-labelledby="equity-tab-overlap">
      <FundOverlapPanel v-if="value" id="fund-overlap" :client="client" :run-id="value?.run_id ?? null" :valuation-date="value?.valuation_date ?? null" />
      </div>
    </template>
    <template #holding-filters>
      <div class="read-actions filter-choices holding-filters">
        <div class="holding-category-options pam-chips" role="group" aria-label="持仓基金类别筛选">
          <button class="pam-chip" v-for="option in holdingBuckets" :key="option.value" type="button"
            :aria-pressed="holdingBucket === option.value" @click="holdingBucket = option.value">{{ option.name }}</button>
        </div>
        <label v-if="holdingBucket === 'china_low_vol_dividend'">跟踪指数 <select v-model="holdingIndex" aria-label="红利持仓跟踪指数"><option value="ALL">全部跟踪指数</option><option v-for="item in indexOptions" :key="item.index_code" :value="item.index_code">{{ item.index_name }}</option><option value="UNKNOWN">指数待核验</option></select></label>
      </div>
    </template>
    <template #holding-rows="{ purchaseGaps, manage, manageDisabled }">
      <p v-if="holdingBucket === 'china_low_vol_dividend' && identities.error.value" role="alert">
        红利跟踪指数读取失败 <button type="button" @click="identities.refresh()">重试</button>
      </p>
      <p v-if="data" role="status">
        <span class="subtotal-count">筛选结果 {{ filteredHoldings.length }} 只</span><span class="subtotal-metrics"><span class="subtotal-separator"> · </span>市值小计 {{ subtotal('market_value') }} · 浮动盈亏小计 {{ subtotal('unrealized_pl') }}</span>
      </p>
      <p v-if="data?.holdings.length && !filteredHoldings.length" class="read-empty">该基金类别暂无持仓。</p>
      <HoldingsTable v-else compact hide-classification :rows="visibleHoldings" :manage-disabled="manageDisabled" :purchase-gaps="purchaseGaps" @manage="manage($event)" />
      <div v-if="filteredHoldings.length > pageSize" class="read-actions" aria-label="持仓基金分页">
        <button type="button" :disabled="holdingOffset === 0" @click="holdingOffset -= pageSize">上一页</button>
        <span>第 {{ Math.floor(holdingOffset / pageSize) + 1 }} 页 · 共 {{ filteredHoldings.length }} 只基金</span>
        <button type="button" :disabled="holdingOffset + pageSize >= filteredHoldings.length" @click="holdingOffset += pageSize">下一页</button>
      </div>
    </template>
    <template #pool>
      <div v-show="tab === 'pool'" data-panel="pool" role="tabpanel">
        <FundPool :transport="client" :context="value ?? undefined" :active="tab === 'pool'" />
      </div>
    </template>
  </FundAssetWorkspace>
</template>
