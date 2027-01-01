<script setup lang="ts">
import { amount } from '../features/read/format'
import { privacyMode } from '../features/theme/privacy'
import { routeLocationKey, useRoute } from 'vue-router'
import ScenarioComparison from '../features/strategy/ScenarioComparison.vue'
import { inject, computed, nextTick, onActivated, onDeactivated, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import { readEnvelope, metric } from '../features/read/contracts'
import { shape } from '../features/read/decode'
import { useResource } from '../features/read/resource'
import { api } from '../api/client'
import type { ApiClient } from '../api/client'
import PortfolioTrial from '../features/strategy/PortfolioTrial.vue'
import { capitalStatus } from '../features/strategy/capital'
import CapitalStatus from '../features/strategy/CapitalStatus.vue'
import { record } from '../features/read/decode'
import GoalSummary from '../features/strategy/GoalSummary.vue'
import FieldControl from '../features/strategy/FieldControl.vue'
import { parseMinor, showMinor } from '../features/finance/contracts'
import FinancialState from '../features/finance/FinancialState.vue'
import { displayValue, allFields, v4Fields, parameterFields, goalFields, legacyWeights, conservativeDefaults, curveLabels, tenorLabels } from '../features/strategy/fields'
import type { Value } from '../features/strategy/fields'
import { createStrategyModel, parseCandidate, ROOT } from '../features/strategy/model'
const props = defineProps<{ client?: ApiClient }>()
const client = props.client ?? api
const trial = ref<InstanceType<typeof PortfolioTrial>>()
const executionOverview = useResource(async () => {
  const version = state.current
  if (!version || client.state?.authenticated === false) return null
  const result = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1', shape({}))
  if (result.strategy_version_id !== version.id) return null
  return { versionId: version.id, runId: result.run_id, dataGeneration: result.data_generation }
}, { key: 'strategy:execution-batch', transport: client }, { immediate: false, retainErrorWhileRefreshing: true })
const batch = computed(() => {
  const snapshot = executionOverview.value.value
  return !executionOverview.error.value && snapshot && snapshot.versionId === state.current?.id
    ? { runId: snapshot.runId, dataGeneration: snapshot.dataGeneration }
    : null
})
const publishedGoal = useResource(async () => {
  const result = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1',
    shape({ net_assets: value => value === undefined ? null : metric(value) }))
  const net = result.data.net_assets
  return { strategyId: result.strategy_version_id, generation: result.data_generation,
    net: net?.state === 'EVALUATED' && net.unit === 'CNY' ? net.value : null }
}, { key: 'strategy:goal-net', transport: client }, { immediate: false })
const refreshAfterSave = usePostSaveRefresh(publishedGoal.refresh, () => publishedGoal.value.value?.generation, client)
const model = createStrategyModel(client, { onSaved: refreshAfterSave }), state = model.state
watch([() => state.current?.id, () => client.state?.accountId, () => client.state?.authenticated], () => {
  executionOverview.value.value = null
  if (executionVisited.value && state.current) void executionOverview.refresh()
}, { flush: 'sync' })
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
const executionVisited = ref(false)
const assessment = ref<ReturnType<typeof capitalStatus>>()
const capitalAlert = computed(() => {
  const data = assessment.value
  if (!data) return ''
  const { report, phase } = data
  const alerts = [
    report.floor.state === 'SHORTFALL' && '生存底线不足',
    report.drawdown_alert ? '组合回撤告警' : (report.tactical_frozen || phase !== 'ACTIVE') && '战术操作已冻结',
    (phase === 'REARM_PENDING' || data.can_confirm) && '目标 G 待确认恢复',
  ].filter(Boolean)
  return alerts.length ? (data.current ? '' : '上次评估已过期 · ') + alerts.join(' · ') : ''
})
// Once mounted, CapitalStatus owns refreshes, including command receipts.
async function readAlert() {
  const version = state.current
  if (!version || version.schema_version !== 4 || executionVisited.value) return
  let data
  try { data = capitalStatus(await client.request(ROOT + 'capital/'), version.id) }
  catch { data = undefined }
  if (!executionVisited.value && state.current?.id === version.id) assessment.value = data
}
watch(() => state.current?.id, () => { assessment.value = undefined; void readAlert() })
useAutoRefresh(readAlert, () => executionVisited.value)
const incomeVisited = ref(false)
const incomeStatus = ref('正在读取收入假设…')
watch(tab, value => {
  if (value === 'income') incomeVisited.value = true
  if (value === 'execution') {
    const firstVisit = !executionVisited.value
    executionVisited.value = true
    if (firstVisit && state.current && !executionOverview.busy.value) void executionOverview.refresh()
  }
}, { immediate: true })
useAutoRefresh(() => executionOverview.refresh(), () => !executionVisited.value || tab.value !== 'execution' || !state.current || executionOverview.busy.value)
watch([tab, () => !!state.current], ([active, hasCurrent]) => {
  if (active === 'goals' && hasCurrent && !publishedGoal.busy.value) void publishedGoal.refresh()
})
const tabs = { allocation:'配置目标', execution:'执行与试算', bond:'债券控制', goals:'长期目标', income:'收入假设' }
const route = inject(routeLocationKey, null) ? useRoute() : null
watch(() => [route?.path, route?.query.tab] as const, ([path, key]) => {
  if (path && path !== '/strategy') return
  tab.value = typeof key === 'string' && Object.hasOwn(tabs,key) ? key : 'allocation'
}, {immediate:true})
watch([tab, () => state.current?.id, () => route?.hash], async () => {
  if (tab.value === 'execution' && route?.hash === '#scenario-comparison') {
    await nextTick()
    document.getElementById('scenario-comparison')?.scrollIntoView?.({block:'start'})
  }
})
const groups = { allocation:'资产配置目标', equity:'股票子类配置', bond:'债券控制', cash:'现金口径', rebalance:'再平衡检查' }
const mainGoalFields = ['target_assets', 'target_date', 'annual_contribution']
const otherGoalFields = Object.keys(goalFields).filter(name => !['enabled', 'monthly_living_expense', ...mainGoalFields].includes(name))
const v4 = computed(() => state.draft?.schema_version === 4)
const presetNames = { CONSERVATIVE:'保守', BALANCED:'均衡', AGGRESSIVE:'进取' }
const preset = ref<keyof typeof presetNames>('BALANCED')
const loadingPreset = ref(false)
const activePresetLabel = computed(() => presetNames[preset.value])
const presetFeedback = ref('')
const presetError = ref('')
type PresetImpact = { candidate: ReturnType<typeof parseCandidate>; counts: Record<string, number> }
const impact = ref<PresetImpact | null>(null)
const previewDialog = ref<HTMLDialogElement>()
const presetButton = ref<HTMLButtonElement>()
watch(previewDialog, dialog => {
  if (!dialog) return
  if (dialog.showModal) dialog.showModal()
  else dialog.open = true
}, { flush: 'post' })
watch([preset, () => state.draft, () => state.fieldErrors, () => state.current?.id], () => { impact.value = null }, { deep: true })
function dismissPreset() {
  previewDialog.value?.close?.()
  impact.value = null
  nextTick(() => presetButton.value?.focus({ preventScroll: true }))
}
function confirmPreset() {
  if (!impact.value || !model.active() || state.pending || state.recovery) return
  model.applyPreset(impact.value.candidate)
  dismissPreset()
  presetFeedback.value = activePresetLabel.value + '预设已填入全部参数（保留长期目标）'
}
watch(preset, () => { presetFeedback.value = ''; presetError.value = '' })
const fieldNames = (prefix:string) => Object.keys(v4Fields).filter(key=>key.startsWith(prefix))
async function usePreset(group?: 'allocation'|'bond') {
  if (!model.active() || loadingPreset.value || state.pending || state.recovery) return
  impact.value = null
  loadingPreset.value = true
  presetError.value = ''
  presetFeedback.value = ''
  const draft = JSON.stringify(state.draft)
  try {
    const data = record(record(await client.request(ROOT+'presets/')).data)
    if (!model.active()) return
    const candidate = parseCandidate(record(data.presets)[preset.value])
    if (candidate.schema_version !== 4 || state.pending || state.recovery || draft !== JSON.stringify(state.draft))
      throw new Error()
    if (!group) {
      const counts: Record<string, number> = {}
      const before = state.draft?.parameters ?? {}
      for (const key of new Set([...Object.keys(before), ...Object.keys(candidate.parameters)])) {
        if (before[key]?.value === candidate.parameters[key]?.value) continue
        const label = allFields[key]?.group ?? '其他参数'
        counts[label] = (counts[label] ?? 0) + 1
      }
      impact.value = { candidate, counts }
      return
    }
    for (const [key, entry] of Object.entries(candidate.parameters)) {
      if (group === 'bond' ? key.startsWith('bond.') : /^(allocation|equity|cash|survival|asymmetric)\./.test(key))
        model.setParameter(key,entry.value)
    }
    presetFeedback.value = activePresetLabel.value + '预设已填入' + (group === 'bond' ? '债券组' : '配置组')
  } catch (error) { if (model.active(error)) presetError.value = '未应用预设，请检查当前草稿后重试。' }
  finally { if (model.active()) loadingPreset.value = false }
}
const rows = computed(()=>({ allocation:{equity:'股票',bond:'债券',gold:'黄金',...(v4.value ? {} : {investment_cash:'投资现金'})}, equity:{sp500:'标普 500',nasdaq100:'纳斯达克 100',china_low_vol_dividend:'A股红利'} }))
// Keep both endpoints in millionths until the final percentage conversion.
function endpoints(group: string, bucket: string) {
  const bound = (side: string) => {
    const key = [group, bucket, side].join('.')
    const raw = value(key)
    return state.fieldErrors[key] || raw == null || raw === '' ? NaN : Math.round(Number(raw) * 1_000_000)
  }
  const low = bound('lower'), high = bound('upper')
  return low <= high ? low + high : null
}
function midpointLabel(total: number | null) {
  if (total === null) return '—'
  const pct = total / 20_000
  return (Number.isInteger(pct) ? pct.toFixed(1) : String(pct)) + '%'
}
function midpoint(group: keyof typeof rows.value) {
  let total = 0
  for (const bucket of Object.keys(rows.value[group])) {
    const pair = endpoints(group, bucket)
    if (pair === null) return null
    total += pair
  }
  return total
}
const midpointTotals = computed(() => ({ allocation: midpoint('allocation'), equity: midpoint('equity') }))
const columns = { lower:'目标下限（%）',upper:'目标上限（%）',lower_tolerance:'下限容忍（百分点）',upper_tolerance:'上限容忍（百分点）' }
const errors = computed(()=>({...state.validationErrors,...Object.fromEntries(Object.entries(state.fieldErrors).filter(([,v])=>v))}))
const specs = allFields
const form = ref<HTMLElement|null>(null)
const value = (name:string):Value => state.draft?.parameters[name]?.value ?? legacyWeights[name] ?? null
const bands = computed(() => Object.entries(rows.value.allocation).map(([bucket, name]) => {
  const path = 'allocation.' + bucket
  const bound = (side: string) => displayValue(value(path + side), specs[path + side]!)
  return name + ' ' + (endpoints('allocation', bucket) == null ? '—' : bound('.lower') + '–' + bound('.upper'))
}))
const floor = computed(() => assessment.value?.report.floor)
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
  ...(v4.value ? [{id:'barbell', title:'债券杠铃配置', names:fieldNames('bond.barbell.'), summary:subtotal('bond.barbell.')}] : []),
  {id:'duration',title:'久期设置',names:durationFields,summary:durationSummary.value},
  {id:'yield',title:'收益率设置',names:ytmFields.value,summary:displayValue(mode.value,parameterFields['bond.ytm.mode']!)},
  {id:'curve',title:'五类债券权重',names:Object.keys(curveLabels).map(k=>`bond.benchmark.curve.${k}`),summary:subtotal('bond.benchmark.curve.')},
  {id:'tenor',title:'期限点权重',names:Object.keys(tenorLabels).map(k=>`bond.benchmark.tenor.${k}`),summary:subtotal('bond.benchmark.tenor.')},
])
const expanded = ref<Record<string,boolean>>({})
const dense = (id:string) => id === 'curve' || id === 'tenor'
const invalid = (names:string[]) => names.some(name => errors.value[name])
function subtotal(prefix:string) {
  const names = Object.keys(specs).filter(k => k.startsWith(prefix))
  if (names.some(k => state.fieldErrors[k] || value(k) === null)) return '合计待核验'
  const sum = names.reduce((n,k) => n + Math.round(Number(value(k))*1e6),0)
  return `合计 ${sum/10000}% · 距 100% 差额 ${(1e6-sum)/10000} 个百分点`
}
function reset(group:'allocation'|'bond') {
  if (v4.value) return usePreset(group)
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
  if(path.startsWith('bond.') || path==='settings.bond.enabled')tab.value='bond'
  else if(path.startsWith('goal.'))tab.value='goals'
  else tab.value='allocation'
  await nextTick()
  const field=form.value?.querySelector<HTMLElement>(`[data-strategy-field="${path}"]`)
  if (!field) {
    form.value?.querySelector<HTMLElement>(`[data-switch="${path}"]`)?.focus()
    return
  }
  field?.scrollIntoView?.({block:'center'})
  field?.querySelector<HTMLElement>('input,select')?.focus()
}
const errorPaths = computed(() => Object.keys(errors.value))
let previousError = ''
function nextError() {
  const paths = errorPaths.value
  previousError = paths[(paths.indexOf(previousError)+1)%paths.length]!
  return focusField(previousError)
}
const status = computed(() => {
  if (state.saveState === 'confirm_pending') return '保存结果待确认'
  if (state.loadState === 'error') return '读取失败' + (model.dirtyCount.value ? ' · 未保存' : '')
  if (state.loadState !== 'loaded') return '正在读取参数…' + (model.dirtyCount.value ? ' · 未保存' : '')
  return { saving:'保存中…', dirty:'填写中… · 未保存', saved:'已自动保存',
    error:errorPaths.value.length ? '需检查输入 · 未保存' : '保存失败', clean:'参数已应用' }[state.saveState]
})
onMounted(()=>model.load())
onActivated(model.resume)
onDeactivated(model.pause)
onBeforeUnmount(()=>model.dispose())
useAutoRefresh(()=>model.load(true),()=>state.pending||model.dirtyCount.value>0||state.recovery||!!state.error||!!Object.keys(errors.value).length)
</script>

