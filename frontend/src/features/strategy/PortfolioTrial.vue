<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ApiError, type ApiClient } from '../../api/client'
import { readEnvelope } from '../read/contracts'
import { bool, decimal, nullable, shape } from '../read/decode'
import { fixedDecimal, percent } from '../read/format'
import { assets, labels } from './allocation'

const props = defineProps<{client:ApiClient; version:string}>()
const legs = assets.filter(k=>k!=='equity')
const changes = reactive<Record<string,string>>({})
const row = shape({ weight:nullable(decimal) })
const snapshot = shape({ personal_total:decimal, strategic_base:decimal, us_share:nullable(decimal),
  over_cap:nullable(bool), floor_shortfall:nullable(decimal),
  rows:shape({ equity:row, cash:row, bond:row, gold:row, sp500:row, nasdaq100:row, china_low_vol_dividend:row }) })
const decode = shape({ before:snapshot, after:snapshot, floor_delta:nullable(decimal) })
const result = ref<ReturnType<typeof decode>>()
const busy = ref(false), error = ref('')
const sides = ['before','after'] as const
const pct = (v:string|null) => v===null?'—':percent(v,2)+'%'
watch(changes,()=>{ result.value=undefined; error.value='' },{flush:'sync'})
async function calculate() {
  if (busy.value) return
  busy.value=true
  result.value=undefined
  error.value=''
  try {
    const body = Object.fromEntries(legs.map(k=>[k,changes[k]?.trim()||'0']))
    const response = readEnvelope(await props.client.request('/api/v1/portfolio/trial/',{method:'POST',body}),'asset-read-v1',decode)
    if (response.strategy_version_id!==props.version) { error.value='当前策略尚无同版估值。'; return }
    result.value=response.data
  } catch (e) {
    error.value=e instanceof ApiError && e.code==='TRIAL_NEGATIVE_BALANCE'?'调整后余额不足，请核对卖出额和可用现金。':
      e instanceof ApiError && e.status===400?'请输入金额，最多两位小数。':'试算不可用，请核对当前估值和生存底线输入后重试。'
  } finally { busy.value=false }
}
</script>
<template>
  <details class="bento-card trial">
    <summary>全资产试算</summary>
    <p>仅模拟，不改变真实账本、持仓或定投。各项独立增减（元），买入填正数，卖出填负数。用现金买入时请同时填写现金负数。</p>
    <p>现金按策略口径调整，重算底线占用，不含在途申购。新增债券不计入合格短债，卖出优先扣减合格短债。</p>
    <form @submit.prevent="calculate">
      <fieldset :disabled="busy">
        <label v-for="key in legs" :key="key">{{ labels[key] }}
          <input v-model="changes[key]" type="text" placeholder="0.00" maxlength="20" pattern="-?[0-9]{1,16}([.][0-9]{1,2})?">
        </label>
        <button>{{ busy?'计算中…':'开始试算' }}</button>
        <button type="button" @click="legs.forEach(k=>changes[k]='')">清空</button>
      </fieldset>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="result" aria-live="polite">
      <div class="comparison"><strong>配置权重</strong><strong>试算前</strong><strong>试算后</strong>
        <template v-for="key in assets" :key="key">
          <span>{{ labels[key] }}</span>
          <div v-for="side in sides" :key="side">{{ pct(result[side].rows[key].weight) }}
            <meter v-if="result[side].rows[key].weight!==null" :value="Number(result[side].rows[key].weight)" :aria-label="labels[key]+(side==='before'?'试算前':'试算后')" />
          </div>
        </template>
        <template v-for="field in (['personal_total','strategic_base','floor_shortfall'] as const)" :key="field">
          <span>{{ {personal_total:'总资产',strategic_base:'战略基数',floor_shortfall:'底线缺口'}[field] }}</span>
          <span v-for="side in sides" :key="side">{{ fixedDecimal(result[side][field]??'—') }}</span>
        </template>
        <span>美股占股票</span><span v-for="side in sides" :key="side">{{ pct(result[side].us_share) }}</span>
      </div>
      <p v-if="result.after.over_cap" role="alert">试算后美股占比超过 75% 上限。</p>
      <p>{{ result.floor_delta===null?'该版策略未启用生存底线。':'生存底线缺口变化 '+fixedDecimal(result.floor_delta)+' 元（正数表示缺口扩大）' }}</p>
      <small>股票子类按股票总额计算。基数为零时不显示权重。</small>
    </div>
  </details>
</template>
<style scoped>
.trial{padding:16px;margin-bottom:14px;font-size:14px}
summary{cursor:pointer;font-weight:600}
p,small{color:var(--pam-muted)}
fieldset,.comparison{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px;align-items:end;border:none;padding:0;margin:16px 0;min-width:0}
input,meter{display:block;width:100%;min-width:0;margin-top:6px}
input{padding:9px;border:1px solid var(--pam-border-soft);background:var(--pam-surface);color:inherit;border-radius:8px}
.comparison{grid-template-columns:1fr 1fr 1fr;font-variant-numeric:tabular-nums;align-items:center;overflow-wrap:anywhere}
[role=alert]{color:var(--pam-warning);font-weight:600}
</style>
