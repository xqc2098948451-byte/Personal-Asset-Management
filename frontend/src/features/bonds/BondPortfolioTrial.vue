<script setup lang="ts">
import { computed,ref,reactive,useId,watch,onBeforeUnmount } from 'vue'
import { api } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import { problem } from '../read/resource'
import { shape,list,text,decimal,day,nullable,record,oneOf } from '../read/decode'
import { amount } from '../read/format'
import { trialReason } from './trial-reasons'
const props=defineProps<{transport:ReadTransport;active?:boolean}>()
const contextDecoder=shape({context_hash:text,run_id:nullable(text),as_of:nullable(day),benchmark:nullable(decimal),missing_holdings:list(text),
 instruments:list(shape({code:text,name:text,buy:decimal,sell:decimal})),holdings:list(shape({code:text,units:decimal})),basis:text})
const metrics=shape({cost:decimal,market_value:decimal,cost_xirr:nullable(decimal),cost_reason:nullable(text),duration:nullable(decimal),dv01:decimal,
 market_ytm:(value:unknown)=>value===undefined?null:nullable(decimal)(value)})
const resultDecoder=shape({mode:oneOf('ADD','EMPTY','RIDE'),as_of:day,benchmark:nullable(decimal),before:metrics,after:metrics,
 purchase_total:decimal,sale_total:decimal,cash_after:decimal,basis:text,scenario:(value:unknown)=>{
  if(value===null)return null;const row=record(value)
  return row.state==='READY'?{state:'READY',reason:null,end:day(row.end),hold_terminal:decimal(row.hold_terminal),switched_terminal:decimal(row.switched_terminal),
    initial_capital:decimal(row.initial_capital),hold_net_return:nullable(decimal)(row.hold_net_return),switched_net_return:nullable(decimal)(row.switched_net_return),excess_profit:decimal(row.excess_profit)}:
    {state:text(row.state),reason:text(row.reason),end:day(row.end),hold_terminal:null,switched_terminal:null,initial_capital:null,hold_net_return:null,switched_net_return:null,excess_profit:null}
 }})
const source=ref<ReturnType<typeof contextDecoder>|null>(null),result=ref<ReturnType<typeof resultDecoder>|null>(null)
const emptyBuy = () => ({ code: '', units: '', total: '' })
const form=reactive({mode:'ADD',buys:[emptyBuy()],sells:[] as {code:string;units:string}[],months:6,shift_bp:'0',spread_multiplier:'1',extra_cash:'0'})
const listId = useId()
const instruments = computed(() => new Map(source.value?.instruments.map(bond => [bond.code, bond])))
const heldCodes = computed(() => new Set(source.value?.holdings.map(bond => bond.code)))
const holdingWarning = computed(() => {
  const issues = source.value?.missing_holdings ?? []
  if (!issues.length) return ''

  const affected = new Set<string>()
  for (const issue of issues) {
    const code = issue.replace(/^(CAPTURED_CONTRACT_MISSING|CAPTURED_QUOTE_MISSING|CONTRACT_CHANGED):/, '')
    if (heldCodes.value.has(code)) affected.add(code)
  }
  const message = affected.size && !issues.includes('ACTUAL_HOLDINGS_AHEAD_OF_CAPTURE')
    ? `当前 ${affected.size} 只持仓的有效报价或合同资料待核实`
    : '当前持仓资料尚未齐备'
  return `${message}，可先从空组合选择资料齐全的债券试算。`
})
function buyIssue(row: {code: string; units: string; total: string}) {
  if (!row.code && !row.units && !row.total) return ''
  return instruments.value.has(row.code) ? '' : '请输入或选择具有本期买卖报价和合同资料的债券代码。'
}
function sellIssue(code: string) {
  if (!heldCodes.value.has(code)) return '请输入或选择持仓债券代码。'
  return instruments.value.has(code) ? '' : '该持仓缺少本期试算所需的报价或合同资料。'
}
const invalidCodes = computed(() => form.buys.some(buyIssue)
  || (form.mode === 'RIDE' && form.sells.some(row => sellIssue(row.code))))
