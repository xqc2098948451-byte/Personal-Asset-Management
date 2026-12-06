<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import { readEnvelope, metric } from '../features/read/contracts'
import { shape } from '../features/read/decode'
import { useResource } from '../features/read/resource'
import { api } from '../api/client'
import type { ApiClient } from '../api/client'
import GoalSummary from '../features/strategy/GoalSummary.vue'
import FieldControl from '../features/strategy/FieldControl.vue'
import { parseMinor, showMinor } from '../features/finance/contracts'
import FinancialState from '../features/finance/FinancialState.vue'
import { displayValue, parameterFields, goalFields, benchmarkFields, groupSwitchFields, legacyWeights, conservativeDefaults, curveLabels, tenorLabels } from '../features/strategy/fields'
import type { Value } from '../features/strategy/fields'
import { createStrategyModel } from '../features/strategy/model'
const props = defineProps<{ client?: ApiClient }>()
const client = props.client ?? api
const publishedGoal = useResource(async () => {
  const result = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1',
    shape({ net_assets: value => value === undefined ? null : metric(value) }))
  const net = result.data.net_assets
  return { strategyId: result.strategy_version_id, generation: result.data_generation,
    net: net?.state === 'EVALUATED' && net.unit === 'CNY' ? net.value : null }
}, { key: 'strategy:goal-net', transport: client }, { immediate: false })
const refreshAfterSave = usePostSaveRefresh(publishedGoal.refresh, () => publishedGoal.value.value?.generation, client)
const model = createStrategyModel(client, { onSaved: refreshAfterSave }), state = model.state
const goalNet = computed(() => {
  const snapshot = publishedGoal.value.value
  return snapshot && snapshot.strategyId === state.current?.id ? snapshot.net : null
})
const monthlyContribution = computed(()=>{
  const goal = state.draft?.goal
  if (!goal?.enabled || goal.annual_contribution == null) return '—'
  return showMinor((BigInt(parseMinor(String(goal.annual_contribution)))+6n)/12n)+' 元'
})
const tab = ref('allocation')
const incomeVisited = ref(false)
const incomeStatus = ref('正在读取收入假设…')
watch(tab, value=>{ if(value==='income')incomeVisited.value=true })
watch([tab, () => !!state.current], ([active, hasCurrent]) => {
  if (active === 'goals' && hasCurrent && !publishedGoal.busy.value) void publishedGoal.refresh()
})
const tabs = { allocation:'配置目标', bond:'债券控制', goals:'长期目标', income:'收入假设' }
const groups = { allocation:'资产配置目标', equity:'股票子类配置', bond:'债券控制', cash:'现金口径', rebalance:'再平衡检查' }
const mainGoalFields = ['target_assets', 'target_date', 'annual_contribution']
const otherGoalFields = Object.keys(goalFields).filter(name => !['enabled', 'monthly_living_expense', ...mainGoalFields].includes(name))
const rows = { allocation:{equity:'股票',bond:'债券',gold:'黄金',investment_cash:'投资现金'}, equity:{sp500:'标普 500',nasdaq100:'纳斯达克 100',china_low_vol_dividend:'A股红利'} }
const columns = { lower:'目标下限（%）',upper:'目标上限（%）',lower_tolerance:'下限容忍（百分点）',upper_tolerance:'上限容忍（百分点）' }
const errors = computed(()=>({...state.validationErrors,...Object.fromEntries(Object.entries(state.fieldErrors).filter(([,v])=>v))}))
const specs = {...parameterFields,...benchmarkFields,...groupSwitchFields}
const form = ref<HTMLElement|null>(null)
const value = (name:string):Value => state.draft?.parameters[name]?.value ?? legacyWeights[name] ?? null
const enabled = (group:string)=>value(`settings.${group}.enabled`)!==false
const durationFields = ['target','lower','upper','lower_tolerance','upper_tolerance'].map(k=>`bond.duration.${k}`)
const mode = computed(()=>value('bond.ytm.mode'))
const ytmFields = computed(()=>['mode',...(mode.value==='FIXED_RANGE'?['lower','upper']:[]),...(mode.value && mode.value!=='DISABLED'?['lower_tolerance','upper_tolerance']:[])].map(k=>`bond.ytm.${k}`))
const durationSummary = computed(() => {
  const target = displayValue(value('bond.duration.target'), parameterFields['bond.duration.target']!)
  const lower = value('bond.duration.lower'), upper = value('bond.duration.upper')
  return lower === null && upper === null ? '目标 ' + target : `目标 ${target} · ${lower ?? '—'}–${upper ?? '—'} 年`
})
const bondGroups = computed(()=>[
  {id:'duration',title:'久期设置',names:durationFields,summary:durationSummary.value},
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
  field?.querySelector<HTMLElement>('input,select')?.focus()
}
const status = computed(()=>state.recovery?'保存结果待确认':state.pending?'保存中…':Object.keys(errors.value).length?'需检查输入':model.dirtyCount.value?'填写中…':state.saved?'已自动保存':'参数已应用')
onMounted(()=>model.load())
onBeforeUnmount(()=>model.dispose())
useAutoRefresh(()=>model.load(true),()=>state.pending||model.dirtyCount.value>0||state.recovery||!!state.error||!!Object.keys(errors.value).length)
</script>

<template>
  <section class="strategy-page">
    <h1 class="visually-hidden">计算参数</h1>
    <div class="strategy-status" role="status"><span>{{ tab==='income' ? incomeStatus : status }}</span><small v-if="state.current && tab!=='income'" data-current-version :title="state.current.id">当前生效 · <time :datetime="state.activationDate.slice(0, 10)">{{ state.activationDate.slice(0, 10) }}</time></small></div>
    <div v-if="state.error" class="error-message" role="alert">{{ state.error }} <button :disabled="state.pending" @click="model.load(true)">查询当前参数</button></div>
    <p v-if="state.notice" class="session-message">{{ state.notice }}</p>
    <div v-if="state.recovery" class="strategy-recovery bento-card"><p>上次保存结果待确认，草稿和原请求已保留。</p><button :disabled="state.pending" @click="model.load(true)">查询当前版本</button><button :disabled="state.pending||!state.recoveryReady" @click="model.retryOriginal()">按原请求重试</button></div>
    <nav class="strategy-tabs" aria-label="参数分类"><button v-for="(title,key) in tabs" :key="key" type="button" :data-strategy-tab="key" :class="{active:tab===key}" :aria-pressed="tab===key" @click="tab=key">{{ title }}</button></nav>
    <div v-if="state.draft" ref="form">
      <div v-show="tab==='allocation'" class="strategy-content bento-card">
        <div class="section-head"><h2>配置目标</h2><button :disabled="state.recovery" data-reset-group="allocation" @click="reset('allocation')">恢复本组默认</button></div>
        <section v-for="(buckets,group) in rows" :key="group" class="allocation-group">
          <div class="section-head"><h3>{{ groups[group] }}</h3><label><input type="checkbox" :checked="enabled(group)" :disabled="state.recovery" @change="model.setGroup(`settings.${group}.enabled`,($event.target as HTMLInputElement).checked)">启用</label></div>
          <div class="table-scroll" tabindex="0" :aria-label="group === 'allocation' ? '资产配置比例及容忍' : '股票配置比例及容忍'"><table role="table"><thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">类别</th><th v-for="(title,part) in columns" :key="part" scope="col" role="columnheader">{{ title }}</th></tr></thead><tbody role="rowgroup"><tr v-for="(label,bucket) in buckets" :key="bucket" role="row"><th scope="row" role="rowheader">{{ label }}</th><td v-for="(title,part) in columns" :key="part" role="cell"><span class="allocation-field-label" aria-hidden="true">{{ title }}</span><FieldControl :name="`${group}.${bucket}.${part}`" :spec="specs[`${group}.${bucket}.${part}`]!" :value="value(`${group}.${bucket}.${part}`)" :error="errors[`${group}.${bucket}.${part}`]" :disabled="state.recovery||!enabled(group)" hide-label @change="change(`${group}.${bucket}.${part}`,$event)" @error="model.fieldError(`${group}.${bucket}.${part}`,$event)" /></td></tr></tbody></table></div>
        </section>
        <div class="allocation-options"><section v-for="group in ['cash','rebalance']" :key="group" class="allocation-option common-card"><div class="section-head"><h3>{{ groups[group as keyof typeof groups] }}</h3><label><input type="checkbox" :checked="enabled(group)" :disabled="state.recovery" @change="model.setGroup(`settings.${group}.enabled`,($event.target as HTMLInputElement).checked)">启用</label></div><div class="fields"><FieldControl v-for="[name,spec] in Object.entries(parameterFields).filter(([name])=>name.startsWith(group==='cash'?'cash.':'rebalance.'))" :key="name" :name="name" :spec="spec" :value="value(name)" :disabled="state.recovery||!enabled(group)" :error="errors[name]" @change="change(name,$event)" @error="model.fieldError(name,$event)" /></div></section>
        </div>
      </div>
      <div v-show="tab==='bond'" class="strategy-content bento-card">
        <div class="section-head"><h2>债券控制</h2><label><input type="checkbox" :checked="enabled('bond')" :disabled="state.recovery" @change="model.setGroup('settings.bond.enabled',($event.target as HTMLInputElement).checked)">启用</label><button :disabled="state.recovery" data-reset-group="bond" @click="reset('bond')">恢复本组默认</button></div>
        <section v-for="group in bondGroups" v-show="!['curve','tenor'].includes(group.id)||mode==='WEIGHTED_BENCHMARK'" :key="group.id" class="bond-settings" :data-bond-group="group.id">
          <header class="settings-heading">
            <h3>{{ group.title }}</h3><span>{{ group.summary }}</span>
            <span v-if="group.names.some(name=>errors[name])" class="field-error">需检查输入</span>
          </header>
          <p v-if="group.id === 'duration'" class="duration-hint">理想目标仅作债券页参考；下限和上限用于总览达标判定；容忍度为超出区间后的警告缓冲。</p>
          <div class="fields"><FieldControl v-for="name in group.names" :key="name" :name="name" :spec="specs[name]!" :value="value(name)" :error="errors[name]" :disabled="state.recovery||!enabled('bond')" @change="change(name,$event)" @error="model.fieldError(name,$event)" /></div></section>
      </div>
      <section v-show="tab==='goals'" class="strategy-content bento-card">
        <div class="section-head"><h2>长期目标</h2><label><input type="checkbox" :checked="state.draft.goal.enabled===true" :disabled="state.recovery" @change="model.setGoal('enabled',($event.target as HTMLInputElement).checked)">启用</label></div>
        <div class="goal-scenario">
          <div class="fields goal-main"><FieldControl v-for="name in mainGoalFields" :key="name" :name="'goal.'+name" :spec="goalFields[name]!" :value="state.draft.goal[name]!" :error="errors['goal.'+name]" :disabled="state.recovery||!state.draft.goal.enabled" @change="model.setGoal(name,$event)" @error="model.fieldError('goal.'+name,$event)" /></div>
          <GoalSummary v-if="tab === 'goals' && state.current" :net="goalNet" :error="publishedGoal.error.value" :target="state.draft.goal.target_assets" :enabled="state.draft.goal.enabled === true" :contribution="monthlyContribution" @retry="publishedGoal.refresh" />
        </div>
        <section class="goal-assumptions"><h3 class="settings-heading">其他规划假设</h3><div class="fields">
          <FieldControl v-for="name in otherGoalFields" :key="name" :name="'goal.'+name" :spec="goalFields[name]!" :value="state.draft.goal[name]!" :error="errors['goal.'+name]" :disabled="state.recovery||!state.draft.goal.enabled" @change="model.setGoal(name,$event)" @error="model.fieldError('goal.'+name,$event)" />
        </div></section>
      </section>
      <div v-show="tab==='income'" class="strategy-content bento-card"><FinancialState v-if="incomeVisited" :transport="client" section="assumptions" @saved="refreshAfterSave(undefined,$event)" @assumption-status="incomeStatus=$event" /></div>
      <ul v-if="Object.keys(errors).length" class="validation-summary" data-validation-summary><li v-for="(message,path) in errors" :key="path"><button :data-error-field="path" @click="focusField(path)">{{ (path.startsWith('goal.')?goalFields[path.slice(5)]:specs[path])?.label }}：{{ message }}</button></li></ul>
    </div>
  </section>
</template>

<style scoped src="../features/strategy/strategy.css"></style>
