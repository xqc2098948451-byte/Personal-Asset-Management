<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import { showMinor } from '../finance/contracts'
import { computed, reactive, ref, watch } from 'vue'
import { ApiError, type ApiClient } from '../../api/client'
import { readEnvelope } from '../read/contracts'
import { bool, decimal, nullable, shape } from '../read/decode'
import { fixedDecimal, percent } from '../read/format'
import { assets, labels, scaled, display } from './allocation'

const props = defineProps<{client:ApiClient; version:string; runId:string|null; dataGeneration:number|null}>()
const legs = assets.filter(k=>k!=='equity')
const changes = reactive<Record<string,string>>({})
const row = shape({ weight:nullable(decimal), boundary_gap:v=>v==null?null:decimal(v) })
const snapshot = shape({ personal_total:decimal, strategic_base:decimal, us_share:nullable(decimal),
  over_cap:nullable(bool), floor_shortfall:nullable(decimal),
  rows:shape({ equity:row, cash:row, bond:row, gold:row, sp500:row, nasdaq100:row, china_low_vol_dividend:row }) })
const decode = shape({ before:snapshot, after:snapshot, floor_delta:nullable(decimal) })
const result = ref<ReturnType<typeof decode>>()
const busy = ref(false), error = ref('')
const sides = ['before','after'] as const
const pct = (v:string|null) => v===null?'—':percent(v,2)+'%'
const panel = ref<HTMLDetailsElement>()
const automatic = ref(false)
const balancedCash = computed(()=>{
  let total = 0n
  for (const key of legs) {
    if (key==='cash') continue
    const text = changes[key]?.trim() || '0'
    if (!/^-?[0-9]{1,16}([.][0-9]{1,2})?$/.test(text)) return ''
    const [whole, fraction=''] = text.split('.')
    total += BigInt(whole+fraction.padEnd(2,'0'))
  }
  return showMinor(-total)
})
let revision = 0
function invalidate() {
  revision++
  result.value=undefined
  error.value=''
}
watch([changes,automatic],invalidate,{flush:'sync'})
watch(()=>[props.version,props.runId,props.dataGeneration],()=>{
  invalidate()
  for (const key of legs) changes[key]=''
},{flush:'sync'})
function applyPlan(values:Record<string,string>) {
  invalidate()
  Object.assign(changes,values)
  automatic.value=true
  if (panel.value) panel.value.open=true
}
defineExpose({applyPlan})
async function calculate() {
  if (busy.value || props.runId===null || props.dataGeneration===null) return
  const submitted = revision
  busy.value=true
  result.value=undefined
  error.value=''
  try {
    const body = Object.fromEntries(legs.map(k=>[k,changes[k]?.trim()||'0']))
    if (automatic.value) body.cash=balancedCash.value
    const response = readEnvelope(await props.client.request('/api/v1/portfolio/trial/',{method:'POST',body}),'asset-read-v1',decode)
    if (submitted!==revision) return
    if (response.run_id!==props.runId || response.data_generation!==props.dataGeneration) {
      error.value='估值批次已变化，请刷新配置后重新试算。'
      return
    }
    if (response.strategy_version_id!==props.version) { error.value='当前策略尚无同版估值。'; return }
    result.value=response.data
  } catch (e) {
    if (submitted!==revision) return
    error.value=e instanceof ApiError && e.code==='TRIAL_NEGATIVE_BALANCE'?'调整后余额不足，请核对卖出额和可用现金。':
      e instanceof ApiError && e.status===400?'请输入金额，最多两位小数。':'试算不可用，请核对当前估值和生存底线输入后重试。'
  } finally { busy.value=false }
}
</script>
<template>
  <details ref="panel" class="bento-card trial">
    <summary>全资产试算</summary>
    <p>仅模拟，不改变真实账本、持仓或定投。各项独立增减（元），买入填正数，卖出填负数。手动模式下用现金买入请同时填写现金负数。</p>
    <p>现金按策略口径调整，重算底线占用，不含在途申购。新增债券不计入合格短债，卖出优先扣减合格短债。</p>
    <p v-if="runId===null || dataGeneration===null" role="status">等待同版估值，请刷新配置偏差与下一笔。</p>
    <form @submit.prevent="calculate">
      <fieldset :disabled="busy">
        <label v-for="key in legs" :key="key">{{ labels[key] }}
          <input v-if="automatic && key==='cash'" :value="balancedCash" readonly>
          <input v-else v-model="changes[key]" type="text" placeholder="0.00" maxlength="20" pattern="-?[0-9]{1,16}([.][0-9]{1,2})?">
        </label>
        <label><input v-model="automatic" type="checkbox">自动从现金扣除净买入</label>
        <button :disabled="runId===null || dataGeneration===null">{{ busy?'计算中…':'开始试算' }}</button>
        <button type="button" @click="legs.forEach(k=>changes[k]='')">清空</button>
      </fieldset>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="result" aria-live="polite">
      <p>净外部变动 {{ maskMoney(display(scaled(result.after.personal_total)-scaled(result.before.personal_total))) }} 元 · 边界缺口为正表示不足，负值表示超额。</p>
      <div class="comparison"><strong>配置权重</strong><strong>试算前</strong><strong>试算后</strong>
        <template v-for="key in assets" :key="key">
          <span>{{ labels[key] }}</span>
          <div v-for="side in sides" :key="side">{{ pct(result[side].rows[key].weight) }}
            <small>边界缺口 {{ maskMoney(fixedDecimal(result[side].rows[key].boundary_gap ?? '—')) }}</small>
            <meter v-if="result[side].rows[key].weight!==null" :value="Number(result[side].rows[key].weight)" :aria-label="labels[key]+(side==='before'?'试算前':'试算后')" />
          </div>
        </template>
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
  </details>
</template>
<style scoped>
.trial{padding:16px;margin-bottom:14px;font-size:14px}
summary{cursor:pointer;font-weight:600}
p,small{color:var(--pam-muted)}
fieldset,.comparison{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px;align-items:end;border:none;padding:0;margin:16px 0;min-width:0}
input[type=checkbox]{width:auto;display:inline}
.comparison small{display:block}
input,meter{display:block;width:100%;min-width:0;margin-top:6px}
input{padding:9px;border:1px solid var(--pam-border-soft);background:var(--pam-surface);color:inherit;border-radius:8px}
.comparison{grid-template-columns:1fr 1fr 1fr;font-variant-numeric:tabular-nums;align-items:center;overflow-wrap:anywhere}
[role=alert]{color:var(--pam-warning);font-weight:600}
</style>
