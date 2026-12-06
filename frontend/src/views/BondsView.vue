<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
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
import { maturityBand, maturityBandNames } from '../features/bonds/maturity-bands'
import type ManualControlsComponent from '../features/read/ManualControls.vue'
const ManualControls = defineAsyncComponent(() => import('../features/read/ManualControls.vue'))
import { bondsData, cashflowsData } from '../features/bonds/contracts'
import { bondTypeFilters, useBondQuotes } from '../features/bonds/quotes'
import { readEnvelope, sameRun, pagination } from '../features/read/contracts'
import { record } from '../features/read/decode'
import { amount, deviationTone, fixedDecimal, percent, reason } from '../features/read/format'
import { intervalPosition, ratioPercent } from '../features/read/interval'
import { problem, useResource, type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import '../features/read/asset-bento.css'
const props=defineProps<{transport?:ReadTransport}>(), client=props.transport??api
const manual=ref<InstanceType<typeof ManualControlsComponent>>()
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
const tabs=[{value:'holdings',name:'持仓'},{value:'quotes',name:'行情'},{value:'trial',name:'组合试算'}]
const page=useResource(async()=>readEnvelope(await client.request('/api/v1/bonds/'),'asset-read-v1',bondsData), { key: 'bonds:overview', transport: client })
const refreshAfterSave = usePostSaveRefresh(page.refresh, () => page.value.value?.data_generation, client)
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
const bands=computed(()=>data.value?.presentation?.bands??[])
const riskPositions = computed(() => {
  const maturities = new Map(data.value?.holdings.map(row => [row.holding_id, row.maturity_date]))
  return (data.value?.presentation?.positions ?? []).map(row => ({
    ...row, band: maturityBand(maturities.get(row.holding_id), page.value.value?.valuation_date),
  })).sort((a, b) => Number(b.risk_share.value ?? -Infinity) - Number(a.risk_share.value ?? -Infinity))
})
const floating = computed(() => {
  if (!data.value) return null
  const { market_value: market, total_cost: cost } = data.value
  const gap = intervalPosition(market.value, { lower: cost.value, upper: cost.value })
  const value = gap ? (gap.direction === 'LOW' ? '-' : '') + gap.distance : null
  return {
    metric: {
      ...market, metric_key: 'bond_portfolio.unrealized_pl', value,
      state: value === null ? 'NOT_EVALUATED' as const : 'EVALUATED' as const,
      not_evaluated_reason: value === null ? market.not_evaluated_reason ?? cost.not_evaluated_reason : null,
    },
    rate: value !== null && cost.value !== null ? ratioPercent(value, cost.value) : null,
  }
})
const durationGap = computed(() => {
  const target = data.value?.duration_target.value
  const gap = intervalPosition(data.value?.modified_duration.value, { lower: target, upper: target })
  if (!gap) return null
  if (gap.direction === 'WITHIN') return { text: '达标', atTarget: true }
  const distance = fixedDecimal(gap.distance, 2)
  const direction = gap.direction === 'LOW' ? '偏短' : '偏长'
  return { text: `${direction} ${distance === '0.00' ? '< 0.01' : distance} 年`, atTarget: false }
})
function spreadFrom(reference: string | null | undefined) {
  const gap = intervalPosition(data.value?.portfolio_ytm.value, { lower: reference, upper: reference })
  if (!gap) return null
  const percentagePoints = percent(gap.distance)
  const basisPoints = percent(percentagePoints, 0)
  const sign = basisPoints === '0' ? '' : gap.direction === 'LOW' ? '−' : '+'
  return `${sign}${basisPoints} bp`
}
const benchmarkSpread = computed(() => spreadFrom(data.value?.weighted_benchmark.value))
const costSpread = computed(() => spreadFrom(data.value?.cost_xirr.value))
const rateShiftImpact = computed(() => {
  const value = data.value?.dv01.value
  return value == null ? null : percent(value.replace(/^-/, ''), 2)
})
const occupiedBands = computed(() => bands.value.filter(b => b.proportion.value !== null && Number(b.proportion.value) > 0))
const chartableBands = computed(() => bands.value.every(b => b.proportion.value !== null) ? occupiedBands.value : [])
const visibleBands = computed(() => bands.value.filter(b => b.proportion.value === null || Number(b.proportion.value) !== 0))
useAutoRefresh(async()=>{await page.refresh();if(!flow.busy.value)await flow.refresh()},()=>page.busy.value||flow.busy.value)
</script>
<template><div class="read-page asset-page investment-page asset-bento-page">
  <InvestmentDate :date="page.value.value?.valuation_date" />
 <ManualControls ref="manual" contextual module="bond" :transport="client" :assessment="page.value.value" @saved="(_, generation) => refreshAfterSave(undefined, generation)" />
 <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
 <AssetTabs v-model="tab" :items="tabs" />
 <section v-if="!data && tab==='holdings'" class="bento-card asset-card" role="tabpanel" aria-label="持仓">
  <div class="entry-toolbar"><button class="add-entry" type="button" @click="manual?.addHolding()">＋ 添加持仓</button></div>
  <p class="read-note">持仓列表和指标在取得可用估值后展示。可先录入持仓事实。</p>
 </section>
 <template v-if="data">
 <div v-show="tab==='holdings'" class="asset-panel" role="tabpanel" aria-label="持仓">
   <div class="metrics-four bond-metrics asset-kpis">
     <MetricValue class="bento-card" compact label="债券市值" :metric="data.market_value"
       :delta="data.previous_day_delta?.bond" :delta-date="data.previous_day_delta?.business_date"/>
     <MetricValue class="bento-card" compact label="总成本" :metric="data.total_cost"/>
     <MetricValue v-if="floating" class="bento-card" compact signed label="浮动盈亏" :metric="floating.metric">
       <template #secondary><span v-if="floating.rate !== null" class="metric-secondary floating-return" :class="deviationTone(floating.rate)">{{ floating.rate }} %</span></template>
     </MetricValue>
     <MetricValue class="bento-card" compact label="修正久期" :metric="data.modified_duration">
       <template #secondary>
         <span class="metric-secondary" data-reference="duration-target" :data-reference-reason="data.duration_target.not_evaluated_reason">目标久期 {{ amount(data.duration_target.value,'years',2) }}<template v-if="data.duration_target.value === null"> · {{ reason(data.duration_target.not_evaluated_reason) }}</template><template v-if="durationGap"> · <span class="duration-gap" :class="{ 'at-target': durationGap.atTarget }">{{ durationGap.text }}</span></template></span>
       </template>
     </MetricValue>
   </div>
   <div class="bento-card asset-card bond-market-summary">
     <MetricValue compact signed label="成本年化 XIRR" :metric="data.cost_xirr"/>
     <MetricValue compact label="市场组合 YTM" :metric="data.portfolio_ytm">
       <template #secondary><span v-if="costSpread || benchmarkSpread" class="metric-secondary"><template v-if="costSpread">较成本 {{ costSpread }}</template><template v-if="benchmarkSpread">{{ costSpread ? ' · ' : '' }}较基准 {{ benchmarkSpread }}</template></span></template>
     </MetricValue>
     <MetricValue compact label="五类债券加权基准 YTM" :metric="data.weighted_benchmark"
       data-reference="weighted-benchmark" :data-reference-reason="data.weighted_benchmark.not_evaluated_reason ?? data.weighted_benchmark.data_status_reason">
       <template #secondary>
       <span v-if="data.weighted_benchmark.as_of_date" class="metric-secondary">
         <time :datetime="data.weighted_benchmark.as_of_date">{{ data.weighted_benchmark.as_of_date }}</time>
         <span v-if="data.weighted_benchmark.provenance.some(ref => ref.entity_type === 'yield_benchmark_observation')"> · 收盘曲线</span>
       </span>
       <span v-if="data.weighted_benchmark.value !== null && data.weighted_benchmark.data_status === 'STALE' && data.weighted_benchmark.data_status_reason" class="metric-secondary">
         {{ reason(data.weighted_benchmark.data_status_reason) }}
       </span>
       </template>
     </MetricValue>
     <MetricValue compact label="组合 DV01" :metric="data.dv01">
       <template #secondary><span v-if="rateShiftImpact !== null" class="metric-secondary">利率 ±1% 约影响 ±{{ rateShiftImpact }} 元</span></template>
     </MetricValue>
   </div>
  <section class="bento-card asset-card bond-composition analysis-box" aria-labelledby="bond-composition-title">
    <div class="analysis-heading">
      <h2 id="bond-composition-title">期限结构与风险贡献</h2><small>市值分布 · DV01 占比</small>
    </div>
    <div>
      <div v-if="chartableBands.length" class="maturity-stack" aria-hidden="true">
        <span v-for="band in chartableBands" :key="band.key" :data-band="band.key" :style="{ width: Number(band.proportion.value) * 100 + '%' }"></span>
      </div>
      <dl v-if="visibleBands.length" class="maturity-labels">
        <div v-for="band in visibleBands" :key="band.key" class="maturity-pill" :data-band="band.key"><dt>{{ maturityBandNames.get(band.key) ?? band.key }}</dt><dd>{{ amount(band.proportion.value, 'fraction', 2) }}</dd></div>
      </dl>
      <p v-else class="read-empty">当前批次暂无期限结构。</p>
    </div>
    <div class="bond-risk">
      <dl v-if="riskPositions.length" class="risk-breakdown">
        <div v-for="row in riskPositions" :key="row.holding_id" :data-band="row.band?.key">
          <dt>
            <span class="holding-identity bond-identity">
              <strong>{{ bondNames.get(row.code) ?? row.code }}</strong><small v-if="bondNames.has(row.code)">{{ row.code }}</small>
              <span class="maturity-pill">{{ row.band?.label ?? '期限未提供' }}</span>
            </span>
            <span>{{ amount(row.risk_share.value, 'fraction', 2) }}</span>
          </dt>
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
    </div>
  </section>
  <section class="common-card bento-card asset-card"><div class="entry-toolbar">
    <BondFilterRow v-model="holdingType" class="bond-holding-filter" label="持仓债券类型" :options="holdingTypeOptions" />
    <small class="bond-holding-count" role="status">{{ visibleHoldings.length }} 只债券</small>
    <button class="add-entry" type="button" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
   <BondHoldingsTable :rows="visibleHoldings" :names="bondNames" @manage="manual?.manageHolding($event)"/>
  </section>
  <BondCashflowsPanel class="bento-card asset-card bond-cashflows" :flows="data.flows" :flow-busy="flow.busy.value" :flow-error="data.flowProblem"
   :flow-received-at="flow.receivedAt.value" :holdings="data.holdings" :bond-names="bondNames" :valuation-date="page.value.value?.valuation_date"
   @retry="flow.refresh" @rollover="openRollover" />
 </div>
 </template>
 <BondQuotesPanel v-show="tab==='quotes'" :transport="client" :quotes="quotes" role="tabpanel" aria-label="行情"/>
 <div v-show="tab==='trial'" ref="trialPanel" role="tabpanel" aria-label="组合试算" tabindex="-1">
  <BondPortfolioTrial :transport="client" :active="tab === 'trial'" :rollover-draft="rolloverDraft" @clear-rollover="rolloverDraft = null" />
 </div>

</div></template>
<style scoped>
.read-page.investment-page .bond-market-summary {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px 20px;
}
.floating-return.positive { color: var(--pam-success); }
.floating-return.negative { color: var(--pam-danger); }
.read-page.investment-page .bond-composition { grid-template-columns: minmax(0, 1fr) minmax(0, 1.75fr); gap: 12px 20px; }
.bond-composition .analysis-heading { grid-column: 1 / -1; }
.bond-composition {
  --band-color: var(--pam-accent-border);
}
.bond-composition [data-band="UP_TO_ONE"] { --band-color: #71958b; }
.bond-composition [data-band="ONE_TO_THREE"] { --band-color: #748fa9; }
.bond-composition [data-band="THREE_TO_FIVE"] { --band-color: #9a9362; }
.bond-composition [data-band="FIVE_TO_SEVEN"] { --band-color: #ae826c; }
.bond-composition [data-band="SEVEN_TO_TEN"] { --band-color: #a67e92; }
.bond-composition [data-band="OVER_TEN"] { --band-color: #8880aa; }
.bond-composition .analysis-heading { flex-wrap: wrap; gap: 4px 9px; }
.bond-composition .maturity-stack { margin-block: 10px 8px; }
.bond-composition .maturity-stack > span { background: var(--band-color); }
.bond-composition .maturity-labels { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.bond-composition .maturity-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border: 1px solid color-mix(in srgb, var(--band-color) 65%, transparent);
  border-radius: 999px;
  background: color-mix(in srgb, var(--band-color) 15%, transparent);
  color: var(--pam-text);
  font-size: 11px;
  white-space: nowrap;
}
.maturity-pill::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--band-color);
}
.bond-composition .bond-identity .maturity-pill { display: inline-flex; padding: 0 6px; font-weight: 500; }
.bond-risk { min-width: 0; padding-inline-start: 16px; border-inline-start: 1px solid var(--pam-border-soft); }
.bond-composition .risk-breakdown { margin: 0; }
.bond-composition .risk-breakdown > div { padding: 0; border: 0; }
.risk-breakdown progress { appearance: none; border: 0; background: var(--pam-inset); color: var(--band-color); }
.risk-breakdown progress::-webkit-progress-bar { background: var(--pam-inset); }
.risk-breakdown progress::-webkit-progress-value { background: var(--band-color); }
.risk-breakdown progress::-moz-progress-bar { background: var(--band-color); }
.bond-composition .read-empty { margin-block: 6px 0; }
.duration-gap { color: var(--pam-warning); font-variant-numeric: tabular-nums; }
.duration-gap.at-target { color: var(--pam-success); }
@media (max-width: 650px) {
  .read-page.investment-page :is(.metrics-four, .bond-market-summary) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    row-gap: 12px;
  }
  .read-page.investment-page .bond-composition { grid-template-columns: minmax(0, 1fr); }
  .bond-risk { padding: 10px 0 0; border-inline-start: 0; border-block-start: 1px solid var(--pam-border-soft); }
  .bond-cashflows :deep(.flow-timeline .flow-payments) { overflow: visible; }
  .bond-cashflows :deep(.flow-timeline .flow-payments .flow-payment-table) { min-width: 0; display: block; }
  .bond-cashflows :deep(.flow-payment-table thead) {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .bond-cashflows :deep(.flow-payment-table tbody) { display: grid; gap: 8px; }
  .bond-cashflows :deep(.flow-payment-table tbody tr) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, auto);
    align-items: baseline;
    gap: 4px 10px;
    padding: 9px 11px;
    border: 1px solid var(--pam-border-soft);
    border-radius: var(--pam-control-radius);
    background: var(--pam-paper);
  }
  .bond-cashflows :deep(.flow-payment-table tbody tr > *) { padding: 0; border: 0; white-space: normal; }
  .bond-cashflows :deep(.flow-payment-table .bond-identity) { white-space: normal; }
  .bond-cashflows :deep(.flow-payment-table .numeric) { grid-area: 1 / 2; font-weight: 650; }
  .bond-cashflows :deep(.flow-payment-table .numeric::after) { content: ' 元'; font-size: 11px; }
  .bond-cashflows :deep(.flow-payment-table td:nth-child(2)) { color: var(--pam-muted); font-size: 12px; }
  .bond-cashflows :deep(.flow-payment-table td:last-child) { text-align: end; }
  .bond-cashflows :deep(.bond-trial-action) { min-height: 34px; padding: 4px 8px; white-space: normal; }
}
</style>
