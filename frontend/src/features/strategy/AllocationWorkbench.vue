<script setup lang="ts">
import PrivateAmountInput from '../overview/PrivateAmountInput.vue'
import PlanSteps from './PlanSteps.vue'
import { decodePlan, planPath, positiveMinor, type PlanOptions, type ReadyPlan } from './trialPlan'
import { maskMoney } from '../theme/privacy'
import { useCompactAssetLayout } from '../read/compact-asset-layout'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { ApiClient } from '../../api/client'
import { readEnvelope, sameRun, metric } from '../read/contracts'
import { dictionary, shape } from '../read/decode'
import { useAutoRefresh } from '../read/auto-refresh'
import { percent, reason } from '../read/format'
import { useResource } from '../read/resource'
import { showMinor } from '../finance/contracts'
import { ROOT, type Version } from './model'
import { capitalStatus } from './capital'
import { assets, labels, distances, scaled, display } from './allocation'

const frame = ref<HTMLElement | null>(null)
const compact = useCompactAssetLayout(frame, 799)
const metrics = { budget:'可用预算', executable:'本期可执行', queued:'Q1 队列暂存', remaining:'未分配余额' }
const emit = defineEmits<{
  batch: [value: {runId:string; dataGeneration:number} | null]
  'apply-plan': [changes: Record<string,string>, options?:PlanOptions]
}>()
const props = defineProps<{ client:ApiClient; version:Version; visible?:boolean }>()
const {value, busy, error, refresh} = useResource(async () => {
  const { client, version } = props
  if (client.state?.authenticated === false) throw new Error('session')
  const overview = readEnvelope(await client.request('/api/v1/overview/'),'asset-read-v1',
    shape({strategic_base:metric, equity:metric, top_level_weights:dictionary(metric), equity_bucket_weights:dictionary(metric)}))
  if (overview.strategy_version_id !== version.id) throw new Error('strategy')
  let capital
  if (version.schema_version === 4) {
    try { capital = capitalStatus(await client.request(ROOT+'capital/'), version.id, overview) }
    catch { /* Keep allocation visible if no matching capital report has been published. */ }
  }
  let explanation
  if (version.schema_version === 4) {
    let raw
    try { raw = await client.request(planPath) } catch { /* Older servers expose only capital. */ }
    if (raw != null) {
      try {
        const response = readEnvelope(raw,'asset-read-v1',decodePlan)
        sameRun(response,overview)
        if (response.data.mode !== 'EXISTING_CASH') throw new Error()
        explanation = response.data
      } catch { explanation = {state:'UNAVAILABLE' as const,reason:'计划与估值不一致'} }
    }
  }
  const plan = explanation ? explanation.state === 'READY' ? explanation.plan : null : capital?.current ? capital.report.plan : null
  const data = overview.data, params = version.configuration.parameters
  const enabled = (key:string) => params['settings.allocation.enabled']?.value !== false &&
    params['settings.'+key+'.enabled']?.value !== false
  const rows = assets.map(key => {
    const bucket = key === 'sp500' || key === 'nasdaq100' || key === 'china_low_vol_dividend'
    const group = bucket ? 'equity' : 'allocation'
    const target = (side:string) => {
      const entry = params[group+'.'+(key==='cash'?'investment_cash':key)+'.'+side]?.value
      return enabled(bucket ? 'equity' : key) && typeof entry==='string' ? entry : null
    }
    const low = target('lower'), high = target('upper')
    const base = bucket ? data.equity : data.strategic_base
    const ratio = (bucket ? data.equity_bucket_weights : data.top_level_weights)[key]
    const weight = ratio?.state==='EVALUATED' ? ratio.value : null
    const amounts = weight && base.state==='EVALUATED' && base.value ? distances(base.value,weight,low,high) : null
    const buy = !enabled(bucket ? 'equity' : key) ? null : bucket ? plan?.equity_minor?.[key] : key==='cash' ? plan?.unallocated_minor : plan?.buy_minor[key]
    return {key, bucket, weight, amounts, buy, unavailable:reason(ratio?.not_evaluated_reason ?? base.not_evaluated_reason), band:low && high ? percent(low,2)+'–'+percent(high,2)+'%' : '未启用'}
  })
  const us = rows.filter(r=>r.key==='sp500'||r.key==='nasdaq100').map(r=>r.weight)
  const share = us[0] && us[1] ? scaled(us[0])+scaled(us[1]) : null
  let reconciliation
  if (plan) {
    const queued = Object.values(plan.q1_minor).reduce((n,v)=>n+BigInt(v),0n)
    const executable = Object.values(plan.buy_minor).reduce((n,v)=>n+BigInt(v),0n)
    const budget = executable + queued + BigInt(plan.unallocated_minor)
    const legs = rows.filter(r=>r.key!=='cash' && r.key!=='equity')
    const complete = legs.reduce((n,r)=>n+BigInt(r.buy??0),0n) === executable
    const changes = Object.fromEntries(legs.map(r=>[r.key,showMinor(r.buy??0)]))
    changes.cash = showMinor(-executable)
    reconciliation = {budget:String(budget), queued:String(queued), executable:String(executable), remaining:plan.unallocated_minor, changes, complete}
  }
  return { rows, reconciliation, explanation, overview, batch:{runId:overview.run_id,dataGeneration:overview.data_generation}, date:overview.valuation_date, planned:!!plan, capped:plan?.us_equity_capped,
    frozen:capital && (capital.phase!=='ACTIVE'||capital.report.tactical_frozen||capital.report.drawdown_alert),
    share:share===null ? null : display(share*100n), reached:share!==null && share>=scaled('0.75') }
}, undefined, { retainErrorWhileRefreshing: true })
watch([value,error],()=>emit('batch',error.value ? null : value.value?.batch ?? null),{immediate:true})
const mode = ref<PlanOptions['mode']>('EXISTING_CASH')
const inflow = ref(''), handoff = ref(''), pending = ref(false), message = ref('')
const simulation = ref<ReadyPlan>()
const active = computed(() => mode.value === 'HYPOTHETICAL_INFLOW' ? simulation.value :
  value.value?.explanation?.state === 'READY' ? value.value.explanation : undefined)
