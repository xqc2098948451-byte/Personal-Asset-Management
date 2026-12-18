<script setup lang="ts">
import { maskMoney, privacyMode } from '../theme/privacy'
import { computed,ref,reactive,useId,watch,onMounted,onDeactivated,onBeforeUnmount,nextTick } from 'vue'
import { api } from '../../api/client'
import { bondBanks, bondBankCode, bondBankOptions, defaultBondBank, type BondBankCode } from '../../api/bond-banks'
import AssetTabs from '../../components/AssetTabs.vue'
import type { ReadTransport } from '../read/resource'
import { problem } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { shape,list,text,decimal,day,nullable,record,oneOf,bool,type Decoder } from '../read/decode'
import { amount, chinaToday, fixedDecimal, percent } from '../read/format'
import { trialReason } from './trial-reasons'
import { bondTypeName } from './quotes'

const props=defineProps<{
  transport: ReadTransport
  active?: boolean
  rolloverDraft?: { bank_code?: BondBankCode; holding_id?: string; code: string; name: string; amount: string; maturityDate: string } | null
}>()
const emit = defineEmits<{ clearRollover: [] }>()
const optional = <T,>(decode: Decoder<T>) => (value: unknown) => value === undefined ? undefined : decode(value)
const curveBasis = oneOf('SAME_DAY_CLOSE', 'PREVIOUS_CLOSE_SHAPE', 'UNAVAILABLE', 'STALE')
const optionalCurve = { curve_date: optional(nullable(day)), curve_basis: optional(curveBasis) }
const candidateFields = { code: text, name: text, bond_type: text, buy_price: decimal, maturity_date: day,
  remaining_years: decimal, buy_ytm: decimal, modified_duration: decimal }
const recommendationsDecoder = shape({
  curve_date: nullable(day), curve_basis: curveBasis,
  rolling: list(shape({ ...candidateFields, same_quarter_overlap: bool })),
  riding: list(shape({ ...candidateFields, curve_roll_yield: decimal, estimated_roll_return: decimal, estimated_1y_total_return: decimal })),
  riding_status: oneOf('READY', 'EMPTY', 'UNAVAILABLE'), riding_reason: nullable(text),
  steepest_segments: list(shape({ curve_id: text, from_years: decimal, to_years: decimal, annual_slope: decimal })),
})
const contextDecoder=shape({context_hash:text,run_id:nullable(text),as_of:nullable(day),benchmark:nullable(decimal),missing_holdings:list(text),
 bank_code:bondBankCode,
 instruments:list(shape({code:text,name:text,buy:decimal,sell:decimal})),holdings:list(shape({code:text,units:decimal})),basis:text,
 ...optionalCurve,recommendations:optional(recommendationsDecoder)})
const metrics=shape({cost:decimal,market_value:decimal,cost_xirr:nullable(decimal),cost_reason:nullable(text),duration:nullable(decimal),dv01:decimal,
 market_ytm:(value:unknown)=>value===undefined?null:nullable(decimal)(value)})
const resultDecoder=shape({mode:oneOf('ADD','EMPTY','RIDE'),as_of:day,benchmark:nullable(decimal),before:metrics,after:metrics,
 purchase_total:decimal,sale_total:decimal,cash_after:decimal,basis:text,scenario:(value:unknown)=>{
  if(value===null)return null;const row=record(value)
  const curve = shape(optionalCurve)(row)
  return row.state==='READY'?{...curve,state:'READY',reason:null,end:day(row.end),hold_terminal:decimal(row.hold_terminal),switched_terminal:decimal(row.switched_terminal),
    initial_capital:decimal(row.initial_capital),hold_net_return:nullable(decimal)(row.hold_net_return),switched_net_return:nullable(decimal)(row.switched_net_return),excess_profit:decimal(row.excess_profit)}:
    {...curve,state:text(row.state),reason:text(row.reason),end:day(row.end),hold_terminal:null,switched_terminal:null,initial_capital:null,hold_net_return:null,switched_net_return:null,excess_profit:null}
 }})
