<script setup lang="ts">
import { coverageComparison, type PlanOptions } from './trialPlan'
import PrivateAmountInput from '../overview/PrivateAmountInput.vue'
import { maskMoney } from '../theme/privacy'
import { showMinor } from '../finance/contracts'
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ApiError, type ApiClient } from '../../api/client'
import { readEnvelope } from '../read/contracts'
import { bool, decimal, nullable, shape } from '../read/decode'
import { fixedDecimal, percent } from '../read/format'
import { assets, labels, scaled, display } from './allocation'

const props = defineProps<{client:ApiClient; version:string; runId:string|null; dataGeneration:number|null}>()
const legs = assets.filter(k=>k!=='equity')
const changes = reactive(Object.fromEntries(legs.map(key => [key, ''])))
const row = shape({ weight:nullable(decimal), boundary_gap:v=>v==null?null:decimal(v) })
const snapshot = shape({ personal_total:decimal, strategic_base:decimal, us_share:nullable(decimal),
  over_cap:nullable(bool), floor_shortfall:nullable(decimal),
  rows:shape({ equity:row, cash:row, bond:row, gold:row, sp500:row, nasdaq100:row, china_low_vol_dividend:row }) })
const decode = shape({ coverage_comparison:coverageComparison, before:snapshot, after:snapshot, floor_delta:nullable(decimal) })
const result = ref<ReturnType<typeof decode>>()
const busy = ref(false), error = ref('')
const sides = ['before','after'] as const
const pct = (v:string|null) => v===null?'—':percent(v,2)+'%'
const panel = ref<HTMLElement>()
const expanded = ref(false)
const filled = ref(false)
const automatic = ref(false)
function scaledMinor(text:string) {
  const [whole, fraction=''] = text.split('.')
  return BigInt(whole+fraction.padEnd(2,'0'))
}
const coverageNotes:Record<string,string> = {
  FINANCIAL_STATE_UNSET:'尚未设置财务状态',
  CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED:'当月工资到账情况未确认',
  BUDGET_CASH_OR_BOND_INPUT_UNSET:'预算、现金或债券依据缺失',
  BOND_SELL_CONTRACTS_UNSPECIFIED:'卖出债券未指定合同，无法推算回款',
  BOND_BUY_CASHFLOWS_EXCLUDED:'新增债券的未来回款未计入',
  CASH_EXCLUDED:'现金未纳入覆盖', BONDS_EXCLUDED:'债券未纳入覆盖',
  DCA_CALENDAR_BUDGET_UNKNOWN:'定投日历预算未知', FORECAST_INPUTS_INVALID:'预测依据无效',
}
const coverageFields = {earliest_shortfall_minor:'首次缺口金额', max_shortfall_minor:'最大缺口', lowest_intraday_minor:'日内最低余额'}
const balancedCash = computed(()=>{
  let total = 0n
  for (const key of legs) {
    if (key==='cash') continue
    const text = changes[key]?.trim() || '0'
    if (!/^-?[0-9]{1,16}([.][0-9]{1,2})?$/.test(text)) return ''
    total += scaledMinor(text)
  }
  return showMinor(-total)
})
const baselineChanged = ref(false)
let revision = 0
function invalidate() {
  revision++
  busy.value=false
  filled.value=false
  inflow.value=null
  result.value=undefined
  error.value=''
}
watch([changes,automatic],invalidate,{flush:'sync'})
watch([()=>props.client.state?.accountId, ()=>props.client.state?.authenticated,
  ()=>props.version, ()=>props.runId], () => {
  clearDraft()
  automatic.value=false
}, {flush:'sync'})
watch(()=>props.dataGeneration,()=>{
  baselineChanged.value ||= !!result.value || busy.value || legs.some(key => !!changes[key])
  invalidate()
},{flush:'sync'})
function clearDraft() {
  invalidate()
  for (const key of legs) changes[key]=''
  baselineChanged.value=false
}
const inflow = ref<string|null>(null)
function applyPlan(values:Record<string,string>, options?:PlanOptions) {
  invalidate()
  baselineChanged.value=false
  for (const key of legs) changes[key]=values[key] ?? '0'
  automatic.value=options?.mode !== 'HYPOTHETICAL_INFLOW'
  inflow.value=options?.mode === 'HYPOTHETICAL_INFLOW' ? options.inflow : null
  if (inflow.value !== null && balancedCash.value) {
    changes.cash=showMinor(scaledMinor(inflow.value) + scaledMinor(balancedCash.value))
  }
  expanded.value=true
  filled.value=true
  void nextTick(() => panel.value?.scrollIntoView?.({ block:'start' }))
}
defineExpose({applyPlan})
async function calculate() {
  if (props.client.state?.authenticated === false || busy.value || props.runId===null || props.dataGeneration===null) return
  filled.value=false
  const submitted = revision
  busy.value=true
  result.value=undefined
  error.value=''
  try {
    const body = Object.fromEntries(legs.map(k=>[k,changes[k]?.trim()||'0']))
    if (automatic.value) body.cash=balancedCash.value
    const response = readEnvelope(await props.client.request('/api/v1/portfolio/trial/',{method:'POST',body:{...body,include_coverage:true}}),'asset-read-v1',decode)
    if (submitted!==revision) return
    if (response.run_id!==props.runId || response.data_generation!==props.dataGeneration) {
      error.value='估值批次已变化，请刷新配置后重新试算。'
      return
    }
    if (response.strategy_version_id!==props.version) { error.value='当前策略尚无同版估值。'; return }
    baselineChanged.value=false
    result.value=response.data
  } catch (e) {
    if (submitted!==revision) return
    error.value=e instanceof ApiError && e.code==='TRIAL_NEGATIVE_BALANCE'?'调整后余额不足，请核对卖出额和可用现金。':
      e instanceof ApiError && e.status===400?'请输入金额，最多两位小数。':'试算不可用，请核对当前估值和生存底线输入后重试。'
  } finally { if (submitted===revision) busy.value=false }
}
</script>
<template>
  <section ref="panel" class="bento-card trial">
    <header>
      <h2>全资产试算</h2><span class="status-badge">仅模拟</span>
      <button :aria-expanded="expanded" @click="expanded=!expanded">{{ expanded?'收起':'展开' }}试算</button>
    </header>
    <p v-if="baselineChanged" class="prompt" role="status">估值基线已更新，已保留试算草稿，请核对后重新计算</p>
    <div v-show="expanded">
      <p v-if="filled" class="prompt" role="status">已填入本期可执行计划，尚未计算。请核对金额后点击“开始试算”。</p>
      <p>仅模拟，不改变真实账本、持仓或定投。各项独立增减（元），买入填正数，卖出填负数。手动模式下用现金买入请同时填写现金负数。</p>
      <p>现金按策略口径调整，重算底线占用，不含在途申购。新增债券不计入合格短债，卖出优先扣减合格短债。</p>
      <p v-if="runId===null || dataGeneration===null" role="status">等待同版估值，请刷新配置偏差与下一笔。</p>
      <p v-if="inflow !== null">假设流入 {{ maskMoney(inflow) }} 元，现金为流入减去本次买入。手动修改后请重新核对现金。</p>
      <form @submit.prevent="calculate">
        <fieldset :disabled="busy">
          <div class="trial-inputs">
            <label v-for="key in legs" :key="key">{{ labels[key] }}
              <input v-if="automatic && key==='cash'" :value="maskMoney(balancedCash)" readonly>
              <PrivateAmountInput v-else v-model="changes[key]" placeholder="金额" maxlength="20" pattern="-?[0-9]{1,16}([.][0-9]{1,2})?" />
            </label>
          </div>
          <label class="automatic"><input v-model="automatic" type="checkbox">自动从现金扣除净买入</label>
          <div class="actions">
            <button class="action-primary" :disabled="runId===null || dataGeneration===null">{{ busy?'计算中…':'开始试算' }}</button>
            <button type="button" @click="clearDraft">清空</button>
          </div>
        </fieldset>
      </form>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="result" aria-live="polite">
        <p>净外部变动 {{ maskMoney(display(scaled(result.after.personal_total)-scaled(result.before.personal_total))) }} 元 · 边界缺口为正表示不足，负值表示超额。</p>
        <section v-if="result.coverage_comparison" class="coverage" aria-label="偿债覆盖对比">
          <h3>偿债覆盖对比 · 元</h3>
          <p>现金调整 {{ maskMoney(showMinor(result.coverage_comparison.cash_delta_minor)) }}，仅按纳入预测的现金计算。</p>
          <div class="coverage-grid">
            <article v-for="(item,index) in [result.coverage_comparison.baseline,result.coverage_comparison.after]" :key="index">
              <strong>{{ index ? '试算后' : '试算前' }} · {{ {READY:'完整',PARTIAL:'部分可用',UNAVAILABLE:'不可用'}[item.state] }}（{{ item.state }}）</strong>
              <p v-if="item.reason">{{ coverageNotes[item.reason] }} {{ item.reason }}</p>
              <p v-if="item.first_unknown_month">首个未知月份 {{ item.first_unknown_month }}</p>
              <p>首次缺口日 {{ item.earliest_shortfall_date ?? (item.state === 'READY' ? '无缺口' : '—') }}</p>
              <p v-for="(title,key) in coverageFields" :key="key">{{ title }} {{ item[key] === null ? '—' : maskMoney(showMinor(item[key])) }}</p>
              <small v-for="code in item.exclusions" :key="code">{{ coverageNotes[code] }}（{{ code }}）</small>
            </article>
          </div>
        </section>
        <div class="comparison"><strong>配置权重</strong><strong>试算前</strong><strong>试算后</strong>
          <div class="asset-comparison" v-for="key in assets" :key="key">
            <span>{{ labels[key] }}</span>
            <div v-for="side in sides" :key="side"><span class="side">{{ side==='before'?'试算前':'试算后' }} </span>{{ pct(result[side].rows[key].weight) }}
              <small>边界缺口 {{ maskMoney(fixedDecimal(result[side].rows[key].boundary_gap ?? '—')) }}</small>
              <meter v-if="result[side].rows[key].weight!==null" :value="Number(result[side].rows[key].weight)" :aria-label="labels[key]+(side==='before'?'试算前':'试算后')" />
            </div>
          </div>
          <template v-for="field in (['personal_total','strategic_base','floor_shortfall'] as const)" :key="field">
            <span>{{ {personal_total:'总资产',strategic_base:'战略基数',floor_shortfall:'底线缺口'}[field] }}</span>
            <span v-for="side in sides" :key="side">{{ maskMoney(fixedDecimal(result[side][field]??'—')) }}</span>
          </template>
          <span>美股占股票</span><span v-for="side in sides" :key="side">{{ pct(result[side].us_share) }}</span>
        </div>
        <p v-if="result.after.over_cap" role="alert">试算后美股占比超过 75% 上限。</p>
        <p>{{ result.floor_delta===null?'该版策略未启用生存底线。':'生存底线缺口变化 '+maskMoney(fixedDecimal(result.floor_delta))+' 元（正数表示缺口扩大）' }}</p>
        <small>股票子类按股票总额计算。基数为零时不显示权重。</small>
      </div>
    </div>
  </section>