const budget = computed(() => {
  const data = active.value
  if (!data) return mode.value === 'EXISTING_CASH' ? value.value?.reconciliation : null
  const q = data.plan.q1_minor
  return { budget:data.steps.budget_minor, executable:data.executable_minor,
    remaining:data.plan.unallocated_minor, queued:BigInt(q.sp500)+BigInt(q.nasdaq100) }
})
const rows = computed(() => (value.value?.rows ?? []).map(row => {
  if (mode.value === 'EXISTING_CASH') return row
  const plan = simulation.value?.plan
  const amounts = {...plan?.buy_minor,...plan?.equity_minor,cash:plan?.unallocated_minor}
  return {...row,buy:amounts[row.key]}
}))
const valid = computed(() => {
  const a = positiveMinor(handoff.value)
  return active.value ? a !== null && a <= BigInt(active.value.executable_minor) :
    !!value.value?.reconciliation?.complete && mode.value === 'EXISTING_CASH'
})
let requestId = 0
onBeforeUnmount(() => { requestId++ })
watch(() => props.visible, visible => {
  if (visible === false) {
    requestId++
    mode.value = 'EXISTING_CASH'
    inflow.value = handoff.value = message.value = ''
    simulation.value = undefined
  }
}, { flush: 'sync' })
watch(mode, () => { inflow.value = handoff.value = '' }, { flush: 'sync' })
watch([mode,inflow,value,busy], () => {
  if (!value.value?.explanation) mode.value='EXISTING_CASH'
  simulation.value=undefined
  message.value=''
  pending.value=false
  requestId++
}, {flush:'sync'})
function resetPlan() {
  requestId++
  simulation.value=undefined
  mode.value='EXISTING_CASH'
  inflow.value=handoff.value=message.value=''
  pending.value=false
}
watch([()=>props.client.state?.accountId, ()=>props.client.state?.authenticated, ()=>props.version.id], () => {
  value.value=null
  resetPlan()
  emit('batch',null)
  void refresh()
}, {flush:'sync'})
watch([()=>value.value?.batch.runId, ()=>value.value?.batch.dataGeneration],resetPlan,{flush:'sync'})
watch(active, data => { handoff.value=data ? showMinor(data.executable_minor) : '' }, {immediate:true})
async function requestPlan(apply:boolean) {
  const current = value.value
  if (!current || pending.value || busy.value) return
  if (apply && !active.value) {
    if (valid.value && current.reconciliation) emit('apply-plan',{...current.reconciliation.changes})
    return
  }
  const hypothetical = mode.value === 'HYPOTHETICAL_INFLOW'
  const h = hypothetical ? positiveMinor(inflow.value) : 0n
  if (h === null || (apply && !valid.value)) return
  const id = ++requestId
  pending.value=true
  message.value=''
  try {
    const body = { ...(hypothetical ? {hypothetical_inflow:inflow.value} : {}),
      ...(apply ? {handoff_amount:handoff.value} : {}) }
    const response = readEnvelope(await props.client.request(planPath,{method:'POST',body}),'asset-read-v1',decodePlan)
    if (id !== requestId) return
    sameRun(response,current.overview)
    const data = response.data
    if (data.state !== 'READY') { message.value=data.reason; return }
    if (data.mode !== mode.value || BigInt(data.hypothetical_inflow_minor) !== h) throw new Error()
    if (!apply) { simulation.value=data; return }
    if (BigInt(data.handoff_executable_minor) !== positiveMinor(handoff.value) ||
      BigInt(data.executable_minor) !== BigInt(active.value!.executable_minor)) throw new Error()
    const changes = Object.fromEntries(Object.entries(data.handoff_legs_minor).map(([key,n])=>[key,showMinor(n)]))
    emit('apply-plan',changes,{mode:data.mode,inflow:showMinor(h)})
  } catch {
    if (id === requestId) message.value='计划不可用，请刷新后核对估值批次和金额。'
  } finally { if (id === requestId) pending.value=false }
}
useAutoRefresh(refresh,()=>busy.value || pending.value, 60_000, () => !!error.value)
const capped = computed(()=>mode.value === 'EXISTING_CASH' ? value.value?.capped : simulation.value?.plan.us_equity_capped)
</script>
<template>
  <section ref="frame" class="bento-card workbench">
    <div class="section-head"><h2>配置偏差与下一笔</h2><time v-if="value && !error" class="status-badge">估值日 {{ value.date }}</time><button :disabled="busy" @click="refresh()">刷新</button></div>
    <p v-if="error" role="status">无法读取同版估值，请在策略发布并完成估值后刷新。</p>
    <template v-else-if="value">
      <p>战略资产已按策略扣除预留，股票子类按股票总额计算。金额单位为元。</p>
      <span class="status-badge" :class="{limited:value.reached || capped}">美股占股票 {{ value.share===null?'暂无权重':value.share+'%' }} · 上限 75% {{ value.reached?' · 已达上限':capped?' · 下一笔受限':'' }}</span>
      <p v-if="value.frozen" role="alert">战术资金已冻结，暂停新增战术分配。</p>
      <p v-if="!value.planned && !active">暂无同批有效增量计划，建议列暂不可用。</p>
      <p v-if="value.explanation?.state === 'UNAVAILABLE'">{{ value.explanation.reason }}</p>
      <div v-if="value.explanation" class="plan-controls">
        <label>资金来源
          <select v-model="mode" :disabled="pending || busy">
            <option value="EXISTING_CASH">现有现金</option><option value="HYPOTHETICAL_INFLOW">假设新增流入</option>
          </select>
        </label>
        <template v-if="mode === 'HYPOTHETICAL_INFLOW'">
          <label>假设流入 H（元）<PrivateAmountInput v-model="inflow" :disabled="pending" /></label>
          <button :disabled="busy || pending || !positiveMinor(inflow)" @click="requestPlan(false)">测算分配</button>
        </template>
      </div>
      <p v-if="message" role="alert">{{ message }}</p>
      <div v-if="budget" class="budget">
        <dl class="budget-tiles">
          <div v-for="(title,key) in metrics" :key="key">
            <dt>{{ title }}</dt><dd>{{ maskMoney(showMinor(budget[key])) }}</dd>
          </div>
        </dl>
        <PlanSteps v-if="active" :data="active" />
        <label v-if="active" class="plan-controls">填入金额 A（元）
          <PrivateAmountInput v-model="handoff" :disabled="pending" />
          <small>0 &lt; A ≤ 本期可执行额 E，最多两位小数</small>
        </label>
        <button class="action-primary" type="button" :disabled="busy || pending || !valid || !BigInt(budget.executable)"
          @click="requestPlan(true)">一键填入试算</button>
      </div>
      <div v-if="compact" class="asset-summaries">
        <details v-for="r in rows" :key="r.key">
          <summary>
            <strong>{{ labels[r.key] }}</strong>
            <span class="pair"><span>权重 {{ r.weight ? percent(r.weight,2)+'%' : r.unavailable }}</span><span>目标 {{ r.band }}</span></span>
            <span class="pair"><span>偏差 {{ r.amounts?.pp ?? '—' }} 个百分点</span><b>下一笔 {{ r.buy==null?'—':maskMoney(showMinor(r.buy)) }}</b></span>
          </summary>
          <div class="gaps">
            <span>战略金额 {{ maskMoney(r.amounts?.amount ?? '—') }}</span>
            <span>到边界 {{ maskMoney(r.amounts?.gap ?? '—') }}</span>
            <span>到中点 {{ maskMoney(r.amounts?.mid ?? '—') }}</span>
          </div>
        </details>
      </div>
      <table v-else aria-label="配置偏差与下一笔">
        <thead><tr><th scope="col">资产</th><th scope="col">战略金额</th><th scope="col">权重</th><th scope="col">目标区间</th><th scope="col">偏差（百分点）</th><th scope="col">到边界</th><th scope="col">到中点</th><th scope="col">下一笔</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.key" :class="{sub:r.bucket}">
          <th scope="row">{{ labels[r.key] }}</th><td>{{ maskMoney(r.amounts?.amount ?? '—') }}</td>
          <td>{{ r.weight ? percent(r.weight,2)+'%' : r.unavailable }}</td><td>{{ r.band }}</td>
          <td>{{ r.amounts?.pp ?? '—' }}</td><td>{{ maskMoney(r.amounts?.gap ?? '—') }}</td><td>{{ maskMoney(r.amounts?.mid ?? '—') }}</td>
          <td>{{ r.buy==null?'—':maskMoney(showMinor(r.buy)) }}</td>
        </tr></tbody>
      </table>
      <small>偏差为当前权重减最近边界，区间内记零。金额正值为缺口，负值为超额。投资现金的下一笔为未分配余额，子类已包含在股票合计中。</small>
    </template>
    <p v-else>正在读取配置…</p>
  </section>