const source=ref<ReturnType<typeof contextDecoder>|null>(null),result=ref<ReturnType<typeof resultDecoder>|null>(null)
const bank=ref<BondBankCode>(defaultBondBank)
const emptyBuy = () => ({ code: '', units: '', total: '' })
const form=reactive({mode:'ADD',buys:[emptyBuy()],sells:[] as {code:string;units:string}[],months:6,shift_bp:'0',spread_multiplier:'1',extra_cash:'0'})
const listId = useId()
const orderFields = ref<HTMLElement>()
const recommendationTab = ref('rolling')
const recommendationTabs = [{ value: 'rolling', name: '短端滚动（≤1.5 年）' }, { value: 'riding', name: '曲线骑乘甜点' }]
const recommendations = computed(() => source.value?.recommendations)
const contextCurve = computed(() => source.value?.curve_basis ? source.value : recommendations.value)
const contextCurveHint = computed(() => curveHint(contextCurve.value))
const scenarioCurveHint = computed(() => curveHint(result.value?.scenario))
const chinaHour = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Shanghai', hour: '2-digit', hourCycle: 'h23' })
const curveNames: Record<string, string> = { CYCC000: '国债', CYCC021: '国开债', CYCC023: '农发债', CYCC024: '口行债', CYCC84A: '地方债' }
function curveHint(curve: { curve_date?: string | null | undefined; curve_basis?: ReturnType<typeof curveBasis> | undefined } | null | undefined) {
  if (!curve?.curve_date) return ''
  if (curve.curve_basis === 'PREVIOUS_CLOSE_SHAPE') return `盘中估算：锚定今日报价，骑乘斜率暂用上一交易日收盘曲线（${curve.curve_date}），18:00 后自动切当日曲线。`
  if (curve.curve_basis === 'SAME_DAY_CLOSE') return `曲线基准：当日收盘 ${curve.curve_date}`
  return ''
}
function signed(value: string) {
  return value.startsWith('-') ? value : `+${value}`
}
function rollReturn(value: string) {
  return `${signed(percent(value, 2))}% / ${signed(percent(percent(value), 1))} bp`
}
const budgetAmount = computed(() => props.rolloverDraft && fixedDecimal(props.rolloverDraft.amount, 2).replace(/\B(?=(\d{3})+\.)/g, ','))
const emptyBuyIndex = computed(() => form.buys.findIndex(row => !row.code && !row.units && !row.total))
const canFillBuy = computed(() => emptyBuyIndex.value >= 0 || form.buys.length < 20)
// Work in integer cents, retaining all quoted price digits before rounding.
function exactDecimal(value: string) {
  const parts = /^(\d+)(?:\.(\d+))?$/.exec(value)
  if (!parts) return null
  const fraction = parts[2] ?? ''
  return { digits: BigInt(parts[1]! + fraction), divisor: 10n ** BigInt(fraction.length) }
}
const budgetHint = ref('')
watch(() => props.rolloverDraft, () => { budgetHint.value = '' })
function rolloverUnits(budget: string, quote: string) {
  const total = exactDecimal(budget), price = exactDecimal(quote)
  if (!total || !price || price.digits === 0n) return null
  let remaining = total.digits * 100n / total.divisor
  for (const row of form.buys) {
    if (!row.code && !row.units && !row.total) continue
    const existing = exactDecimal(row.total || instruments.value.get(row.code)?.buy || '')
    const units = row.total ? 1n : /^\d+$/.test(row.units) ? BigInt(row.units) : 0n
    if (!existing || units === 0n) return null
    remaining -= (2n * existing.digits * units * 100n + existing.divisor) / (2n * existing.divisor)
  }
  return remaining <= 0n ? 0n : remaining * price.divisor / (price.digits * 100n)
}
async function fillBuy(candidate: { code: string; buy_price: string }) {
  if (busy.value || !canFillBuy.value) return
  const budget = props.rolloverDraft?.amount
  const affordable = budget === undefined ? 10n : rolloverUnits(budget, candidate.buy_price)
  if (affordable === null || affordable === 0n) {
    budgetHint.value = affordable === null ? '请先核对已填写买入行的份数或总价。' : '剩余续作预算不足一份，已保留当前试算草稿。'
    return
  }
  budgetHint.value = ''
  const units = affordable.toString()
  const index = emptyBuyIndex.value >= 0 ? emptyBuyIndex.value : form.buys.length
  form.buys[index] = { code: candidate.code, units, total: '' }
  await nextTick()
  orderFields.value?.querySelectorAll<HTMLInputElement>('[data-test="trial-code"]')[index]?.focus()
}
const instruments = computed(() => new Map(source.value?.instruments.map(bond => [bond.code, bond])))
const heldCodes = computed(() => new Set(source.value?.holdings.map(bond => bond.code)))
const holdingWarning = computed(() => {
  const issues = source.value?.missing_holdings ?? []
  if (!issues.length) return ''
  if (issues.some(issue => issue.startsWith('HOLDING_BANK_MISMATCH:'))) return trialReason('HOLDING_BANK_MISMATCH')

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
const trialRoot = ref<HTMLElement>()
function blurTrialInput() {
  const active = document.activeElement
  if (active instanceof HTMLInputElement && trialRoot.value?.contains(active)) active.blur()
}
onMounted(() => window.addEventListener('blur', blurTrialInput))
onDeactivated(blurTrialInput)
onBeforeUnmount(() => {
  alive = false
  window.removeEventListener('blur', blurTrialInput)
})
watch(()=>api.state.sessionEpoch,()=>{source.value=null;result.value=null;form.buys=[emptyBuy()];form.sells=[];error.value='登录已变化，请重新载入。'},{flush:'sync'})
watch(form,()=>{result.value=null},{deep:true,flush:'sync'})
async function load(refreshClose = false) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  const epoch = api.state.sessionEpoch
  try {
    const url = '/api/v1/bonds/trial/context/' + (bank.value === defaultBondBank ? '' : `?bank_code=${bank.value}`)
    const data = contextDecoder(record(await props.transport.request(url)).data)
    if (alive && epoch === api.state.sessionEpoch) {
      if (data.bank_code !== bank.value) throw new Error('INVALID_RESPONSE')
      if (!refreshClose || source.value?.context_hash !== data.context_hash) result.value = null
      source.value = data
    }
  } catch (cause) {
    if (alive && epoch === api.state.sessionEpoch) error.value = problem(cause)
  } finally {
    busy.value = false
  }
}
watch(bank, () => { source.value = null; result.value = null; void load() })
useAutoRefresh(() => load(true), () => !props.active || busy.value
  || contextCurve.value?.curve_basis !== 'PREVIOUS_CLOSE_SHAPE' || source.value?.as_of !== chinaToday()
  || Number(chinaHour.format(new Date())) < 18)
async function calculate(){if(!source.value?.as_of||busy.value||invalidCodes.value)return;busy.value=true;error.value='';const epoch=api.state.sessionEpoch;try{const data=resultDecoder(record(await props.transport.request('/api/v1/bonds/trial/',{method:'POST',body:{context_hash:source.value.context_hash,
  ...(bank.value === defaultBondBank ? {} : { bank_code: bank.value }),
  trial:structuredClone({...form,buys:form.buys.filter(b => b.code || b.units || b.total).map(b=>({...b})),sells:form.mode==='RIDE'?form.sells.map(s=>({...s})):[]})}})).data);if(alive&&epoch===api.state.sessionEpoch)result.value=data}catch(cause){if(alive&&epoch===api.state.sessionEpoch)error.value=problem(cause)}finally{busy.value=false}}
const fields=[{key:'cost_xirr',label:'成本持有到期年化收益率',unit:'DECIMAL_RATE'}, {key:'duration',label:'修正久期',unit:'years'},{key:'dv01',label:'DV01',unit:'CNY_PER_1BP'}] as const
watch(() => props.active, active => {
  if (!active) blurTrialInput()
  if (active && !source.value && !error.value) void load()
}, { immediate: true })
</script>
<template><section ref="trialRoot" class="bento-card asset-card bond-trial" aria-label="债券组合试算">
 <div v-if="rolloverDraft" class="trial-budget">
  <p><strong>续作预算</strong>：来自 {{ rolloverDraft.name }}（{{ rolloverDraft.maturityDate }} 到期），预计回款 {{ maskMoney(budgetAmount ?? '—') }} 元</p>
  <p>回款来源银行 {{ rolloverDraft.bank_code ? bondBanks[rolloverDraft.bank_code] : '未提供' }} · 试算报价银行 {{ bondBanks[bank] }}</p>
  <button type="button" class="bond-trial-action" @click="emit('clearRollover')">清除预算</button>
  <p v-if="budgetHint" role="status">{{ budgetHint }}</p>
 </div>
 <div class="trial-context">
  <label>试算报价银行 <select v-model="bank" :disabled="busy"><option v-for="option in bondBankOptions" :key="option.value" :value="option.value">{{ option.name }}</option></select></label>
  <div v-if="source" class="trial-context-summary">
    报价日 {{ source.as_of ?? '尚无合格报价' }} · 五类债券加权基准 {{ amount(source.benchmark, 'DECIMAL_RATE', 2) }}
    <template v-if="contextCurveHint"> · <span class="trial-curve-basis">{{ contextCurveHint }}</span></template>
  </div>
  <button data-test="load-trial" type="button" :disabled="busy" @click="load()">{{ source ? '刷新试算资料' : '载入试算资料' }}</button>
 </div>
 <p v-if="error" role="alert">{{ error }}</p>
 <template v-if="source">
 <p v-if="holdingWarning" class="read-note">{{ holdingWarning }}</p>
 <section v-if="recommendations" class="trial-recommendations" aria-label="滚动与骑乘候选推荐">
  <h2>滚动与骑乘候选推荐</h2>
  <AssetTabs v-model="recommendationTab" :items="recommendationTabs" aria-label="候选推荐类型" />
  <p v-if="recommendationTab === 'riding' && recommendations.riding_status === 'READY' && recommendations.steepest_segments.length" class="read-note">
    曲线最陡区间：{{ recommendations.steepest_segments.map(segment => `${curveNames[segment.curve_id] ?? segment.curve_id} ${segment.from_years}–${segment.to_years} 年`).join(' · ') }}
  </p>
  <p v-if="recommendationTab === 'riding' && recommendations.riding_status !== 'READY'" class="read-empty">{{ trialReason(recommendations.riding_reason) }}</p>
  <p v-else-if="!(recommendationTab === 'rolling' ? recommendations.rolling : recommendations.riding).length" class="read-empty">
    {{ recommendationTab === 'rolling' ? '当前暂无剩余期限 ≤1.5 年的短端滚动候选。' : '当前暂无曲线骑乘候选。' }}
  </p>
  <div v-else class="table-scroll" tabindex="0" aria-label="候选债券明细">
    <table>
      <thead><tr>
        <th scope="col">债券</th><th scope="col">剩余期限 / 到期日</th><th scope="col" class="numeric">买入 YTM</th>
        <template v-if="recommendationTab === 'riding'"><th scope="col" class="numeric">估算 1 年骑乘增厚</th><th scope="col" class="numeric">预计 1 年综合回报</th></template>
        <th scope="col" class="numeric">修正久期</th><th v-if="recommendationTab === 'rolling'" scope="col">到期分布</th><th scope="col">操作</th>
      </tr></thead>
      <tbody>
        <tr v-for="candidate in recommendationTab === 'rolling' ? recommendations.rolling : recommendations.riding" :key="candidate.code">
          <th scope="row"><span class="holding-identity bond-identity"><strong>{{ candidate.name || candidate.code }}</strong><small v-if="candidate.name && candidate.name !== candidate.code">{{ candidate.code }}</small></span><small>{{ bondTypeName(candidate.bond_type) }}</small></th>
          <td>{{ amount(candidate.remaining_years, 'years', 2) }}<br><time :datetime="candidate.maturity_date">{{ candidate.maturity_date }}</time></td>
          <td class="numeric">{{ amount(candidate.buy_ytm, 'DECIMAL_RATE', 2) }}</td>
          <template v-if="'estimated_roll_return' in candidate"><td class="numeric">{{ rollReturn(candidate.estimated_roll_return) }}</td><td class="numeric">{{ amount(candidate.estimated_1y_total_return, 'DECIMAL_RATE', 2) }}</td></template>
          <td class="numeric">{{ amount(candidate.modified_duration, 'years', 2) }}</td>
          <td v-if="'same_quarter_overlap' in candidate">{{ candidate.same_quarter_overlap ? '同季重叠' : '错峰' }}</td>
          <td><button class="bond-trial-action" type="button" :disabled="busy || !canFillBuy" @click="fillBuy(candidate)">填入试算</button></td>
        </tr>
      </tbody>
    </table>
    <p v-if="!canFillBuy" class="read-note">已填满 20 行拟买入债券，移除一行后可继续填入。</p>
  </div>
 </section>
 <fieldset :disabled="busy">
 <datalist :id="listId+'-buy'"><option v-for="bond in source.instruments" :key="bond.code" :value="bond.code"
   :label="bond.name + ' · 买入 ' + bond.buy"></option></datalist>
 <div ref="orderFields" class="trial-order">
  <label>试算方式 <select v-model="form.mode" data-test="trial-mode"><option value="ADD">现有持仓加仓</option><option value="EMPTY">从空组合开始</option><option value="RIDE">骑乘调仓</option></select></label>
  <div v-for="(row,index) in form.buys" :key="index" class="read-controls buy-order">
   <label>买入债券代码 <input v-model.trim="row.code" :list="listId+'-buy'" data-test="trial-code" placeholder="输入或选择代码" autocomplete="off" spellcheck="false" :aria-invalid="!!buyIssue(row)"></label>
   <label>买入份额（每份面值100元）<input v-model="row.units" :type="privacyMode ? 'password' : 'text'" autocomplete="off" inputmode="decimal"></label>
   <label>预计支付总价（元）<input v-model="row.total" :type="privacyMode ? 'password' : 'text'" autocomplete="off" placeholder="留空按买入报价" inputmode="decimal"></label>
   <div class="order-tools">
    <small v-if="instruments.has(row.code)">{{ instruments.get(row.code)!.name }} · 买入 {{ instruments.get(row.code)!.buy }}</small>
    <small v-if="buyIssue(row)" role="status">{{ buyIssue(row) }}</small>
    <button type="button" @click="form.buys.splice(index,1)">移除拟买入</button>
   </div>
  </div>
 </div>
 <button data-test="add-trial-buy" type="button" :disabled="form.buys.length>=20" @click="form.buys.push(emptyBuy())">添加拟买入债券</button>
 <template v-if="form.mode==='RIDE'">
  <datalist :id="listId+'-sell'"><option v-for="bond in source.holdings" :key="bond.code" :value="bond.code"
    :label="(instruments.get(bond.code)?.name ?? bond.code) + ' · 当前 ' + maskMoney(bond.units) + ' 份'"></option></datalist>
  <button type="button" :disabled="form.sells.length>=32" @click="form.sells.push({code:'',units:'1'})">添加拟卖出旧券</button>
  <div v-for="(row,index) in form.sells" :key="index" class="read-controls">
    <label>卖出债券代码 <input v-model.trim="row.code" :list="listId+'-sell'" data-test="trial-sell-code" placeholder="输入或选择持仓代码" autocomplete="off" spellcheck="false" :aria-invalid="!!sellIssue(row.code)"></label>
    <small v-if="sellIssue(row.code)" role="status">{{ sellIssue(row.code) }}</small>
    <label>卖出份额 <input v-model="row.units" :type="privacyMode ? 'password' : 'text'" autocomplete="off" inputmode="decimal"></label><button type="button" @click="form.sells.splice(index,1)">移除拟卖出</button></div>
  <label>额外投入（元，两条路径均计入相同初始资金）<input v-model="form.extra_cash" :type="privacyMode ? 'password' : 'text'" autocomplete="off" inputmode="decimal"></label>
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
 <p>拟买入总支出 {{ maskMoney(amount(result.purchase_total,'CNY',2)) }}；拟卖出实收 {{ maskMoney(amount(result.sale_total,'CNY',2)) }}；保留现金 {{ maskMoney(amount(result.cash_after,'CNY',2)) }}。</p></details>
 <template v-if="result.scenario"><h3>持有至 {{ result.scenario.end }} 的情景比较</h3>
 <p v-if="scenarioCurveHint" class="read-note">{{ scenarioCurveHint }}</p>
 <p v-if="result.scenario.state!=='READY'">情景不可评估：{{ trialReason(result.scenario.reason) }}</p>
 <div v-else class="table-scroll"><table><thead><tr><th>路径</th><th>期末合计</th><th>同起始资金净收益率</th></tr></thead><tbody><tr><td>继续持有</td><td>{{ maskMoney(amount(result.scenario.hold_terminal,'CNY',2)) }}</td><td>{{ amount(result.scenario.hold_net_return,'fraction',2) }}</td></tr><tr><td>卖旧买新</td><td>{{ maskMoney(amount(result.scenario.switched_terminal,'CNY',2)) }}</td><td>{{ amount(result.scenario.switched_net_return,'fraction',2) }}</td></tr></tbody></table><p>调仓相对收益差 {{ maskMoney(amount(result.scenario.excess_profit,'CNY',2)) }}。</p></div>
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
.trial-recommendations .table-scroll table { min-width: 600px; }
.trial-recommendations .table-scroll :is(.bond-identity strong, tbody small, time, .numeric, .bond-trial-action) {
  white-space: nowrap;
}
.order-tools { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 6px 14px; }
.trial-context { display: flex; align-items: baseline; gap: 10px; color: var(--pam-muted); font-size: 12px; white-space: nowrap; }
.trial-context-summary { min-width: 0; overflow-x: auto; scrollbar-width: thin; }
.trial-context button { flex: none; }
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