const busy=ref(false),error=ref('');let alive=true
onBeforeUnmount(()=>{alive=false})
watch(()=>api.state.sessionEpoch,()=>{source.value=null;result.value=null;form.buys=[emptyBuy()];form.sells=[];error.value='登录已变化，请重新载入。'},{flush:'sync'})
watch(form,()=>{result.value=null},{deep:true,flush:'sync'})
async function load(){if(busy.value)return;busy.value=true;error.value='';const epoch=api.state.sessionEpoch;try{const data=contextDecoder(record(await props.transport.request('/api/v1/bonds/trial/context/')).data);if(alive&&epoch===api.state.sessionEpoch){source.value=data;result.value=null}}catch(cause){if(alive&&epoch===api.state.sessionEpoch)error.value=problem(cause)}finally{busy.value=false}}
async function calculate(){if(!source.value?.as_of||busy.value||invalidCodes.value)return;busy.value=true;error.value='';const epoch=api.state.sessionEpoch;try{const data=resultDecoder(record(await props.transport.request('/api/v1/bonds/trial/',{method:'POST',body:{context_hash:source.value.context_hash,trial:structuredClone({...form,buys:form.buys.filter(b => b.code || b.units || b.total).map(b=>({...b})),sells:form.mode==='RIDE'?form.sells.map(s=>({...s})):[]})}})).data);if(alive&&epoch===api.state.sessionEpoch)result.value=data}catch(cause){if(alive&&epoch===api.state.sessionEpoch)error.value=problem(cause)}finally{busy.value=false}}
const fields=[{key:'cost_xirr',label:'成本持有到期年化收益率',unit:'DECIMAL_RATE'}, {key:'duration',label:'修正久期',unit:'years'},{key:'dv01',label:'DV01',unit:'CNY_PER_1BP'}] as const
watch(() => props.active, active => {
  if (active && !source.value && !error.value) void load()
}, { immediate: true })
</script>
<template><section class="common-card bond-trial" aria-label="债券组合试算">
 <div class="trial-context">
  <span v-if="source">报价日 {{ source.as_of ?? '尚无合格报价' }} · 五类债券加权基准 {{ amount(source.benchmark, 'DECIMAL_RATE', 2) }}</span>
  <button data-test="load-trial" type="button" :disabled="busy" @click="load">{{ source ? '刷新试算资料' : '载入试算资料' }}</button>
 </div>
 <p v-if="error" role="alert">{{ error }}</p>
 <template v-if="source">
 <p v-if="holdingWarning" class="read-note">{{ holdingWarning }}</p>
 <fieldset :disabled="busy">
 <datalist :id="listId+'-buy'"><option v-for="bond in source.instruments" :key="bond.code" :value="bond.code"
   :label="bond.name + ' · 买入 ' + bond.buy + ' / 卖出 ' + bond.sell"></option></datalist>
 <div class="trial-order">
  <label>试算方式 <select v-model="form.mode" data-test="trial-mode"><option value="ADD">现有持仓加仓</option><option value="EMPTY">从空组合开始</option><option value="RIDE">骑乘调仓</option></select></label>
  <div v-for="(row,index) in form.buys" :key="index" class="read-controls buy-order">
   <label>买入债券代码 <input v-model.trim="row.code" :list="listId+'-buy'" data-test="trial-code" placeholder="输入或选择代码" autocomplete="off" spellcheck="false" :aria-invalid="!!buyIssue(row)"></label>
   <label>买入份额（每份面值100元）<input v-model="row.units" inputmode="decimal"></label>
   <label>预计支付总价（元）<input v-model="row.total" placeholder="留空按买入报价" inputmode="decimal"></label>
   <div class="order-tools">
    <small v-if="instruments.has(row.code)">{{ instruments.get(row.code)!.name }} · 买入 {{ instruments.get(row.code)!.buy }} / 卖出 {{ instruments.get(row.code)!.sell }}</small>
    <small v-if="buyIssue(row)" role="status">{{ buyIssue(row) }}</small>
    <button type="button" @click="form.buys.splice(index,1)">移除拟买入</button>
   </div>
  </div>
 </div>
 <button data-test="add-trial-buy" type="button" :disabled="form.buys.length>=20" @click="form.buys.push(emptyBuy())">添加拟买入债券</button>
 <template v-if="form.mode==='RIDE'">
  <datalist :id="listId+'-sell'"><option v-for="bond in source.holdings" :key="bond.code" :value="bond.code"
    :label="(instruments.get(bond.code)?.name ?? bond.code) + ' · 当前 ' + bond.units + ' 份'"></option></datalist>
  <button type="button" :disabled="form.sells.length>=32" @click="form.sells.push({code:'',units:'1'})">添加拟卖出旧券</button>
  <div v-for="(row,index) in form.sells" :key="index" class="read-controls">
    <label>卖出债券代码 <input v-model.trim="row.code" :list="listId+'-sell'" data-test="trial-sell-code" placeholder="输入或选择持仓代码" autocomplete="off" spellcheck="false" :aria-invalid="!!sellIssue(row.code)"></label>
    <small v-if="sellIssue(row.code)" role="status">{{ sellIssue(row.code) }}</small>
    <label>卖出份额 <input v-model="row.units" inputmode="decimal"></label><button type="button" @click="form.sells.splice(index,1)">移除拟卖出</button></div>
  <label>额外投入（元，两条路径均计入相同初始资金）<input v-model="form.extra_cash" inputmode="decimal"></label>
  <label>持有月数 <input v-model.number="form.months" type="number" min="1" max="600"></label>
  <label>收益率曲线平移（基点）<input v-model="form.shift_bp" inputmode="decimal"></label>
  <label>未来买卖价差倍数 <input v-model="form.spread_multiplier" inputmode="decimal"></label>
 </template>
 <button class="primary-button" data-test="trial-calculate" type="button" :disabled="!source.as_of || invalidCodes" @click="calculate">查看试算结果</button>
 </fieldset>
 </template>
 <section v-if="result" class="trial-result" aria-label="试算结果"><h2>试算结果</h2>
 <dl class="trial-metrics">
  <div><dt>成本持有到期年化收益率</dt><dd>{{ amount(result.after.cost_xirr,'DECIMAL_RATE',2) }}</dd></div>
  <div><dt>五类债券加权基准 YTM</dt><dd>{{ amount(result.benchmark,'DECIMAL_RATE',2) }}</dd></div>
  <div><dt>调整后修正久期</dt><dd>{{ amount(result.after.duration,'years',2) }}</dd></div>
  <div><dt>调整后 DV01</dt><dd>{{ amount(result.after.dv01,'CNY_PER_1BP',2) }}</dd></div>
 </dl>
 <p v-if="result.after.cost_reason">成本收益率不可评估：{{ trialReason(result.after.cost_reason) }}</p>
 <details><summary>调整前后明细</summary><div class="table-scroll"><table><thead><tr><th>指标</th><th>调整前</th><th>调整后</th></tr></thead><tbody><tr v-for="field in fields" :key="field.key"><td>{{ field.label }}</td><td>{{ amount(result.before[field.key],field.unit,2) }}</td><td>{{ amount(result.after[field.key],field.unit,2) }}</td></tr>
 <tr v-if="result.mode==='RIDE'"><td>市场组合YTM</td><td>{{ amount(result.before.market_ytm,'DECIMAL_RATE',2) }}</td><td>{{ amount(result.after.market_ytm,'DECIMAL_RATE',2) }}</td></tr></tbody></table></div>
 <p>拟买入总支出 {{ amount(result.purchase_total,'CNY',2) }}；拟卖出实收 {{ amount(result.sale_total,'CNY',2) }}；保留现金 {{ amount(result.cash_after,'CNY',2) }}。</p></details>
 <template v-if="result.scenario"><h3>持有至 {{ result.scenario.end }} 的情景比较</h3>
 <p v-if="result.scenario.state!=='READY'">情景不可评估：{{ trialReason(result.scenario.reason) }}</p>
 <div v-else class="table-scroll"><table><thead><tr><th>路径</th><th>期末合计</th><th>同起始资金净收益率</th></tr></thead><tbody><tr><td>继续持有</td><td>{{ amount(result.scenario.hold_terminal,'CNY',2) }}</td><td>{{ amount(result.scenario.hold_net_return,'fraction',2) }}</td></tr><tr><td>卖旧买新</td><td>{{ amount(result.scenario.switched_terminal,'CNY',2) }}</td><td>{{ amount(result.scenario.switched_net_return,'fraction',2) }}</td></tr></tbody></table><p>调仓相对收益差 {{ amount(result.scenario.excess_profit,'CNY',2) }}。</p></div>
 </template>
 </section>
