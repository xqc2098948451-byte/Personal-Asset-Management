<script setup lang="ts">
import { computed, ref } from 'vue'
import { type ReadTransport, useResource } from '../read/resource'
import { readEnvelope, sameRun } from '../read/contracts'
import { repaymentCoverage } from '../finance/coverage'
import { bondPortfolioData } from '../bonds/contracts'
import { readCashflows } from '../bonds/read-cashflows'
import { dcaDeductions } from './contracts'
import { fixedDecimal } from '../read/format'
import { showMinor } from '../finance/contracts'
import { maskMoney } from '../theme/privacy'
import { budgets, calendar, due, plusDays, type Entry, type Expense } from './schedule'

const props = defineProps<{ client: ReadTransport; start: string; expenses: Expense[]; missing: boolean
  expensesGeneration?: number
  snapshot?: { run_id: string; data_generation: number; strategy_version_id: string }
  plans: { plan_id: string; effective_date: string; active: boolean; frequency_kind: string }[] }>()
const days = ref(30)
async function bonds(generations: Set<number>) {
  const body = readEnvelope(await props.client.request('/api/v1/bonds/'), 'asset-read-v1', bondPortfolioData)
  generations.add(body.data_generation)
  if (props.snapshot) sameRun(props.snapshot, body)
  const flows = await readCashflows(props.client, body)
  return { holdings: body.data.holdings, ...flows.data }
}
const { value, busy, refresh } = useResource(async () => {
  const generations = new Set<number>()
  const [coverage, deductions, contracts] = await Promise.allSettled([
    (async () => {
      const body = readEnvelope(await props.client.request('/api/v1/finance/coverage/'), 'asset-read-v1', repaymentCoverage)
      generations.add(body.data_generation)
      if (props.snapshot) sameRun(props.snapshot, body)
      return body.data.forecast
    })(),
    (async () => {
      const body = dcaDeductions(await props.client.request('/api/v1/cash/dca-deductions/'))
      generations.add(body.data_generation)
      return body.data
    })(),
    bonds(generations),
  ])
  return { generations, debt: coverage.status === 'fulfilled' ? coverage.value : null,
    dca: deductions.status === 'fulfilled' ? deductions.value : null,
    bond: contracts.status === 'fulfilled' ? contracts.value : null }
})
const staleGeneration = computed(() => {
  const generations = new Set(value.value?.generations)
  if (props.snapshot) generations.add(props.snapshot.data_generation)
  if (props.expensesGeneration != null) generations.add(props.expensesGeneration)
  return generations.size > 1
})
const schedule = computed(() => {
  const { start } = props
  const end = plusDays(start, days.value)
  const rows = budgets(start, days.value, props.expenses)
  const { debt, dca, bond } = value.value ?? {}
  const missing = new Set<string>()
  if (props.expenses.some(e => e.cadence === 'ANNUAL' && e.due_month == null)) missing.add('年付月份')
  if (props.missing) missing.add('支出预算')
  if (debt?.state !== 'READY') missing.add('还款')
  if (!dca) missing.add('定投')
  if (!bond || (bond.holdings.length && bond.coverage !== 'FULL')) missing.add('债券')
  for (const p of debt?.payments ?? []) {
    if (!p.overdue) rows.push({ date: p.date, kind: '还款', minor: -BigInt(p.amount_minor) })
  }
  if (props.plans.some(p => p.active && !dca?.plans.some(item => item.plan_id === p.plan_id))) missing.add('定投绑定')
  const recorded = new Set(dca?.records.map(r => r.plan_id + r.deduction_date))
  for (const p of dca?.plans ?? []) {
    if (!p.cash_position_id) { missing.add('未绑定扣款账户的定投'); continue }
    const plan = props.plans.find(r => r.plan_id === p.plan_id)
    if (!plan || plan.frequency_kind !== p.frequency_kind) { missing.add('定投生效日'); continue }
    if (!plan.active) continue
    for (let i = 0; i < days.value; i++) {
      const date = plusDays(start, i)
      if (!recorded.has(p.plan_id + date) && due(date, plan.effective_date, p.frequency_kind))
        rows.push({ date, kind: '预计定投', minor: -BigInt(p.amount_minor) })
    }
  }
  for (const p of bond?.cashflows ?? []) {
    if (p.received || p.date < start || p.date >= end) continue
    if (p.amount.state !== 'EVALUATED' || p.amount.value == null || p.amount.unit !== 'CNY') { missing.add('回款金额'); continue }
    const matches = bond!.holdings.filter(h => h.asset_code === p.instrument_code &&
      (!p.holding_id || h.holding_id === p.holding_id) && (!p.bank_code || h.bank_code === p.bank_code) &&
      (!p.revision_id || h.revision_id === p.revision_id))
    const maturity = matches.length === 1 && matches[0]?.maturity_date
    rows.push({ date: p.date, kind: maturity ? maturity === p.date ? '债券到期回款' : '债券付息' : '债券回款',
      minor: BigInt(fixedDecimal(p.amount.value, 2).replace('.', '')) })
  }
  const events = rows.filter(r => r.date >= start && r.date < end).sort((a,b) => a.date.localeCompare(b.date))
  const groups = new Map<string, Entry[]>()
  let income = 0n, expense = 0n
  for (const row of events) {
    if (row.minor > 0n) income += row.minor
    else expense -= row.minor
    if (!groups.has(row.date)) groups.set(row.date, [])
    groups.get(row.date)!.push(row)
  }
  return { events, groups, income, expense, missing: [...missing].join('、') }
})
const money = (n: bigint) => maskMoney(showMinor(n))
function download() {
  if (staleGeneration.value) return
  if (schedule.value.missing && !window.confirm(schedule.value.missing + '依据不全，导出的日历仅含已知来源。继续导出？')) return
  const url = URL.createObjectURL(new Blob([calendar(schedule.value.events)], { type: 'text/calendar;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'pam-' + props.start + '.ics'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>
<template>
  <section class="schedule" :aria-busy="busy">
    <header><div class="asset-tabs" role="group" aria-label="日程范围"><button v-for="n in [7, 30, 90]" :key="n" type="button" :aria-pressed="days === n" @click="days = n">{{ n }}天</button></div>
      <button type="button" :disabled="busy || staleGeneration || !schedule.events.length" @click="download">导出日历 .ics</button></header>
    <p v-if="busy" role="status">正在读取日程…</p>
    <p v-else-if="staleGeneration" role="status">数据同步中，待各模块代次一致后展示。<button type="button" @click="refresh()">重试</button></p>
    <template v-else>
      <p v-if="schedule.missing" role="status">{{ schedule.missing }}依据不全，仅汇总已知项目。<button type="button" @click="refresh()">重试</button></p>
      <small>{{ start }} 起 · 单位为元 <strong v-if="schedule.missing">· 合计仅含已知来源</strong></small>
      <dl class="schedule-metrics">
        <div><dt>流入</dt><dd>{{ money(schedule.income) }}</dd></div>
        <div><dt>流出</dt><dd>{{ money(schedule.expense) }}</dd></div>
        <div><dt>净流入</dt><dd>{{ money(schedule.income - schedule.expense) }}</dd></div>
      </dl>
      <small>预算按月初提醒，当月未付部分列在今天，外币沿用预算折算。工作日定投按周一至周五估算，未调整休市。日历仅保留日期和类型，同日同类合并。</small>
      <div class="days"><div v-for="[date, rows] in schedule.groups" :key="date">
        <time>{{ date }}</time><div v-for="(row,i) in rows" :key="i" class="event"><span :title="row.kind">{{ row.kind }}</span><span>{{ money(row.minor) }} 元</span></div>
      </div></div>
      <p v-if="!schedule.events.length">所选区间暂无已知日程。</p>
    </template>
  </section>
</template>
<style scoped>
.schedule { font-size:13px; }
header,.event { display:flex;gap:8px;flex-wrap:wrap; }
header { margin:12px 0; justify-content:space-between; align-items:center; }
.schedule .asset-tabs { margin:0; padding:3px; gap:3px; }
.schedule .asset-tabs,.asset-tabs button { border-radius:var(--pam-pill-radius); }
.schedule-metrics { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:6px; margin:6px 0 10px; }
.schedule-metrics div,time { padding:8px; background:var(--pam-glass-inset); border-radius:var(--pam-control-radius); }
.schedule-metrics div { border:1px solid var(--pam-border-soft); }
.schedule-metrics div:last-child { background:var(--pam-accent-soft); color:var(--pam-link); }
dd,.event,time { font-family:var(--pam-numeric-font); font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
dd { margin:4px 0 0; font-size:clamp(14px,1.5vw,18px); font-weight:650; }
.days { margin-top:12px; display:grid; gap:7px; }
.days > div { min-width:0; border:1px solid var(--pam-border-soft); border-radius:var(--pam-control-radius); padding:8px 10px; }
.days time { background:none; padding:0 0 4px; font-size:12px; border-bottom:1px solid var(--pam-border-soft); }
.days .event { flex-wrap:nowrap; padding:5px 0 0; font-size:12.5px; }
.event span:first-child { font-family:var(--pam-font); font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.event span:last-child { flex:none; }
time { display:block; font-weight:600; color:var(--pam-muted); }
.event { padding:8px; justify-content:space-between; }
small,dt { color:var(--pam-muted); font-size:12px; }
@media (min-width:800px) {
  .days { max-height:55vh; overflow:auto; }
}
</style>