</template>
<style scoped>
.workbench { overflow-wrap:anywhere; }
.plan-controls { display:flex; align-items:end; flex-wrap:wrap; gap:10px; margin-top:10px; }
.plan-controls label { min-width:0; }
.plan-controls input,.plan-controls select { display:block; max-width:100%; width:170px; min-height:42px; padding:8px; background:var(--pam-input-bg); color:var(--pam-ink); border:1px solid var(--pam-border); border-radius:var(--pam-control-radius); }
.section-head,.gaps { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.section-head h2 { font-size:17px; margin:0; }
.section-head button { margin-left:auto; }
.status-badge { border-radius:var(--pam-pill-radius); background:var(--pam-accent-soft); color:var(--pam-link); border-color:var(--pam-accent-border); font-size:12px; }
.limited,[role=alert] { color:var(--pam-warning); background:var(--pam-warning-soft); border-color:var(--pam-warning-border); }
.budget { display:grid; gap:10px; margin-top:12px; }
.budget-tiles,.pair { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:8px; margin:0; }
.budget-tiles div,details { min-width:0; margin:0; padding:10px; box-shadow:var(--pam-glass-rim); background:var(--pam-glass-inset); border:1px solid var(--pam-border-soft); border-radius:var(--pam-control-radius); }
dd { color:var(--pam-ink); margin:4px 0 0; font-size:18px; font-weight:650; }
.action-primary { justify-self:end; min-height:40px; padding-inline:20px; }
table { width:100%; table-layout:fixed; margin:12px 0; font-size:13px; }
th,td { white-space:normal; text-align:right; padding:10px 4px; border-bottom:1px solid var(--pam-border-soft); }
th:first-child { text-align:left; }
th:nth-child(4) { width:16%; }
.sub,p,small,dt,.gaps { color:var(--pam-muted); font-size:13px; }
td:last-child,b { color:var(--pam-link); font-weight:600; }
.asset-summaries { display:grid; gap:8px; margin:10px 0; }
summary { cursor:pointer; }
.pair { grid-template-columns:repeat(2,minmax(0,1fr)); margin-top:5px; font-size:13px; }
.pair > :last-child { text-align:right; }
.gaps { justify-content:space-between; margin-top:8px; border-top:1px solid var(--pam-border-soft); padding-top:8px; }
@media (width < 800px) {
  .budget-tiles { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .action-primary { justify-self:stretch; min-height:44px; }
}

.workbench .asset-summaries details { border-radius:8px; background:var(--pam-glass-inset);padding:10px 12px; }
.workbench .asset-summaries summary { min-height:44px; align-items:center; }
.workbench .budget-tiles > div { box-shadow:none; border-radius:8px; }
</style>
