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
 <button data-test="load-trial" type="button" :disabled="busy" @click="load">载入试算资料</button>
 <p v-if="error" role="alert">{{ error }}</p>
 <template v-if="source"><p>报价日 {{ source.as_of??'尚无合格报价' }} · 五类债券加权基准 {{ amount(source.benchmark,'DECIMAL_RATE',2) }}（独立参考）</p>
 <div v-if="source.missing_holdings.length"><p v-for="item in source.missing_holdings" :key="item">{{ trialReason(item) }}</p><p class="read-note">可先从空组合选择资料齐全的债券试算；加仓与骑乘需等待持仓资料完整。</p><details><summary>技术依据</summary>{{ source.missing_holdings.join('；') }}</details></div>
 <fieldset :disabled="busy"><label>试算方式 <select v-model="form.mode" data-test="trial-mode"><option value="ADD">现有持仓加仓</option><option value="EMPTY">从空组合开始</option><option value="RIDE">卖出旧券 / 买入新券骑乘比较</option></select></label>
 <datalist :id="listId+'-buy'"><option v-for="bond in source.instruments" :key="bond.code" :value="bond.code"
   :label="bond.name + ' · 买入 ' + bond.buy + ' / 卖出 ' + bond.sell"></option></datalist>
 <button data-test="add-trial-buy" type="button" :disabled="form.buys.length>=20" @click="form.buys.push(emptyBuy())">添加拟买入债券</button>
 <div v-for="(row,index) in form.buys" :key="index" class="read-controls">
  <label>买入债券代码 <input v-model.trim="row.code" :list="listId+'-buy'" data-test="trial-code" placeholder="输入或选择代码" autocomplete="off" spellcheck="false" :aria-invalid="!!buyIssue(row)"></label>
  <small v-if="instruments.has(row.code)">{{ instruments.get(row.code)!.name }} · 买入 {{ instruments.get(row.code)!.buy }} / 卖出 {{ instruments.get(row.code)!.sell }}</small>
  <small v-if="buyIssue(row)" role="status">{{ buyIssue(row) }}</small>
  <label>份额（每份面值100元）<input v-model="row.units" inputmode="decimal"></label>
  <label>预计支付总价（元，留空按买入报价）<input v-model="row.total" inputmode="decimal"></label>
  <button type="button" @click="form.buys.splice(index,1)">移除拟买入</button>
 </div>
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
  <p>同类型YTM曲线与个券利差情景，非零息曲线无套利定价；只在3个月至10年内插值。余款、票息和兑付本金不再投资，到期后不再计算卖价。</p>
 </template>
 <button data-test="trial-calculate" type="button" :disabled="!source.as_of || invalidCodes" @click="calculate">计算临时组合</button>
 </fieldset>
 </template>
 <section v-if="result"><h3>调整前后 · 债券组合</h3><p>五类债券加权基准YTM {{ amount(result.benchmark,'DECIMAL_RATE',2) }}，不随试算变化。</p>
 <div class="table-scroll"><table><thead><tr><th>指标</th><th>调整前</th><th>调整后</th></tr></thead><tbody><tr v-for="field in fields" :key="field.key"><td>{{ field.label }}</td><td>{{ amount(result.before[field.key],field.unit,2) }}</td><td>{{ amount(result.after[field.key],field.unit,2) }}</td></tr>
 <tr v-if="result.mode==='RIDE'"><td>市场组合YTM</td><td>{{ amount(result.before.market_ytm,'DECIMAL_RATE',2) }}</td><td>{{ amount(result.after.market_ytm,'DECIMAL_RATE',2) }}</td></tr></tbody></table></div>
 <p v-if="result.after.cost_reason">成本收益率不可评估：{{ trialReason(result.after.cost_reason) }}</p>
 <p>拟买入总支出 {{ amount(result.purchase_total,'CNY',2) }}；拟卖出实收 {{ amount(result.sale_total,'CNY',2) }}；保留现金 {{ amount(result.cash_after,'CNY',2) }}。</p>
 <template v-if="result.scenario"><h3>持有至 {{ result.scenario.end }} 的情景比较</h3>
 <p v-if="result.scenario.state!=='READY'">情景不可评估：{{ trialReason(result.scenario.reason) }}</p>
 <div v-else class="table-scroll"><table><thead><tr><th>路径</th><th>期末合计</th><th>同起始资金净收益率</th></tr></thead><tbody><tr><td>继续持有</td><td>{{ amount(result.scenario.hold_terminal,'CNY',2) }}</td><td>{{ amount(result.scenario.hold_net_return,'fraction',2) }}</td></tr><tr><td>卖旧买新</td><td>{{ amount(result.scenario.switched_terminal,'CNY',2) }}</td><td>{{ amount(result.scenario.switched_net_return,'fraction',2) }}</td></tr></tbody></table><p>调仓相对收益差 {{ amount(result.scenario.excess_profit,'CNY',2) }}。</p></div>
 </template>
 </section>
</section></template>
