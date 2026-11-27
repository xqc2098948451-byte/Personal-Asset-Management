<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { api } from '../api/client'
import AssetTabs from '../components/AssetTabs.vue'
import InvestmentDate from '../components/InvestmentDate.vue'
import MetricValue from '../components/MetricValue.vue'
import BondCashflowsPanel from '../features/bonds/BondCashflowsPanel.vue'
import BondFilterRow from '../features/bonds/BondFilterRow.vue'
import BondPortfolioTrial from '../features/bonds/BondPortfolioTrial.vue'
import BondQuotesPanel from '../features/bonds/BondQuotesPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import BondHoldingsTable from '../features/bonds/BondHoldingsTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { bondsData, cashflowsData } from '../features/bonds/contracts'
import { bondTypeFilters, useBondQuotes } from '../features/bonds/quotes'
import { readEnvelope, sameRun, pagination } from '../features/read/contracts'
import { record } from '../features/read/decode'
import { amount, fixedDecimal, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { problem, useResource, type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
const props=defineProps<{transport?:ReadTransport}>(), client=props.transport??api
const manual=ref<InstanceType<typeof ManualControls>>()
const tab=ref('holdings'),holdingType=ref('ALL')
const rolloverDraft = ref<InstanceType<typeof BondPortfolioTrial>['$props']['rolloverDraft']>(null)
const trialPanel = ref<HTMLElement>()
async function openRollover(draft: NonNullable<typeof rolloverDraft.value>) {
  rolloverDraft.value = draft
  tab.value = 'trial'
  await nextTick()
  trialPanel.value?.focus()
}
watch(() => api.state.sessionEpoch, () => { rolloverDraft.value = null }, { flush: 'sync' })
const tabs=[{value:'holdings',name:'持仓'},{value:'quotes',name:'行情'},{value:'trial',name:'组合试算'},{value:'cashflows',name:'现金流'}]
const page=useResource(async()=>readEnvelope(await client.request('/api/v1/bonds/'),'asset-read-v1',bondsData), { key: 'bonds:overview', transport: client })
const quotes = useBondQuotes(client)
const bondNames = computed(() => new Map((quotes.value.value?.data ?? [])
  .filter(row => row.name.trim())
  .map(row => [row.instrument_code, row.name.trim()])))
const flow=useResource(async()=>{
  const bond=page.value.value
  if(!bond)return null
  const raw=await client.request('/api/v1/bonds/cashflows/?limit=50&offset=0')
  const first=readEnvelope(raw,'asset-read-v1',cashflowsData), pages=pagination(record(raw).pagination)
  sameRun(bond,first)
  if(pages.count>20000||pages.offset!==0||pages.limit!==50)throw new Error('INVALID_CASHFLOW_PAGE')
  const rows=[...first.data.cashflows]
  while(rows.length<pages.count){
    const nextRaw=await client.request(`/api/v1/bonds/cashflows/?limit=50&offset=${rows.length}`)
    const next=readEnvelope(nextRaw,'asset-read-v1',cashflowsData), position=pagination(record(nextRaw).pagination)
    sameRun(bond,next)
    if(!next.data.cashflows.length||position.count!==pages.count||position.offset!==rows.length)throw new Error('INCONSISTENT_CASHFLOW_PAGE')
    rows.push(...next.data.cashflows)
  }
  if(rows.length!==pages.count)throw new Error('INVALID_CASHFLOW_PAGE')
  return {...first,data:{...first.data,cashflows:rows}}
}, { key: () => page.value.value ? `bonds:cashflows:${page.value.value.run_id}:${page.value.value.data_generation}` : '', transport: client })
const data=computed(()=>{
  if(!page.value.value)return undefined
  let flows=flow.value.value?.data??null,flowProblem=flow.error.value
  if(flow.value.value)try{sameRun(page.value.value,flow.value.value)}catch(cause){flows=null;flowProblem=problem(cause)}
  return {...page.value.value.data,flows,flowProblem}
})
const visibleHoldings=computed(()=>(data.value?.holdings??[]).filter(r=>holdingType.value==='ALL'||(holdingType.value==='UNKNOWN'?!r.bond_type:r.bond_type===holdingType.value)))
const holdingTypeOptions = computed(() => data.value?.holdings.some(row => !row.bond_type)
  ? [...bondTypeFilters, { value: 'UNKNOWN', name: '类型待核验' }] : bondTypeFilters)
const bandNames:Record<string,string>={UP_TO_ONE:'1年及以内',ONE_TO_THREE:'1–3年',THREE_TO_FIVE:'3–5年',FIVE_TO_SEVEN:'5–7年',SEVEN_TO_TEN:'7–10年',OVER_TEN:'10年以上'}
const bands=computed(()=>data.value?.presentation?.bands??[])
const durationGap = computed(() => {
  const target = data.value?.duration_target.value
  const gap = intervalPosition(data.value?.modified_duration.value, { lower: target, upper: target })
  if (!gap) return null
  if (gap.direction === 'WITHIN') return { text: '达标', atTarget: true }
  const distance = fixedDecimal(gap.distance, 2)
  const direction = gap.direction === 'LOW' ? '偏短' : '偏长'
  return { text: `${direction} ${distance === '0.00' ? '< 0.01' : distance} 年`, atTarget: false }
})
const occupiedBands = computed(() => bands.value.filter(b => b.proportion.value !== null && Number(b.proportion.value) > 0))
const chartableBands = computed(() => bands.value.every(b => b.proportion.value !== null) ? occupiedBands.value : [])
const visibleBands = computed(() => bands.value.filter(b => b.proportion.value === null || Number(b.proportion.value) !== 0))
useAutoRefresh(async()=>{await page.refresh();if(!flow.busy.value)await flow.refresh()},()=>page.busy.value||flow.busy.value)
</script>
<template><div class="read-page asset-page investment-page">
  <InvestmentDate :date="page.value.value?.valuation_date" />
 <ManualControls ref="manual" contextual module="bond" :transport="client" :assessment="page.value.value" @saved="page.refresh" />
 <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
 <AssetTabs v-model="tab" :items="tabs" />
 <section v-if="!data && tab==='holdings'" class="common-card" role="tabpanel" aria-label="持仓">
  <div class="entry-toolbar"><button class="add-entry" type="button" @click="manual?.addHolding()">＋ 添加持仓</button></div>
  <p class="read-note">持仓列表和指标在取得可用估值后展示。可先录入持仓事实。</p>
 </section>
 <template v-if="data">
 <div v-show="tab==='holdings'" role="tabpanel" aria-label="持仓">
  <section class="common-card">
   <div class="metrics-four"><MetricValue compact label="债券市值" :metric="data.market_value"/><MetricValue compact label="持仓面额" :metric="data.face_amount"/><MetricValue compact label="总成本" :metric="data.total_cost"/><MetricValue compact signed label="成本年化 XIRR" :metric="data.cost_xirr"/></div>
   <div class="bond-market-summary">
     <div>
       <MetricValue compact label="市场组合 YTM" :metric="data.portfolio_ytm"/>
       <small data-reference="weighted-benchmark" :data-reference-reason="data.weighted_benchmark.not_evaluated_reason ?? data.weighted_benchmark.data_status_reason">
         五类债券加权基准 YTM {{ amount(data.weighted_benchmark.value,'fraction',2) }}
         <template v-if="data.weighted_benchmark.as_of_date"> · <time :datetime="data.weighted_benchmark.as_of_date">{{ data.weighted_benchmark.as_of_date }}</time></template>
         <span v-if="data.weighted_benchmark.provenance.some(ref => ref.entity_type === 'yield_benchmark_observation')" class="benchmark-source">来源：五类收盘收益率曲线</span>
         <template v-if="data.weighted_benchmark.value === null"> · {{ reason(data.weighted_benchmark.not_evaluated_reason) }}</template>
         <template v-else-if="data.weighted_benchmark.data_status === 'STALE' && data.weighted_benchmark.data_status_reason"> · {{ reason(data.weighted_benchmark.data_status_reason) }}</template>
       </small>
     </div>
     <div>
       <MetricValue compact label="修正久期" :metric="data.modified_duration"/>
       <small data-reference="duration-target" :data-reference-reason="data.duration_target.not_evaluated_reason">目标久期 {{ amount(data.duration_target.value,'years',2) }}<template v-if="data.duration_target.value === null"> · {{ reason(data.duration_target.not_evaluated_reason) }}</template><template v-if="durationGap"> · <span class="duration-gap" :class="{ 'at-target': durationGap.atTarget }">{{ durationGap.text }}</span></template></small>
     </div>
     <MetricValue compact label="组合 DV01" :metric="data.dv01"/>
   </div>
  </section>
  <section class="common-card bond-composition">
    <section class="analysis-box">
      <h2>期限结构</h2>
      <div v-if="chartableBands.length" class="maturity-stack" aria-hidden="true">
        <span v-for="band in chartableBands" :key="band.key" :data-band="band.key" :style="{ width: Number(band.proportion.value) * 100 + '%' }"></span>
      </div>
      <dl v-if="visibleBands.length" class="maturity-labels">
        <div v-for="band in visibleBands" :key="band.key"><dt>{{ bandNames[band.key] ?? band.key }}</dt><dd>{{ amount(band.proportion.value, 'fraction', 2) }}</dd></div>
      </dl>
      <p v-else class="read-empty">当前批次暂无期限结构。</p>
    </section>
    <section class="analysis-box"><div class="analysis-heading"><h2>风险贡献</h2><small>占组合 DV01</small></div>
      <dl v-if="data.presentation?.positions.length" class="risk-breakdown">
        <div v-for="row in data.presentation.positions" :key="row.holding_id">
          <dt><span class="holding-identity bond-identity"><strong>{{ bondNames.get(row.code) ?? row.code }}</strong><small v-if="bondNames.has(row.code)">{{ row.code }}</small></span><span>{{ amount(row.risk_share.value, 'fraction', 2) }}</span></dt>
          <dd>
            <div class="risk-metrics">
              <span>久期贡献 {{ amount(row.duration_contribution.value, 'years', 2) }}</span>
              <span>DV01 {{ row.dv01.value === null ? '—' : fixedDecimal(row.dv01.value, 2) }} 元 / bp</span>
            </div>
            <progress v-if="row.risk_share.value !== null && Number(row.risk_share.value) >= 0 && Number(row.risk_share.value) <= 1"
              max="100" :value="Number(row.risk_share.value) * 100" :aria-label="row.code + ' 风险占比'"></progress>
          </dd>
        </div>
      </dl>
      <p v-else class="read-empty">当前批次暂无风险贡献。</p>
    </section>
  </section>
  <section class="common-card"><div class="entry-toolbar">
    <BondFilterRow v-model="holdingType" class="bond-holding-filter" label="持仓债券类型" :options="holdingTypeOptions" />
    <small class="bond-holding-count" role="status">{{ visibleHoldings.length }} 只债券</small>
    <button class="add-entry" type="button" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
   <BondHoldingsTable :rows="visibleHoldings" :names="bondNames" @manage="manual?.manageHolding($event)"/>
  </section>
 </div>
 <BondCashflowsPanel v-show="tab==='cashflows'" :flows="data.flows" :flow-busy="flow.busy.value" :flow-error="data.flowProblem"
   :flow-received-at="flow.receivedAt.value" :holdings="data.holdings" :bond-names="bondNames" :valuation-date="page.value.value?.valuation_date"
   @retry="flow.refresh" @rollover="openRollover" />
 </template>
 <BondQuotesPanel v-show="tab==='quotes'" :transport="client" :quotes="quotes" role="tabpanel" aria-label="行情"/>
 <div v-show="tab==='trial'" ref="trialPanel" role="tabpanel" aria-label="组合试算" tabindex="-1">
  <BondPortfolioTrial :transport="client" :active="tab === 'trial'" :rollover-draft="rolloverDraft" @clear-rollover="rolloverDraft = null" />
 </div>

</div></template>
<style scoped>
.duration-gap { color: var(--pam-warning); font-variant-numeric: tabular-nums; }
.duration-gap.at-target { color: var(--pam-success); }
</style>
