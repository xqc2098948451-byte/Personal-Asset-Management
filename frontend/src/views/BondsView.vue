<script setup lang="ts">
import { maskMoney } from '../features/theme/privacy'
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { api } from '../api/client'
import { defaultBondBank, isBondBankCode, type BondBankCode } from '../api/bond-banks'
import AssetTabs from '../components/AssetTabs.vue'
import InvestmentDate from '../components/InvestmentDate.vue'
import MetricValue from '../components/MetricValue.vue'
import HoldingCashflowsPanel from '../features/bonds/HoldingCashflowsPanel.vue'
import BondFilterRow from '../features/bonds/BondFilterRow.vue'
import BondPortfolioTrial from '../features/bonds/BondPortfolioTrial.vue'
import BondQuotesPanel from '../features/bonds/BondQuotesPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import BondHoldingsTable from '../features/bonds/BondHoldingsTable.vue'
import { maturityBand, maturityBandNames } from '../features/bonds/maturity-bands'
import type ManualControlsComponent from '../features/read/ManualControls.vue'
const ManualControls = defineAsyncComponent(() => import('../features/read/ManualControls.vue'))
import { bondPortfolioData } from '../features/bonds/contracts'
import { bondTypeFilters, useBondQuotes } from '../features/bonds/quotes'
import { readEnvelope, sameRun } from '../features/read/contracts'
import { readCashflows } from '../features/bonds/read-cashflows'
import { amount, deviationTone, fixedDecimal, percent, reason } from '../features/read/format'
import { intervalPosition, ratioPercent } from '../features/read/interval'
import { problem, useResource, type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import '../features/read/asset-bento.css'
const props=defineProps<{transport?:ReadTransport}>(), client=props.transport??api
const manual=ref<InstanceType<typeof ManualControlsComponent>>()
const expandedName = ref<string | null>(null)
const tab=ref('holdings'),holdingType=ref('ALL')
const rolloverDraft = ref<InstanceType<typeof BondPortfolioTrial>['$props']['rolloverDraft']>(null)
const trialVisited = ref(false)
watch(tab, value => { if (value === 'trial') trialVisited.value = true })
const trialPanel = ref<HTMLElement>()
async function openRollover(draft: NonNullable<typeof rolloverDraft.value>) {
  rolloverDraft.value = draft
  tab.value = 'trial'
  await nextTick()
  trialPanel.value?.focus()
}
watch(() => api.state.sessionEpoch, () => { rolloverDraft.value = null }, { flush: 'sync' })
const tabs=[{value:'holdings',name:'持仓'},{value:'cashflow',name:'现金流'},{value:'quotes',name:'行情'},{value:'trial',name:'组合试算'}]
const page=useResource(async()=>readEnvelope(await client.request('/api/v1/bonds/'),'asset-read-v1',bondPortfolioData), { key: 'bonds:overview', transport: client })
const refreshAfterSave = usePostSaveRefresh(page.refresh, () => page.value.value?.data_generation, client)
const quoteBank = ref<BondBankCode | 'ALL'>(defaultBondBank)
const holdingNames = useBondQuotes(client)
const otherBank = useBondQuotes(client, () => quoteBank.value === defaultBondBank ? null : quoteBank.value)
const quotes = computed(() => quoteBank.value === defaultBondBank ? holdingNames : otherBank)
const sources = computed(() => quoteBank.value === defaultBondBank ? [holdingNames] : [otherBank, holdingNames])
useAutoRefresh(() => Promise.all(sources.value.filter(source => !source.busy.value).map(source => source.refresh())),
  () => sources.value.every(source => source.busy.value), 60_000, () => sources.value.some(source => !!source.error.value))
const bondNames = computed(() => new Map(sources.value.flatMap(source => source.value.value?.data ?? [])
  .filter(row => row.name.trim())
  .map(row => [row.instrument_code, row.name.trim()])))
function selectQuoteBank(value: string) {
  if (value === 'ALL' || isBondBankCode(value)) quoteBank.value = value
}
const flow=useResource(async()=>{
  const bond=page.value.value
  if(!bond)return null
  return readCashflows(client, bond)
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
useAutoRefresh(async()=>{await page.refresh();if(!flow.busy.value)await flow.refresh()},()=>page.busy.value||flow.busy.value, 60_000,
  () => !!(page.error.value || flow.error.value))
</script>
<template><div class="bond-page read-page asset-page investment-page asset-bento-page">
  <InvestmentDate :date="page.value.value?.valuation_date" />
 <template v-if="data">
   <section class="bento-card bond-summary">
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
   <section class="bond-wells bond-composition" aria-label="期限结构与风险贡献">
    <div class="bond-maturity">
      <div class="analysis-heading">
        <h2>期限结构分布</h2><small>市值占比</small>
      </div>
      <div v-if="chartableBands.length" class="maturity-stack" aria-hidden="true">
        <span v-for="band in chartableBands" :key="band.key" :data-band="band.key" :style="{ width: Number(band.proportion.value) * 100 + '%' }"></span>
      </div>
      <dl v-if="visibleBands.length" class="maturity-labels">
        <div v-for="band in visibleBands" :key="band.key" class="maturity-pill" :data-band="band.key"><dt>{{ maturityBandNames.get(band.key) ?? band.key }}</dt><dd>{{ amount(band.proportion.value, 'fraction', 2) }}</dd></div>
      </dl>
      <p v-else class="read-empty">当前批次暂无期限结构。</p>
    </div>
   <div class="bond-market-summary">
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
       <template #secondary><span v-if="rateShiftImpact !== null" class="metric-secondary">利率 ±1% 约影响 ±{{ maskMoney(rateShiftImpact) }} 元</span></template>
     </MetricValue>
   </div>
    <div v-show="tab === 'holdings'" class="bond-risk">
      <div class="analysis-heading"><h2>个券利率风险贡献</h2><small>DV01 占比</small></div>
      <dl v-if="riskPositions.length" class="risk-breakdown">
        <div v-for="row in riskPositions" :key="row.holding_id" :data-band="row.band?.key">
          <dt>
            <span class="holding-identity bond-identity">
              <button class="risk-name" type="button" :aria-expanded="expandedName === row.holding_id"
                @click="expandedName = expandedName === row.holding_id ? null : row.holding_id">
                <strong>{{ bondNames.get(row.code) ?? row.code }}</strong>
              </button>
              <small v-if="bondNames.has(row.code)">{{ row.code }}</small>
              <span class="maturity-pill">{{ row.band?.label ?? '期限未提供' }}</span>
            </span>
            <span>{{ amount(row.risk_share.value, 'fraction', 2) }}</span>
          </dt>
          <dd>
            <div class="risk-metrics">
              <span>久期贡献 <strong>{{ amount(row.duration_contribution.value, 'years', 2) }}</strong></span>
              <span>DV01 <strong>{{ row.dv01.value === null ? '—' : maskMoney(fixedDecimal(row.dv01.value, 2)) }} 元 / bp</strong></span>
            </div>
            <progress v-if="row.risk_share.value !== null && Number(row.risk_share.value) >= 0 && Number(row.risk_share.value) <= 1"
              max="100" :value="Number(row.risk_share.value) * 100" :aria-label="row.code + ' 风险占比'"></progress>
          </dd>
        </div>
      </dl>
      <p v-else class="read-empty">当前批次暂无风险贡献。</p>
    </div>
   </section>
   </section>
 </template>
 <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
 <p class="bond-basis" v-show="tab !== 'quotes'">XIRR 按实际收付日期算年化回报，YTM 按当前全价估算持有到期的年化收益率。DV01 表示收益率变动 0.01 个百分点时市值约变动多少元。卖出价是银行向你买入的价格。<RouterLink to="/strategy?tab=execution#scenario-comparison">查看压力情景</RouterLink></p>
 <AssetTabs id-prefix="bonds" v-model="tab" :items="tabs" />
 <ManualControls ref="manual" contextual module="bond" :transport="client" :assessment="page.value.value" @saved="(_, generation) => refreshAfterSave(undefined, generation)" />
 <section v-if="!data" v-show="tab==='holdings'" id="bonds-panel-holdings" aria-labelledby="bonds-tab-holdings" class="bento-card asset-card" role="tabpanel">
  <div class="entry-toolbar"><button class="add-entry" type="button" :disabled="!manual" @click="manual?.addHolding()">＋ 添加持仓</button></div>
  <p class="read-note">持仓列表和指标在取得可用估值后展示。可先录入持仓事实。</p>
 </section>
 <div id="bonds-panel-cashflow" v-show="tab === 'cashflow'" role="tabpanel" aria-labelledby="bonds-tab-cashflow">
   <p v-if="!data" class="read-empty">取得可用估值后展示现金流。</p>
   <HoldingCashflowsPanel v-else class="bento-card asset-card bond-cashflows" :flows="data.flows" :flow-busy="flow.busy.value" :flow-error="data.flowProblem"
    :flow-received-at="flow.receivedAt.value" :holdings="data.holdings" :bond-names="bondNames" :valuation-date="page.value.value?.valuation_date"
    @retry="flow.refresh" @rollover="openRollover" />
 </div>
 <template v-if="data">
 <div data-panel="holdings" id="bonds-panel-holdings" aria-labelledby="bonds-tab-holdings" v-show="tab==='holdings'" class="asset-panel" role="tabpanel">
  <section class="common-card bento-card asset-card"><div class="entry-toolbar">
    <BondFilterRow v-model="holdingType" class="bond-holding-filter" label="持仓债券类型" :options="holdingTypeOptions" />
    <small class="bond-holding-count" role="status">{{ visibleHoldings.length }} 只债券</small>
    <button class="add-entry" type="button" :disabled="!manual" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
   <BondHoldingsTable :rows="visibleHoldings" :names="bondNames" @manage="manual?.manageHolding($event)"/>
  </section>
 </div>
 </template>
 <BondQuotesPanel data-panel="quotes" id="bonds-panel-quotes" aria-labelledby="bonds-tab-quotes" v-show="tab==='quotes'" :transport="client" :quotes="quotes" :bank="quoteBank" role="tabpanel" @update:bank="selectQuoteBank"/>
 <div data-panel="trial" id="bonds-panel-trial" aria-labelledby="bonds-tab-trial" v-show="tab==='trial'" ref="trialPanel" role="tabpanel" tabindex="-1">
  <BondPortfolioTrial v-if="trialVisited" :transport="client" :active="tab === 'trial'" :rollover-draft="rolloverDraft" @clear-rollover="rolloverDraft = null" />
 </div>

</div></template>
<style scoped>
.floating-return.positive { color: var(--pam-success); }
.floating-return.negative { color: var(--pam-danger); }
.bond-basis { font-size:13px; overflow-wrap:anywhere; margin:4px 0 }
.duration-gap { color: var(--pam-warning); font-variant-numeric: tabular-nums; }
.duration-gap.at-target { color: var(--pam-success); }
.bond-page, .bond-cashflows, [data-panel="quotes"] { container-type:inline-size; }
.risk-name { min-width:0; padding:0; background:transparent; color:inherit; border:0; text-align:left; font:inherit; }
.risk-breakdown .bond-identity { flex-wrap:wrap; white-space:normal; }
.risk-breakdown .bond-identity .risk-name { flex:1 1 100%; }
.risk-name[aria-expanded="false"] strong { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow-wrap:anywhere; }
.risk-breakdown .bond-identity small { padding:2px 6px; border-radius:6px; background:var(--pam-inset); }
.risk-metrics { flex-wrap:wrap; justify-content:flex-end; gap:4px 10px; text-align:right; }
@container (max-width: 980px) {
  .bond-page :deep(.quotes-table) { display:block; min-width:0; width:100%; }
  .bond-page :deep(.quotes-table :is(colgroup, thead th:not([aria-sort]), .quote-name-heading)) { display:none; }
  .bond-page :deep(.quotes-table .quote-code-sort) { display:flex; }
  .bond-page :deep(.quotes-table thead), .bond-page :deep(.quotes-table tbody) { display:grid; gap:10px; }
  .bond-page :deep(.quotes-table thead tr) { display:flex; flex-wrap:wrap; }
  .bond-page :deep(.quotes-table tbody tr) { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); border:1px solid var(--pam-border-soft); border-radius:12px; padding:8px; }
  .bond-page :deep(.quotes-table tbody tr th) { grid-column:1/-1; text-align:left; }
  .bond-page :deep(.quotes-table tbody tr td) { white-space:normal; text-align:right; padding:6px; }
  .bond-page :deep(.quotes-table tbody tr td::before) { display:block; color:var(--pam-muted); font-size:12px; }
  .bond-page :deep(.quotes-table td:nth-child(2)::before) { content:"银行"; }
  .bond-page :deep(.quotes-table td:nth-child(3)::before) { content:"债券类型"; }
  .bond-page :deep(.quotes-table td:nth-child(4)::before) { content:"票面利率"; }
  .bond-page :deep(.quotes-table td:nth-child(5)::before) { content:"剩余期限"; }
  .bond-page :deep(.quotes-table td:nth-child(6)::before) { content:"买入全价（元 / 百元）"; }
  .bond-page :deep(.quotes-table td:nth-child(7)::before) { content:"客户买入 YTM（%）"; }
  .bond-page :deep(.quotes-table td:nth-child(8)::before) { content:"修正久期（年）"; }
  .bond-page :deep(.quotes-table td:nth-child(9)::before) { content:"DV01（元 / 百元 / bp）"; }
  .bond-page :deep(.quotes-table td:nth-child(10)::before) { content:"报价时间（北京）"; }
}
@container (max-width: 800px) {
  .read-page.investment-page .metrics-four {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    row-gap: 12px;
  }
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
  .bond-cashflows :deep(.flow-payment-table .numeric::after) { content: ' 元'; font-size: 12px; }
  .bond-cashflows :deep(.flow-payment-table td:nth-child(2)) { color: var(--pam-muted); font-size: 12px; }
  .bond-cashflows :deep(.flow-payment-table td:last-child) { text-align: end; }
  .bond-cashflows :deep(.bond-trial-action) { min-height: 34px; padding: 4px 8px; white-space: normal; }
}
</style>
