<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import type { ApiClient } from '../api/client'
import FieldControl from '../features/strategy/FieldControl.vue'
import { parseMinor, showMinor } from '../features/finance/contracts'
import FinancialState from '../features/finance/FinancialState.vue'
import { displayValue, parameterFields, goalFields, benchmarkFields, groupSwitchFields, legacyWeights, conservativeDefaults, curveLabels, tenorLabels } from '../features/strategy/fields'
import type { Value } from '../features/strategy/fields'
import { createStrategyModel } from '../features/strategy/model'
const props = defineProps<{ client?: ApiClient }>()
const model = createStrategyModel(props.client ?? api), state = model.state
const monthlyContribution = computed(()=>{
  const goal = state.draft?.goal
  if (!goal?.enabled || goal.annual_contribution == null) return '—'
  return showMinor((BigInt(parseMinor(String(goal.annual_contribution)))+6n)/12n)+' 元'
})
const tab = ref('allocation')
const incomeVisited = ref(false)
const incomeStatus = ref('正在读取收入假设…')
watch(tab, value=>{ if(value==='income')incomeVisited.value=true })
const tabs = { allocation:'配置目标', bond:'债券控制', goals:'长期目标', income:'收入假设' }
const groups = { allocation:'资产配置目标', equity:'股票子类配置', bond:'债券控制', cash:'现金口径', rebalance:'再平衡检查' }
const rows = { allocation:{equity:'股票',bond:'债券',gold:'黄金',investment_cash:'投资现金'}, equity:{sp500:'标普 500',nasdaq100:'纳斯达克 100',china_low_vol_dividend:'A 股红利'} }
const columns = { lower:'目标下限',upper:'目标上限',lower_tolerance:'下限容忍',upper_tolerance:'上限容忍' }
const errors = computed(()=>({...state.validationErrors,...Object.fromEntries(Object.entries(state.fieldErrors).filter(([,v])=>v))}))
const specs = {...parameterFields,...benchmarkFields,...groupSwitchFields}
const form = ref<HTMLElement|null>(null)
const value = (name:string):Value => state.draft?.parameters[name]?.value ?? legacyWeights[name] ?? null
const enabled = (group:string)=>value(`settings.${group}.enabled`)!==false
const durationFields = ['target','lower','upper','lower_tolerance','upper_tolerance'].map(k=>`bond.duration.${k}`)
const mode = computed(()=>value('bond.ytm.mode'))
const ytmFields = computed(()=>['mode',...(mode.value==='FIXED_RANGE'?['lower','upper']:[]),...(mode.value && mode.value!=='DISABLED'?['lower_tolerance','upper_tolerance']:[])].map(k=>`bond.ytm.${k}`))
const bondGroups = computed(()=>[
  {id:'duration',title:'久期设置',names:durationFields,summary:`目标 ${value('bond.duration.target')??'未配置'} 年 · ${value('bond.duration.lower')??'—'}–${value('bond.duration.upper')??'—'} 年`},
  {id:'yield',title:'收益率设置',names:ytmFields.value,summary:displayValue(mode.value,parameterFields['bond.ytm.mode']!)},
  {id:'curve',title:'五类债券权重',names:Object.keys(curveLabels).map(k=>`bond.benchmark.curve.${k}`),summary:`合计 ${total('curve')}%`},
  {id:'tenor',title:'期限点权重',names:Object.keys(tenorLabels).map(k=>`bond.benchmark.tenor.${k}`),summary:`合计 ${total('tenor')}%`},
])
function total(group:string) { return Object.keys(benchmarkFields).filter(k=>k.startsWith(`bond.benchmark.${group}.`)).reduce((sum,k)=>sum+Math.round(Number(value(k))*1000000),0)/10000 }
function reset(group:'allocation'|'bond') {
  for (const [name,v] of Object.entries(conservativeDefaults)) if (group==='bond' ? name.startsWith('bond.') : !name.startsWith('bond.')) model.setParameter(name,v)
  if(group==='bond') for(const name of Object.keys(parameterFields).filter(k=>k.startsWith('bond.ytm.reference.')))model.setParameter(name,null)
}
function change(name:string,v:Value) {
  model.setParameter(name,v)
  if(name==='bond.ytm.mode') {
    for(const key of Object.keys(parameterFields).filter(k=>k.startsWith('bond.ytm.reference.')))model.setParameter(key,null)
    if(v==='FIXED_RANGE') { model.setParameter('bond.ytm.lower','0');model.setParameter('bond.ytm.upper','0.03') }
    else {model.setParameter('bond.ytm.lower',null);model.setParameter('bond.ytm.upper',null)}
    if(v==='DISABLED'||v===null) {model.setParameter('bond.ytm.lower_tolerance',null);model.setParameter('bond.ytm.upper_tolerance',null)}
  }
}
async function focusField(path:string) {
  if(path.startsWith('bond.'))tab.value='bond'
  else if(path.startsWith('goal.'))tab.value='goals'
  else tab.value='allocation'
  await nextTick()
  const field=form.value?.querySelector<HTMLElement>(`[data-strategy-field="${path}"]`)
  for(let p=field?.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')(p as HTMLDetailsElement).open=true
  field?.querySelector<HTMLButtonElement>('button')?.click();await nextTick();field?.querySelector<HTMLElement>('input,select,button')?.focus()
}
const status = computed(()=>state.recovery?'保存结果待确认':state.pending?'保存中…':Object.keys(errors.value).length?'需检查输入':model.dirtyCount.value?'填写中…':state.saved?'已自动保存':'参数已应用')
onMounted(()=>model.load())
onBeforeUnmount(()=>model.dispose())
useAutoRefresh(()=>model.load(true),()=>state.pending||model.dirtyCount.value>0||state.recovery||!!state.error||!!Object.keys(errors.value).length)
</script>

<template>
  <section class="strategy-page">
    <div class="strategy-status" role="status"><span>{{ tab==='income' ? incomeStatus : status }}</span><small v-if="state.current && tab!=='income'" data-current-version>生效版本 {{ state.current.id.slice(0,8) }} · {{ state.activationDate.slice(0,10) }}</small></div>
    <div v-if="state.error" class="error-message" role="alert">{{ state.error }} <button :disabled="state.pending" @click="model.load(true)">查询当前参数</button></div>
    <p v-if="state.notice" class="session-message">{{ state.notice }}</p>
    <div v-if="state.recovery" class="common-card"><p>上次保存结果待确认，草稿和原请求已保留。</p><button :disabled="state.pending" @click="model.load(true)">查询当前版本</button><button :disabled="state.pending||!state.recoveryReady" @click="model.retryOriginal()">按原请求重试</button></div>
    <nav class="strategy-tabs" aria-label="参数分类"><button v-for="(title,key) in tabs" :key="key" type="button" :data-strategy-tab="key" :class="{active:tab===key}" :aria-pressed="tab===key" @click="tab=key">{{ title }}</button></nav>
    <div v-if="state.draft" ref="form">
      <div v-show="tab==='allocation'">
        <div class="section-head"><h2>配置目标</h2><button :disabled="state.recovery" data-reset-group="allocation" @click="reset('allocation')">恢复本组默认</button></div>
        <section v-for="(buckets,group) in rows" :key="group" class="common-card">
          <div class="section-head"><h3>{{ groups[group] }}</h3><label><input type="checkbox" :checked="enabled(group)" :disabled="state.recovery" @change="model.setGroup(`settings.${group}.enabled`,($event.target as HTMLInputElement).checked)">启用</label></div>
          <div class="table-scroll"><table><thead><tr><th>类别</th><th v-for="(title,part) in columns" :key="part">{{ title }}</th></tr></thead><tbody><tr v-for="(label,bucket) in buckets" :key="bucket"><th>{{ label }}</th><td v-for="(_,part) in columns" :key="part"><FieldControl :name="`${group}.${bucket}.${part}`" :spec="specs[`${group}.${bucket}.${part}`]!" :value="value(`${group}.${bucket}.${part}`)" :error="errors[`${group}.${bucket}.${part}`]" :disabled="state.recovery||!enabled(group)" hide-label @change="change(`${group}.${bucket}.${part}`,$event)" @error="model.fieldError(`${group}.${bucket}.${part}`,$event)" /></td></tr></tbody></table></div>
        </section>
        <div class="allocation-options"><section v-for="group in ['cash','rebalance']" :key="group" class="common-card"><div class="section-head"><h3>{{ groups[group as keyof typeof groups] }}</h3><label><input type="checkbox" :checked="enabled(group)" :disabled="state.recovery" @change="model.setGroup(`settings.${group}.enabled`,($event.target as HTMLInputElement).checked)">启用</label></div><div class="fields"><FieldControl v-for="[name,spec] in Object.entries(parameterFields).filter(([name])=>name.startsWith(group==='cash'?'cash.':'rebalance.'))" :key="name" :name="name" :spec="spec" :value="value(name)" :disabled="state.recovery||!enabled(group)" :error="errors[name]" @change="change(name,$event)" @error="model.fieldError(name,$event)" /></div></section>
        </div>
      </div>
      <div v-show="tab==='bond'">
        <div class="section-head"><h2>债券控制</h2><label><input type="checkbox" :checked="enabled('bond')" :disabled="state.recovery" @change="model.setGroup('settings.bond.enabled',($event.target as HTMLInputElement).checked)">启用</label><button :disabled="state.recovery" data-reset-group="bond" @click="reset('bond')">恢复本组默认</button></div>
        <details v-for="group in bondGroups" v-show="!['curve','tenor'].includes(group.id)||mode==='WEIGHTED_BENCHMARK'" :key="group.id" class="common-card bond-disclosure" :data-bond-group="group.id"><summary><strong>{{ group.title }}</strong><span>{{ group.summary }}</span><span v-if="group.names.some(name=>errors[name])" class="field-error">需检查输入</span></summary><div class="fields"><FieldControl v-for="name in group.names" :key="name" :name="name" :spec="specs[name]!" :value="value(name)" :error="errors[name]" :disabled="state.recovery||!enabled('bond')" @change="change(name,$event)" @error="model.fieldError(name,$event)" /></div></details>
      </div>
      <section v-show="tab==='goals'" class="common-card"><div class="section-head"><h2>长期目标</h2><label><input type="checkbox" :checked="state.draft.goal.enabled===true" :disabled="state.recovery" @change="model.setGoal('enabled',($event.target as HTMLInputElement).checked)">启用</label></div><div class="fields"><FieldControl v-for="[name,spec] in Object.entries(goalFields).filter(([name])=>!['enabled','monthly_living_expense'].includes(name))" :key="name" :name="'goal.'+name" :spec="spec" :value="state.draft.goal[name]!" :error="errors['goal.'+name]" :disabled="state.recovery||!state.draft.goal.enabled" @change="model.setGoal(name,$event)" @error="model.fieldError('goal.'+name,$event)" /></div><dl class="goal-summary" aria-label="目标计划摘要"><dt>月均计划投入</dt><dd>{{ monthlyContribution }}</dd></dl></section>
      <div v-show="tab==='income'"><FinancialState v-if="incomeVisited" :transport="props.client??api" section="assumptions" @assumption-status="incomeStatus=$event" /></div>
      <ul v-if="Object.keys(errors).length" class="validation-summary" data-validation-summary><li v-for="(message,path) in errors" :key="path"><button :data-error-field="path" @click="focusField(path)">{{ (path.startsWith('goal.')?goalFields[path.slice(5)]:specs[path])?.label }}：{{ message }}</button></li></ul>
    </div>
  </section>
</template>

<style scoped>
.strategy-page{max-width:1240px;margin:auto;min-width:0}.strategy-status,.section-head,.strategy-tabs{display:flex;align-items:center;gap:16px;flex-wrap:wrap}.strategy-status{justify-content:space-between;min-height:38px;color:var(--pam-muted);font-size:12px}.strategy-tabs{border-bottom:1px solid var(--pam-border);margin-bottom:20px;gap:4px}.strategy-tabs button{border:0;background:transparent;padding:12px 18px;color:var(--pam-muted)}.strategy-tabs button.active{background:var(--pam-accent-soft);color:var(--pam-accent);border-bottom:2px solid var(--pam-accent)}h2{font-size:17px;margin:0}h3{font-size:15px;margin:0}.section-head{margin-bottom:18px}.section-head button:last-child{margin-left:auto}.section-head label{display:flex;gap:7px;align-items:center;font-size:13px}.common-card{margin-top:16px;padding:22px}.fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}.table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;min-width:650px}th,td{padding:13px 10px;text-align:left;color:var(--pam-text);border-bottom:1px solid var(--pam-border-soft)}thead th{font-size:12px;color:var(--pam-muted);background:var(--pam-inset)}.bond-disclosure{padding:0}.bond-disclosure summary{cursor:pointer;padding:20px 22px;display:flex;gap:20px;align-items:center;list-style:none}.bond-disclosure summary::-webkit-details-marker{display:none}.bond-disclosure summary::after{content:'⌄';margin-left:auto}.bond-disclosure[open] summary::after{content:'⌃'}.bond-disclosure summary span{font-size:12px;color:var(--pam-muted)}.bond-disclosure .fields{padding:4px 22px 24px}.field-error,:deep(.field-error){color:var(--pam-danger)!important}.validation-summary{font-size:12px;padding-left:20px}.validation-summary button{color:var(--pam-danger);text-align:left;background:none;border:0;padding:4px}:deep(.strategy-field){min-width:0}:deep(.strategy-field label){display:block;color:var(--pam-muted);font-size:12px;margin-bottom:7px}:deep(.strategy-value){border:0;background:none;color:var(--pam-text);padding:3px 0;text-align:left;cursor:text;font-weight:600}:deep(.strategy-field input:not([type=checkbox])),:deep(.strategy-field select){max-width:100%;min-width:0;border:1px solid var(--pam-border);background:var(--pam-surface);color:var(--pam-text);padding:5px 7px;border-radius:4px}:deep(.field-help){font-size:11px;display:block;color:var(--pam-muted);margin-top:5px}@media(max-width:740px){.fields{grid-template-columns:repeat(2,minmax(0,1fr))}.common-card{padding:16px}.bond-disclosure{padding:0}.bond-disclosure summary{padding:18px 16px;gap:12px;flex-wrap:wrap}}@media(max-width:430px){.fields{grid-template-columns:1fr}.strategy-tabs button{padding:10px}.section-head{gap:12px}}
</style>
<style scoped>
.allocation-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(18rem,100%),1fr));gap:1rem;align-items:start}
.allocation-options .common-card{margin-block:0}
.goal-summary{display:flex;justify-content:space-between;gap:1rem;align-items:baseline;border-top:1px solid var(--pam-border);padding-top:1rem}
.goal-summary dd{margin:0;font-variant-numeric:tabular-nums}
</style>
