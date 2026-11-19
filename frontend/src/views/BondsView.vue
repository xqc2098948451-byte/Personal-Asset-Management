<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '../api/client'
import AssetTabs from '../components/AssetTabs.vue'
import MetricValue from '../components/MetricValue.vue'
import BondPortfolioTrial from '../features/bonds/BondPortfolioTrial.vue'
import BondQuotesPanel from '../features/bonds/BondQuotesPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { bondsData, cashflowsData } from '../features/bonds/contracts'
import { bondTypes } from '../features/bonds/quotes'
import { readEnvelope, sameRun, pagination } from '../features/read/contracts'
import { record } from '../features/read/decode'
import { amount, fixedDecimal } from '../features/read/format'
import { problem, useResource, type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
const props=defineProps<{transport?:ReadTransport}>(), client=props.transport??api
const manual=ref<InstanceType<typeof ManualControls>>()
const tab=ref('holdings'),holdingType=ref('ALL')
const tabs=[{value:'holdings',name:'持仓'},{value:'quotes',name:'行情'},{value:'trial',name:'组合试算'},{value:'cashflows',name:'现金流'}]
const page=useResource(async()=>readEnvelope(await client.request('/api/v1/bonds/'),'asset-read-v1',bondsData), { key: 'bonds:overview', transport: client })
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
const bandNames:Record<string,string>={UP_TO_ONE:'1年及以内',ONE_TO_THREE:'1–3年',THREE_TO_FIVE:'3–5年',FIVE_TO_SEVEN:'5–7年',SEVEN_TO_TEN:'7–10年',OVER_TEN:'10年以上'}
const bands=computed(()=>data.value?.presentation?.bands??[])
const groups=computed(()=>{
 const result:{date:string;rows:NonNullable<NonNullable<typeof data.value>['flows']>['cashflows']}[]=[]
 for(const r of [...(data.value?.flows?.cashflows??[])].sort((a,b)=>a.date.localeCompare(b.date)||a.instrument_code.localeCompare(b.instrument_code))){
  const last=result.at(-1);if(last?.date===r.date)last.rows.push(r);else result.push({date:r.date,rows:[r]})
 }
 return result
})
const selectedDate = ref('')
const selectedGroup = computed(() => groups.value.find(group => group.date === selectedDate.value) ?? groups.value[0])
function total(rows:{amount:{value:string|null}}[]){
 if(rows.some(r=>r.amount.value===null))return '未提供'
 const values=rows.map(r=>r.amount.value!),scale=Math.max(0,...values.map(v=>(v.split('.')[1]??'').length))
 const sum=values.reduce((s,v)=>{const [whole,f='']=v.replace('-','').split('.');return s+BigInt(whole+f.padEnd(scale,'0'))*(v.startsWith('-')?-1n:1n)},0n)
 const digits=(sum<0n?-sum:sum).toString().padStart(scale+1,'0')
 return amount(`${sum<0n?'-':''}${scale?digits.slice(0,-scale)+'.'+digits.slice(-scale):digits}`,'CNY',2)
}
useAutoRefresh(async()=>{await page.refresh();if(!flow.busy.value)await flow.refresh()},()=>page.busy.value||flow.busy.value)
</script>
<template><div class="read-page asset-page">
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
   <div class="metrics-four"><MetricValue compact label="债券市值" :metric="data.market_value"/><MetricValue compact label="持仓面额" :metric="data.face_amount"/><MetricValue compact label="总成本" :metric="data.total_cost"/><MetricValue compact label="成本年化 XIRR" :metric="data.cost_xirr"/></div>
   <div class="bond-market-summary"><div><MetricValue compact label="市场组合 YTM" :metric="data.portfolio_ytm"/><small>加权基准 {{ amount(data.weighted_benchmark.value,'fraction',2) }}</small></div><div><MetricValue compact label="修正久期" :metric="data.modified_duration"/><small>目标久期 {{ amount(data.duration_target.value,'years',2) }}</small></div><MetricValue compact label="组合 DV01" :metric="data.dv01"/></div>
  </section>
  <section class="common-card bond-composition"><div><h2>期限结构</h2>
   <div v-for="band in bands" :key="band.key" class="maturity-band"><div><span>{{bandNames[band.key]}}</span><span>{{amount(band.proportion.value,'fraction',2)}}</span></div><div class="maturity-track"><span v-if="band.proportion.value!==null" :style="{width:`${Math.max(0,Math.min(100,Number(band.proportion.value)*100))}%`}"/></div></div>
   <p v-if="!bands.length" class="read-empty">当前批次暂无期限结构。</p>
  </div><div><h2>风险贡献</h2><div class="table-scroll"><table class="risk-contribution"><thead><tr><th>债券</th><th class="numeric">久期贡献 / 年</th><th class="numeric">DV01 / 元·bp⁻¹</th><th class="numeric">风险占比</th></tr></thead><tbody><tr v-for="r in data.presentation?.positions??[]" :key="r.holding_id"><th scope="row">{{r.code}}</th><td class="numeric">{{amount(r.duration_contribution.value,'years',2)}}</td><td class="numeric">{{r.dv01.value===null?'—':fixedDecimal(r.dv01.value,2)}}</td><td class="numeric">{{amount(r.risk_share.value,'fraction',2)}}</td></tr></tbody></table></div><p v-if="!data.presentation" class="read-empty">当前批次暂无风险贡献。</p><p class="read-note">久期按市值加权；风险占比采用持仓重定价 DV01。</p></div></section>
  <section class="common-card"><div class="entry-toolbar"><button class="add-entry" type="button" @click="manual?.addHolding()"><span aria-hidden="true">＋</span>添加持仓</button></div>
   <div class="horizontal-filter" role="group" aria-label="持仓债券类型"><span>债券类型</span><button type="button" :aria-pressed="holdingType==='ALL'" @click="holdingType='ALL'">全部</button><button v-for="t in bondTypes" :key="t.value" type="button" :aria-pressed="holdingType===t.value" @click="holdingType=t.value">{{t.name}}</button><button v-if="data.holdings.some(r=>!r.bond_type)" type="button" :aria-pressed="holdingType==='UNKNOWN'" @click="holdingType='UNKNOWN'">类型待核验</button></div>
   <HoldingsTable compact editable hide-archive :rows="visibleHoldings" bond @edit="manual?.editHolding($event)"/>
  </section>
 </div>
 <section v-show="tab==='cashflows'" class="common-card" role="tabpanel" aria-label="现金流"><ResourceFeedback :busy="flow.busy.value" :error="data.flowProblem" :has-value="!!data.flows" :received-at="flow.receivedAt.value" @retry="flow.refresh" /><p v-if="!flow.busy.value && (!data.flows||data.flows.coverage!=='FULL')" class="read-error">部分持仓合同资料不足，以下计划不代表完整组合。</p>
 <div v-if="selectedGroup" class="flow-timeline"><header><strong>{{total(selectedGroup.rows)}}</strong><time>{{selectedGroup.date}}</time></header>
    <div class="flow-dates" role="group" aria-label="合同回款日期"><button v-for="group in groups" :key="group.date" type="button" :aria-pressed="group.date === selectedGroup.date" @click="selectedDate = group.date"><time>{{group.date}}</time><small>{{total(group.rows)}}</small></button></div>
    <div class="table-scroll" tabindex="0" aria-label="所选日期回款明细"><table><thead><tr><th>债券</th><th class="numeric">预计回款</th></tr></thead><tbody><tr v-for="(row, index) in selectedGroup.rows" :key="index"><th scope="row">{{row.instrument_code}}</th><td class="numeric">{{amount(row.amount.value, 'CNY', 2)}}</td></tr></tbody></table></div>
  </div><p v-if="data.flows && !groups.length && !flow.busy.value && !data.flowProblem" class="read-empty">当前批次没有未来现金流计划。</p>
 </section>
 </template>
 <BondQuotesPanel v-show="tab==='quotes'" :transport="client" role="tabpanel" aria-label="行情"/>
 <div v-show="tab==='trial'" role="tabpanel" aria-label="组合试算"><BondPortfolioTrial :transport="client"/></div>

</div></template>
<style scoped>
.bond-market-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;border-top:1px solid var(--pam-border);margin-top:20px;padding-top:20px}.bond-market-summary small{color:var(--pam-muted)}
.bond-composition{display:grid;grid-template-columns:minmax(240px,1fr) minmax(400px,1.4fr);gap:40px}.risk-contribution{min-width:0!important}.risk-contribution th,.risk-contribution td{padding:12px 8px}.read-card-heading small{font-size:13px;font-weight:400;color:var(--pam-muted);margin-left:8px}
.compact-cashflow{list-style:none;padding:0 0 0 16px;border-left:2px solid var(--pam-border);margin:24px 0 0 6px}.compact-cashflow>li{position:relative;padding:0 0 12px}.compact-cashflow>li::before{content:'';position:absolute;left:-22px;top:17px;width:9px;height:9px;border-radius:50%;background:var(--pam-accent)}.compact-cashflow details{border-bottom:1px solid var(--pam-border)}.compact-cashflow summary{display:flex;gap:20px;padding:12px 0;cursor:pointer}.compact-cashflow summary span{color:var(--pam-muted);font-size:12px}.compact-cashflow strong{margin-left:auto;font-variant-numeric:tabular-nums}.cashflow-detail{display:flex;justify-content:space-between;padding:8px 0 8px 24px;color:var(--pam-muted)}
@media(max-width:1200px){.bond-composition{grid-template-columns:1fr}.bond-market-summary{gap:12px}}@media(max-width:650px){.bond-market-summary{grid-template-columns:1fr}.compact-cashflow summary{gap:8px;flex-wrap:wrap}}
</style>