<template>
  <section class="strategy-page">
    <h1 class="visually-hidden">计算参数</h1>
    <div class="strategy-sticky bento-card">
      <nav class="strategy-tabs" aria-label="参数分类"><button v-for="(title,key) in tabs" :key="key" type="button" :data-strategy-tab="key" :class="{active:tab===key}" :aria-pressed="tab===key" @click="tab=key">{{ title }}</button></nav>
      <div class="strategy-status" role="status"><span class="save-indicator" :data-save="state.saveState">{{ status }}</span><span v-if="tab==='income'">{{ incomeStatus }}</span>
        <button v-if="errorPaths.length" class="field-error" @click="nextError">{{ errorPaths.length }} 项错误 · 定位下一项</button>
        <small v-if="state.current && tab!=='income'" data-current-version :title="state.current.id">当前生效 · <time :datetime="state.activationDate.slice(0, 10)">{{ state.activationDate.slice(0, 10) }}</time></small></div>
    </div>
    <div v-if="state.error" class="error-message" role="alert">{{ state.error }} <button :disabled="state.pending" @click="model.load(true)">查询当前参数</button></div>
    <p v-if="state.notice" class="session-message">{{ state.notice }}</p>
    <div v-if="state.recovery" class="strategy-recovery bento-card"><p>上次保存结果待确认，草稿和原请求已保留。</p><button :disabled="state.pending" @click="model.load(true)">查询当前版本</button><button :disabled="state.pending||!state.recoveryReady" @click="model.retryOriginal()">按原请求重试</button></div>
    <div v-if="tab==='allocation' && capitalAlert" class="capital-alert section-head" role="status">
      <span>{{ capitalAlert }}</span><button @click="tab='execution'">查看执行与试算</button>
    </div>
    <div v-if="state.draft && (tab==='allocation' || tab==='bond')" class="section-head preset-bar bento-card spine-card" :class="{ attention: state.error || capitalAlert || errorPaths.length }">
        <div class="spine-title">
          <strong>计算参数</strong>
          <span>{{ errorPaths.length ? '参数待核对' : capitalAlert ? '执行需关注' : assessment?.current ? '已评估' : '待评估' }}</span>
          <span>{{ status }}</span>
        </div>
        <label>策略预设 v4
          <select v-model="preset" :disabled="loadingPreset" aria-label="策略预设">
            <option v-for="(label,id) in presetNames" :key="id" :value="id">{{ label }}</option>
          </select>
        </label>
        <small>确认前可预览参数变化。长期目标金额与假设将保留。</small>
        <dialog class="pam-overlay pam-overlay--sm" v-if="impact" ref="previewDialog" aria-label="预设变更预览" data-preset-preview @cancel.prevent="dismissPreset">
          <span class="pam-overlay__grabber" aria-hidden="true"></span>
          <div class="pam-overlay__body">
          <strong>{{ activePresetLabel }}预设 · 将替换 {{ Object.values(impact.counts).reduce((a,b) => a+b, 0) }} 个字段</strong>
          <dl><div v-for="(count, label) in impact.counts" :key="label"><dt>{{ label }}</dt><dd>{{ count }} 项</dd></div></dl>
          <p>保留长期目标金额与假设，其他参数按预设替换并自动保存。</p>
          </div>
          <footer class="pam-overlay__footer pam-overlay__actions">
          <button class="pam-btn pam-btn--primary" type="button" :disabled="state.pending || state.recovery" @click="confirmPreset">确认替换并保存</button>
          <button class="pam-btn" type="button" autofocus @click="dismissPreset">取消</button>
          </footer>
        </dialog>
        <button ref="presetButton" class="action-primary" aria-haspopup="dialog" :disabled="loadingPreset || state.pending || state.recovery" @click="usePreset()">应用预设</button>
        <span v-if="loadingPreset || presetFeedback" role="status">{{ loadingPreset ? '正在读取预设…' : presetFeedback }}</span>
        <div class="strategy-wells">
          <div><small>底线保护 · {{ assessment?.current ? '生效策略' : '待更新' }}</small>
            <template v-if="assessment?.current && floor && floor.state !== 'UNKNOWN'">
              <strong>{{ floor.state === 'COVERED' ? '已覆盖' : '存在缺口' }}</strong>
              <span>{{ amount(showMinor(floor.tier1_minor), 'CNY', 2) }} / {{ amount(showMinor(floor.tier2_minor), 'CNY', 2) }}</span>
            </template>
            <span v-else>待评估</span>
          </div>
          <div><small>大类目标区间</small><span>{{ enabled('allocation') ? bands.join(' · ') : '未启用' }}</span></div>
          <div><small>目标资产 G</small>
            <button type="button" @click="tab='goals'">{{ state.draft.goal.target_assets == null ? '待设置' : privacyMode ? '****' : amount(String(state.draft.goal.target_assets), 'CNY', 2) }} ›</button>
          </div>
          <div class="mobile-duration"><small>债券久期</small><span>{{ durationSummary }}</span></div>
        </div>
        <span v-if="presetError" role="alert">{{ presetError }}</span>
    </div>
    <div v-if="state.draft" ref="form">
      <button v-if="state.conflicts.schema" @click="model.discardDraft()">放弃草稿</button>
      <div v-if="executionVisited && state.current" v-show="tab === 'execution'" class="execution">
        <p class="read-notice" role="status">执行与试算使用生效策略 · {{ state.activationDate.slice(0, 10) }}
          <strong v-if="model.dirtyCount.value || state.pending || errorPaths.length"> · 参数修改尚未保存，当前试算未采用草稿。</strong>
        </p>
        <CapitalStatus v-if="state.current?.schema_version === 4" :key="'capital-'+state.current.id" @assessment="assessment=$event" :client="client" :version="state.current" :blocked="state.pending || !!model.dirtyCount.value || state.recovery || !!state.error || !!errorPaths.length" @recovered="model.load(true); void executionOverview.refresh()" />
        <ScenarioComparison id="scenario-comparison" :run-id="batch?.runId ?? null" :data-generation="batch?.dataGeneration ?? null" :client="client" :version="state.current.id" />
        <PortfolioTrial ref="trial" :run-id="batch?.runId ?? null" :data-generation="batch?.dataGeneration ?? null" :client="client" :version="state.current.id" />
      </div>
      <div v-show="tab==='allocation'" class="strategy-content allocation-panel">
        <div class="section-head"><h2>配置目标</h2><button :disabled="state.recovery || loadingPreset || state.pending" data-reset-group="allocation" @click="reset('allocation')">{{ v4 ? `按${activePresetLabel}预设恢复配置组` : '恢复本组默认' }}</button></div>
        <section v-if="v4" class="goal-assumptions">
          <h3 class="settings-heading">生存底线 B(t)</h3>
          <div class="fields kv-2split">
            <FieldControl v-for="name in fieldNames('survival.')" :key="name" :name="name" :spec="specs[name]!"
              :value="value(name)" :error="errors[name]" :disabled="state.recovery || name==='asymmetric.tactical_derivatives_enabled'"
              @change="change(name,$event)" @error="model.fieldError(name,$event)" />
          </div>
        </section>
        <section v-if="v4" class="goal-assumptions">
          <h3 class="settings-heading">战略与战术资金</h3>
          <div class="fields kv-2split">
            <FieldControl v-for="name in fieldNames('asymmetric.')" :key="name" :name="name" :spec="specs[name]!"
              :value="value(name)" :error="errors[name]" :disabled="state.recovery || name==='asymmetric.tactical_derivatives_enabled'"
              @change="change(name,$event)" @error="model.fieldError(name,$event)" />
          </div>
        </section>

        <section v-for="(buckets,group) in rows" :key="group" class="allocation-group">
          <div class="section-head"><h3>{{ groups[group] }}</h3>
            <span v-if="enabled(group)" class="midpoint" role="status" :class="{ balanced: midpointTotals[group] === 2_000_000 }">
              中点合计 <strong>{{ midpointTotals[group] === null ? '请检查上下限' : midpointLabel(midpointTotals[group]) }}</strong>
            </span>
            <label><input type="checkbox" :data-switch="`settings.${group}.enabled`" :checked="enabled(group)" :disabled="state.recovery" @change="model.setGroup(`settings.${group}.enabled`,($event.target as HTMLInputElement).checked)">启用</label></div>
          <div class="table-scroll" tabindex="0" :aria-label="group === 'allocation' ? '资产配置比例及容忍' : '股票配置比例及容忍'"><table role="table"><thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">类别</th><th v-for="(title,part) in columns" :key="part" scope="col" role="columnheader">{{ title }}</th><th scope="col" role="columnheader">中点</th></tr></thead><tbody role="rowgroup"><tr v-for="(label,bucket) in buckets" :key="bucket" role="row"><th scope="row" role="rowheader">{{ label }}</th><td v-for="(title,part) in columns" :key="part" role="cell"><span class="allocation-field-label" aria-hidden="true">{{ title }}</span><FieldControl :name="`${group}.${bucket}.${part}`" :spec="specs[`${group}.${bucket}.${part}`]!" :value="value(`${group}.${bucket}.${part}`)" :error="errors[`${group}.${bucket}.${part}`]" :disabled="state.recovery||!enabled(group)" hide-label @change="change(`${group}.${bucket}.${part}`,$event)" @error="model.fieldError(`${group}.${bucket}.${part}`,$event)" /></td><td role="cell" class="band-center"><span class="allocation-field-label" aria-hidden="true">中点 </span>{{ midpointLabel(endpoints(group,bucket)) }}</td></tr></tbody></table></div>
        </section>
        <div class="allocation-options"><section v-for="group in (v4 ? ['cash'] : ['cash','rebalance'])" :key="group" class="allocation-option common-card"><div class="section-head"><h3>{{ groups[group as keyof typeof groups] }}</h3><label><input type="checkbox" :data-switch="`settings.${group}.enabled`" :checked="enabled(group)" :disabled="state.recovery" @change="model.setGroup(`settings.${group}.enabled`,($event.target as HTMLInputElement).checked)">启用</label></div><div class="fields kv-2split"><FieldControl v-for="[name,spec] in Object.entries(parameterFields).filter(([name])=>name.startsWith(group==='cash'?'cash.':'rebalance.'))" :key="name" :name="name" :spec="spec" :value="value(name)" :disabled="state.recovery||!enabled(group)" :error="errors[name]" @change="change(name,$event)" @error="model.fieldError(name,$event)" /></div></section>
        </div>
      </div>
      <div v-show="tab==='bond'" class="strategy-content bento-card">
        <div class="section-head"><h2>债券控制</h2><label><input type="checkbox" data-switch="settings.bond.enabled" :checked="enabled('bond')" :disabled="state.recovery" @change="model.setGroup('settings.bond.enabled',($event.target as HTMLInputElement).checked)">启用</label><button :disabled="state.recovery || loadingPreset || state.pending" data-reset-group="bond" @click="reset('bond')">{{ v4 ? `按${activePresetLabel}预设恢复债券组` : '恢复本组默认' }}</button></div>
        <section v-for="group in bondGroups" v-show="!dense(group.id)||invalid(group.names)||mode==='WEIGHTED_BENCHMARK'" :key="group.id" class="bond-settings" :data-bond-group="group.id">
          <header class="settings-heading">
            <h3>{{ group.title }}</h3><span class="bond-summary">{{ group.summary }}</span>
            <button v-if="dense(group.id)" :aria-expanded="!!expanded[group.id] || invalid(group.names)" :disabled="invalid(group.names)" @click="expanded[group.id]=!expanded[group.id]">{{ expanded[group.id] || invalid(group.names) ? '收起' : '展开' }}</button>
            <span v-if="group.names.some(name=>errors[name])" class="field-error">需检查输入</span>
          </header>
          <p v-if="group.id === 'duration'" class="duration-hint">理想目标仅作债券页参考；下限和上限用于总览达标判定；容忍度为超出区间后的警告缓冲。</p>
          <div v-show="!dense(group.id)||expanded[group.id]||invalid(group.names)" class="fields kv-2split"><FieldControl v-for="name in group.names" :key="name" :name="name" :spec="specs[name]!" :value="value(name)" :error="errors[name]" :disabled="state.recovery||!enabled('bond')" @change="change(name,$event)" @error="model.fieldError(name,$event)" /></div></section>
      </div>
      <section v-show="tab==='goals'" class="strategy-content bento-card">
        <div class="section-head"><h2>长期目标</h2><label><input type="checkbox" data-switch="goal.enabled" :checked="state.draft.goal.enabled===true" :disabled="state.recovery" @change="model.setGoal('enabled',($event.target as HTMLInputElement).checked)">启用</label></div>
        <section v-if="v4" class="goal-assumptions">
          <h3 class="settings-heading">目标 G 降档与恢复</h3>
          <div class="fields kv-2split">
            <FieldControl v-for="name in fieldNames('goal.')" :key="name" :name="name" :spec="specs[name]!"
              :value="value(name)" :error="errors[name]" :disabled="state.recovery || name==='asymmetric.tactical_derivatives_enabled'"
              @change="change(name,$event)" @error="model.fieldError(name,$event)" />
          </div>
        </section>
        <div class="goal-scenario">
          <div class="fields goal-main goal-card"><FieldControl v-for="name in mainGoalFields" :key="name" :name="'goal.'+name" :spec="goalFields[name]!" :value="state.draft.goal[name]!" :error="errors['goal.'+name]" :disabled="state.recovery||!state.draft.goal.enabled" @change="model.setGoal(name,$event)" @error="model.fieldError('goal.'+name,$event)" /></div>
          <GoalSummary v-if="tab === 'goals' && state.current" :net="goalNet" :error="publishedGoal.error.value" :target="state.draft.goal.target_assets" :enabled="state.draft.goal.enabled === true" :contribution="monthlyContribution" @retry="publishedGoal.refresh" />
        </div>
        <section class="goal-assumptions"><h3 class="settings-heading">其他规划假设</h3><div class="fields kv-2split">
          <FieldControl v-for="name in otherGoalFields" :key="name" :name="'goal.'+name" :spec="goalFields[name]!" :value="state.draft.goal[name]!" :error="errors['goal.'+name]" :disabled="state.recovery||!state.draft.goal.enabled" @change="model.setGoal(name,$event)" @error="model.fieldError('goal.'+name,$event)" />
        </div></section>
      </section>
      <div v-show="tab==='income'" class="strategy-content bento-card"><FinancialState v-if="incomeVisited" :transport="client" section="assumptions" @saved="refreshAfterSave(undefined,$event)" @assumption-status="incomeStatus=$event" /></div>
      <ul v-if="Object.keys(errors).length" class="validation-summary" data-validation-summary><li v-for="(message,path) in errors" :key="path"><button :data-error-field="path" @click="focusField(path)">{{ (specs[path] ?? goalFields[path.slice(5)])?.label }}：{{ message }}</button></li></ul>
    </div>
  </section>
</template>

<style scoped src="../features/strategy/strategy.css"></style>
