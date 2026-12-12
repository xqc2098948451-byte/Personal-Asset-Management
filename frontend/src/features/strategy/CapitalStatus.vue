<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { ReadTransport } from '../read/resource'
import { ApiError } from '../../api/client'
import { integer, record } from '../read/decode'
import { useAutoRefresh } from '../read/auto-refresh'
import { sendCommand } from '../commands/intent'
import { showMinor } from '../finance/contracts'
import { capitalStatus } from './capital'
import { ROOT, type Version } from './model'

const props = defineProps<{ client: ReadTransport; version: Version | string; blocked?:boolean; captured?:ReturnType<typeof capitalStatus>; problem?:string }>()
const emit = defineEmits<{ recovered: []; refresh: [] }>()
const localStatus = ref<ReturnType<typeof capitalStatus>>()
const busy = ref(false), error = ref(''), notice = ref('')
const status = computed(()=>overview ? props.captured : localStatus.value)
const report = computed(()=>status.value?.report)
const floor = computed(()=>report.value?.floor)
const plan = computed(()=>report.value?.plan)
const phases = { ACTIVE:'正常', DOWNSHIFT:'已降档', REARM_PENDING:'待确认恢复' }
const labels:Record<string,string> = { equity:'股票', bond:'债券', gold:'黄金', sp500:'标普 500', ndx100:'纳斯达克 100',
  nasdaq100:'纳斯达克 100', china_low_vol_dividend:'A股红利', short:'短债', med:'中期债', long:'长债' }
const overview = typeof props.version === 'string'
const parameter = (key:string)=>typeof props.version === 'string' ? undefined : props.version.configuration.parameters[key]?.value
const pct = (value:string)=>(Number(value)*100).toFixed(2)+'%'
const severity = ref<'success'|'warning'|'error'|'pending'>('success')
const receipt = ref('')
const disabledReason = computed(() => busy.value ? '正在处理，请稍候' : props.blocked ? '请等策略读取、保存或核对完成' : '')
const splitRule = computed(() => {
  if (floor.value?.state === 'UNKNOWN') return '底线待核验'
  const first = '扣除本笔后按边际底线重算：先补缺口，余款'
  if (report.value?.tactical_frozen || report.value?.drawdown_alert || status.value?.phase !== 'ACTIVE')
    return first + '在战术冻结时全入战略'
  const shares = ['strategic','tactical'].map(key => parameter('asymmetric.' + key + '_share'))
  return first + (shares.every(v => typeof v === 'string') ? '按战略/战术 ' + shares.map(v => Math.round(Number(v)*1e6)/1e4).join('/') : '按当前配置切分')
})
const url = ROOT + 'capital/'
async function refresh() {
  if (overview) return emit('refresh')
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { localStatus.value = capitalStatus(await props.client.request(url),
    typeof props.version === 'string' ? props.version : props.version.id) }
  catch (e) {
    localStatus.value = undefined
    if (overview && e instanceof ApiError && e.status === 404) return
    error.value = e instanceof ApiError && e.status === 404 ? '暂无对应评估，等待下一次发布。' : '资本状态读取失败，请刷新。'
  } finally { busy.value = false }
}
type Saving = ReturnType<typeof capitalStatus>['pending_savings'][number]
async function execute(action:'REARM'|'PAUSE'|'RESERVE', event?:Saving) {
  const data = status.value
  if (overview || !data?.current || props.blocked || busy.value) return
  if (action==='REARM' && (!data.can_confirm || !window.confirm('确认恢复目标 G 降档前的正常状态？'))) return
  if (action==='PAUSE' && (data.downshift_mode!=='MANUAL' || data.phase!=='ACTIVE' || !window.confirm('确认手动降档目标 G 并冻结战术操作？'))) return
  if (action==='RESERVE' && (!event || data.report.floor.state === 'UNKNOWN')) return
  receipt.value = event ? event.as_of_date + ' ' + (event.label || (event.kind === 'SALARY' ? '工资' : '收入')) + ' · ' + showMinor(event.amount_minor) + ' 元' : ''
  notice.value = ''
  busy.value = true
  try {
    const result = record(await sendCommand(props.client, url+'command/', {
      key:crypto.randomUUID(), body:{ action, assessment_id:data.assessment_id,
        ...(event ? { event_id:event.event_key, net_minor:event.amount_minor } : {}) },
    }))
    const response = record(result.data)
    if (event) {
      const top = integer(response.top_up_minor), strategic = integer(response.strategic_minor)
      const tactical = integer(response.tactical_minor)
      if (top + strategic + tactical !== event.amount_minor) throw new Error()
      notice.value = `已切分（元）· 补足底线 ${showMinor(top)} · 战略 ${showMinor(strategic)} · 战术 ${showMinor(tactical)}`
    } else {
      if (response.phase !== (action==='REARM' ? 'ACTIVE' : 'DOWNSHIFT')) throw new Error()
      notice.value = action==='REARM' ? '已确认恢复，等待新评估。' : '已手动降档，等待新评估。'
    }
    severity.value = 'success'
    emit('recovered')
  } catch (e) {
    severity.value = e instanceof ApiError && e.status === 409 ? 'warning'
      : e instanceof ApiError && e.status >= 400 && e.status < 500 ? 'error' : 'pending'
    notice.value = severity.value === 'warning' ? '评估已过期或状态冲突，请核对最新状态。'
      : severity.value === 'error' ? '操作未成功，请检查当前状态。' : '操作结果未确认，请核对最新状态。'
  } finally { busy.value = false }
  await refresh()
}
if (!overview) {
  onMounted(refresh)
  useAutoRefresh(refresh,()=>busy.value)
}
</script>