</section></template>
<style scoped>
.bond-trial .primary-button { width: auto; margin: 0; padding: 8px 14px; background: var(--pam-accent); }
.trial-result { margin-top: 16px; border-top: 1px solid var(--pam-border); padding-top: 16px; }
.trial-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 135px), 1fr)); gap: 14px; }
.trial-metrics dt { color: var(--pam-muted); font-size: 12px; }
.trial-metrics dd { margin: 4px 0 0; font: 20px/1.35 var(--investment-number); }
.trial-result summary { cursor: pointer; }
.trial-result .table-scroll table { min-width: 0; }
.trial-context, .order-tools { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 6px 14px; }
.trial-context { color: var(--pam-muted); font-size: 12px; }
.trial-order { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); align-items: start; gap: 13px 17px; }
.trial-order .read-controls.buy-order { grid-column: 2 / -1; display: grid; grid-template-columns: subgrid; gap: 8px 17px; align-items: start; }
.order-tools { grid-column: 1 / -1; color: var(--pam-muted); }
.order-tools button { margin-left: auto; }
.trial-context button, .order-tools button { border: 0; background: transparent; color: var(--pam-accent); padding: 4px 0; }
@media (max-width: 800px) {
  .trial-order, .trial-order .read-controls.buy-order { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .trial-order .read-controls.buy-order { grid-column: 1 / -1; }
}
@media (max-width: 480px) {
  .trial-order, .trial-order .read-controls.buy-order { grid-template-columns: minmax(0, 1fr); }
}
</style>