</template>
<style scoped>
.trial { overflow-wrap:anywhere; }
.coverage-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr)); gap:10px; margin-bottom:16px; }
.coverage article { padding:12px; background:var(--pam-glass-inset); border:1px solid var(--pam-border-soft); border-radius:var(--pam-control-radius); }
.coverage p { margin:5px 0; font-size:13px; }
.coverage small { display:block; color:var(--pam-warning); }
.trial { scroll-margin-top:calc(160px + var(--pam-safe-top)); }
header,.automatic,.actions { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
h2 { font-size:17px; margin:0; }
header button { margin-left:auto; }
.status-badge,.prompt { background:var(--pam-accent-soft); color:var(--pam-link); border-radius:var(--pam-control-radius); padding:5px 10px; }
p,small { color:var(--pam-muted); line-height:1.6; }
fieldset { border:0; padding:0; margin:14px 0 0; min-width:0; }
.trial-inputs,.comparison { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; align-items:center; }
.trial-inputs { align-items:end; padding:12px; border:1px solid var(--pam-border-soft); border-radius:var(--pam-control-radius); background:var(--pam-glass-inset); }
.trial-inputs label { min-width:0; font-size:13px; color:var(--pam-muted); }
.trial-inputs input,meter { display:block; width:100%; min-width:0; margin-top:6px; }
.trial-inputs input { height:40px; padding:8px; border:1px solid var(--pam-border); background:var(--pam-input-bg); color:var(--pam-ink); border-radius:var(--pam-control-radius); }
.trial-inputs input[readonly] { background:var(--pam-paper); color:var(--pam-muted); }
.automatic { margin:12px 0; }
.automatic input { width:auto; margin:0; }
.actions button { min-height:40px; padding-inline:20px; }
.asset-comparison { display:contents; }
.comparison small { display:block; }
.side { display:none; }
[role=alert] { color:var(--pam-warning); font-weight:600; }
@media (max-width:799px), (pointer:coarse) {
  header button,.actions button { min-height:44px; }
}
@media (max-width:799px) {
  .trial-inputs input { height:44px; font-size:16px; }
  .trial-inputs { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .actions button { flex:1; min-height:44px; padding-inline:6px; }
  .asset-comparison { display:grid; grid-column:1/-1; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; padding:10px; border:1px solid var(--pam-border-soft); background:var(--pam-glass-inset); border-radius:var(--pam-control-radius); }
  .asset-comparison > span { grid-column:1/-1; font-weight:650; }
  .side { display:block; font-size:12px; color:var(--pam-muted); }
  .comparison { gap:8px; font-size:13px; }
}
</style>