<template>
  <section v-if="!overview || status || problem" class="bento-card capital" aria-label="资本状态">
    <header><h2>资本状态</h2><button :disabled="busy" @click="refresh">刷新</button></header>
    <p v-if="error || problem" class="error" role="alert">{{ error || problem }}</p>
    <template v-if="status && report && floor">
      <p v-if="!status.current" class="warning" role="status">上次评估已过期，仅供参考。</p>
      <p v-if="floor.state==='SHORTFALL'" role="alert" class="warning">生存底线缺口 {{ showMinor(floor.shortfall_minor) }} 元，仅提示，不阻止操作。</p>
      <p v-if="report.drawdown_alert" role="alert" class="warning">
        <strong>组合回撤告警</strong> <span v-if="report.portfolio_drawdown">{{ pct(report.portfolio_drawdown) }}</span>
        <span v-if="report.drawdown_threshold">（阈值 {{ pct(report.drawdown_threshold) }}）</span>
        · 冻结战术操作，禁止升档，战略定投继续
      </p>
      <p v-else-if="report.tactical_frozen || status.phase!=='ACTIVE'" class="warning">战术操作已冻结，战略定投继续</p>
      <div class="capital-core-grid">
        <section>
          <h3>生存底线 B(t) · {{ floor.state==='UNKNOWN' ? '待核验' : floor.state==='COVERED' ? '已覆盖' : '不足' }}</h3>
          <template v-if="floor.state!=='UNKNOWN'">
            <p>第一层现金<span v-if="!overview">（{{ parameter('survival.tier1_cash_months') }} 个月）</span>目标 {{ showMinor(floor.tier1_minor) }} 元，缺口 {{ showMinor(floor.tier1_gap_minor) }} 元</p>
            <p>第二层累计<span v-if="!overview">（{{ parameter('survival.tier2_total_months') }} 个月）</span>目标 {{ showMinor(floor.tier2_minor) }} 元</p>
            <p>已计现金 {{ showMinor(floor.cash_used_minor) }} 元 · 短债 {{ showMinor(floor.bond_used_minor) }} 元</p>
          </template>
        </section>
        <section>
          <h3>增量战略配置 · 元</h3>
          <template v-if="plan">
            <p><span v-for="(amount,key) in plan.buy_minor" :key="key">{{ labels[key] }} {{ showMinor(amount) }}&emsp;</span></p>
            <p>未分配 {{ showMinor(plan.unallocated_minor) }} · 战术预留 {{ showMinor(report.tactical_reserved_minor) }}</p>
            <details><summary>配置明细与 Q1 队列（{{ Object.keys(plan.q1_minor).length }}）{{ report.anomaly ? ' · 申购状态异常' : '' }}</summary>
            <p v-if="plan.equity_minor">股票明细 · <span v-for="(amount,key) in plan.equity_minor" :key="key">{{ labels[key] }} {{ showMinor(amount) }}&emsp;</span></p>
            <p v-if="plan.barbell_minor">债券明细 · <span v-for="(amount,key) in plan.barbell_minor" :key="key">{{ labels[key] }} {{ showMinor(amount) }}&emsp;</span></p>
            <p v-if="plan.us_equity_share || plan.us_equity_capped">
              <span v-if="plan.us_equity_share">当前美股占股票 {{ pct(plan.us_equity_share) }} </span>
              <strong v-if="plan.us_equity_capped">已按美股合计 75% 上限调整</strong>
            </p>
            <p>Q1 队列 · <span v-if="!Object.keys(plan.q1_minor).length">无待分配资金</span>
              <span v-for="(amount,key) in plan.q1_minor" :key="key">{{ labels[key] ?? key }} {{ showMinor(amount) }}&emsp;</span>
              {{ report.resumed ? '已恢复分配' : '' }} {{ report.anomaly ? '申购状态异常' : '' }}</p>
            <p v-if="Object.keys(plan.q1_minor).length && plan.q1_destinations.length">
              暂存去向 · {{ plan.q1_destinations.map(key=>key==='MMF'?'货币基金':'短债').join(' / ') }}
            </p>
            </details>
          </template>
          <p v-else>分配计划与 Q1 队列待核验</p>
          <p v-for="conflict in report.limit_conflicts" :key="conflict.codes.join(',')" class="warning">
            基金分类冲突，已冻结共享额度池 · {{ conflict.codes.join('、') }}
          </p>
        </section>
        <section><h3>目标 G · {{ phases[status.phase] }}</h3>
          <p v-if="report.drawdown_threshold">组合回撤 {{ report.portfolio_drawdown ? pct(report.portfolio_drawdown) : '待核验' }} · 阈值 {{ pct(report.drawdown_threshold) }}</p>
          <button v-if="!overview && status.current && status.can_confirm && !report.drawdown_alert" :disabled="busy || blocked" @click="execute('REARM')">确认恢复</button>
          <button v-if="!overview && status.current && status.downshift_mode==='MANUAL' && status.phase==='ACTIVE'"
            :disabled="busy || blocked" @click="execute('PAUSE')">手动降档</button>
          <small v-if="!overview && status.current && disabledReason && (status.can_confirm || status.downshift_mode==='MANUAL')">{{ disabledReason }}</small>
        </section>
      </div>
      <section v-if="!overview && status.current && status.pending_savings.length" class="capital-pending-panel">
        <header><h3>待切分收入 · {{ status.pending_savings.length }} 笔</h3><span class="rule">{{ splitRule }}</span></header>
        <div v-for="event in status.pending_savings" :key="event.event_key" class="saving-row">
          <time>{{ event.as_of_date }}</time>
          <span>{{ event.kind==='SALARY' ? '工资' : '收入' }}{{ event.label ? ' · ' + event.label : '' }}</span>
          <strong>{{ showMinor(event.amount_minor) }} 元</strong>
          <button :disabled="busy || blocked || floor.state==='UNKNOWN'" @click="execute('RESERVE', event)">按当前规则切分</button>
        </div>
        <small v-if="disabledReason || floor.state==='UNKNOWN'">{{ disabledReason || '生存底线待核验，暂不能切分' }}</small>
      </section>
    </template>
    <p v-if="notice" :class="severity" role="status">{{ receipt }} {{ notice }}
      <button v-if="severity==='pending'" :disabled="busy" @click="refresh">核对最新状态</button>
    </p>
  </section>
