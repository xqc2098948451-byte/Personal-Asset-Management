<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import MarketReferenceCards from '../components/MarketReferenceCards.vue'
import FundPool from '../features/equity/FundPool.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import InvestmentSettlementForm from '../features/finance/InvestmentSettlementForm.vue'
import { equityData } from '../features/equity/contracts'
import { displayFund } from '../features/equity/fund-names'
import { readEnvelope } from '../features/read/contracts'
import { amount, explain, label, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/equity/'), 'asset-read-v1', equityData))
const pageSize = 10
const holdingBucket = ref('ALL'), holdingOffset = ref(0)
const holdingBuckets = [{ value: 'ALL', name: '全部' }, { value: 'sp500', name: '标普500' },
  { value: 'nasdaq100', name: '纳斯达克100' }, { value: 'china_low_vol_dividend', name: '中国低波红利' }]
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
const cnyHoldings = computed(() => (data.value?.holdings ?? []).filter(row => displayFund(row.asset_code)))
const cnyPlans = computed(() => (data.value?.dca_plans ?? []).filter(row => displayFund(row.fund_code)
  && !data.value?.holdings.some(h => h.holding_id === row.holding_id && !displayFund(h.asset_code))))
const filteredHoldings = computed(() => cnyHoldings.value.filter(row => holdingBucket.value === 'ALL' || row.classification === holdingBucket.value))
const visibleHoldings = computed(() => filteredHoldings.value.slice(holdingOffset.value, holdingOffset.value + pageSize))
watch(holdingBucket, () => { holdingOffset.value = 0 })
watch(filteredHoldings, rows => { if (data.value && holdingOffset.value >= rows.length) holdingOffset.value = 0 })
function bucketDistance(name: string): { value: string; hint: string } {
  const position = intervalPosition(data.value?.bucket_weights[name]?.value, data.value?.target_ranges[name])
  if (position) return { value: amount(position.distance, 'fraction', 2),
    hint: position.direction === 'LOW' ? '低于目标下限' : position.direction === 'HIGH' ? '高于目标上限' : '处于目标区间内' }
  const captured = data.value?.deviations.find(row => row.scope === name)
  return { value: amount(captured?.deviation, 'fraction', 2), hint: reason(captured?.reason) }
}
async function refresh() { await page.refresh() }
useAutoRefresh(refresh, () => page.busy.value)
</script>
<template><div class="read-page">
  <MarketReferenceCards group="equity" :transport="client" />
  <ManualControls ref="manual" contextual module="equity" :transport="client" @saved="refresh" />
  <InvestmentSettlementForm module="equity" :transport="client" @saved="refresh" />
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
    <FundPool :transport="client" :context="value" />
  </template>
</div></template>
<style scoped>
.holding-bucket-options { flex-wrap: nowrap; overflow-x: auto; }
.holding-bucket-options > * { flex-shrink: 0; }
</style>