</template>

<style scoped>
.capital { padding: 16px; container-type: inline-size; color: var(--pam-text); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
header { display:flex; flex-wrap:wrap; gap:8px; justify-content:space-between; align-items:center; }
.capital-core-grid { display:grid; grid-template-columns:1fr 1.35fr .9fr; gap:16px; }
.capital-core-grid > section { min-width:0; }
h2,h3 { margin:6px 0; font-size:17px; }
h3 { font-size:14px; }
p { margin:6px 0; line-height:1.6; }
summary { cursor:pointer; color:var(--pam-link); }
small { display:block; color:var(--pam-muted); }
.capital-pending-panel { margin-top:14px; border-top:1px solid var(--pam-border-soft); padding-top:10px; }
.saving-row { display:grid; grid-template-columns: 7em minmax(0,1fr) minmax(8em,auto) auto; gap:12px; align-items:center; padding:8px 0; border-top:1px solid var(--pam-border-soft); }
.saving-row strong { text-align:right; }
.success,.warning,.pending,.error,.rule { padding:6px 10px; border-radius:var(--pam-control-radius); }
.rule,.pending { color:var(--pam-link); background:var(--pam-accent-soft); }
.success { color:var(--pam-success); background:var(--pam-success-soft); }
.warning { color:var(--pam-warning); background:var(--pam-warning-soft); }
.error { color:var(--pam-danger); background:var(--pam-danger-soft); }
@container (max-width: 800px) {
  .capital-core-grid { grid-template-columns:1fr 1.2fr; }
}
@container (max-width: 580px) {
  .capital-core-grid { grid-template-columns:minmax(0,1fr); gap:8px; }
  .saving-row { grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:6px; }
  .saving-row strong { grid-area:1/2; }
  .saving-row button { justify-self:end; }
}
</style>
