<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import { watch } from 'vue'
import type { ApiClient } from '../../api/client'
import { readEnvelope, metric } from '../read/contracts'
import { dictionary, shape } from '../read/decode'
import { useAutoRefresh } from '../read/auto-refresh'
import { percent, reason } from '../read/format'
import { useResource } from '../read/resource'
import { showMinor } from '../finance/contracts'
import { ROOT, type Version } from './model'
import { capitalStatus } from './capital'
import { assets, labels, distances, scaled, display } from './allocation'

const emit = defineEmits<{
  batch: [value: {runId:string; dataGeneration:number} | null]
  'apply-plan': [changes: Record<string,string>]
}>()
const props = defineProps<{ client:ApiClient; version:Version }>()
const {value, busy, error, refresh} = useResource(async () => {
  const { client, version } = props
  const overview = readEnvelope(await client.request('/api/v1/overview/'),'asset-read-v1',
    shape({strategic_base:metric, equity:metric, top_level_weights:dictionary(metric), equity_bucket_weights:dictionary(metric)}))
  if (overview.strategy_version_id !== version.id) throw new Error('strategy')
  let capital
  if (version.schema_version === 4) {
    try { capital = capitalStatus(await client.request(ROOT+'capital/'), version.id, overview) }
    catch { /* Keep allocation visible if no matching capital report has been published. */ }
  }
  const plan = capital?.current ? capital.report.plan : null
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
  return { rows, reconciliation, batch:{runId:overview.run_id,dataGeneration:overview.data_generation}, date:overview.valuation_date, planned:!!plan, capped:plan?.us_equity_capped,
    frozen:capital && (capital.phase!=='ACTIVE'||capital.report.tactical_frozen||capital.report.drawdown_alert),
    share:share===null ? null : display(share*100n), reached:share!==null && share>=scaled('0.75') }
})
watch([value,error],()=>emit('batch',error.value ? null : value.value?.batch ?? null),{immediate:true})
useAutoRefresh(refresh,()=>busy.value)
</script>
<template>
  <section class="bento-card workbench">
    <div class="section-head"><h2>配置偏差与下一笔</h2><button :disabled="busy" @click="refresh()">刷新</button></div>
    <p v-if="error" role="status">无法读取同版估值，请在策略发布并完成估值后刷新。</p>
    <template v-else-if="value">
      <p>{{ value.date }} · 战略资产已按策略扣除预留，股票子类按股票总额计算。金额单位为元。</p>
      <p class="notice">美股占股票 {{ value.share===null?'暂无权重':value.share+'%' }} · 上限 75% {{ value.reached?' · 已达上限':value.capped?' · 下一笔受限':'' }}</p>
      <p v-if="value.frozen" role="alert">战术资金已冻结，暂停新增战术分配。</p>
      <p v-if="!value.planned">暂无同批有效增量计划，建议列暂不可用。</p>
      <div v-if="value.reconciliation" class="notice">
        可用预算 {{ maskMoney(showMinor(value.reconciliation.budget)) }} · 本期可执行 {{ maskMoney(showMinor(value.reconciliation.executable)) }} ·
        Q1 队列暂存 {{ maskMoney(showMinor(value.reconciliation.queued)) }} · 未分配余额 {{ maskMoney(showMinor(value.reconciliation.remaining)) }}
        <button type="button" :disabled="busy || !value.reconciliation.complete || value.reconciliation.executable==='0'"
          @click="emit('apply-plan', {...value.reconciliation.changes})">一键填入试算</button>
      </div>
      <div class="scroll"><table>
        <thead><tr><th>资产</th><th>战略金额</th><th>权重</th><th>目标区间</th><th>偏差（百分点）</th><th>到边界</th><th>到中点</th><th>下一笔</th></tr></thead>
        <tbody><tr v-for="r in value.rows" :key="r.key" :class="{sub:r.bucket}">
          <th scope="row">{{ labels[r.key] }}</th><td>{{ maskMoney(r.amounts?.amount ?? '—') }}</td>
          <td>{{ r.weight ? percent(r.weight,2)+'%' : r.unavailable }}</td><td>{{ r.band }}</td>
          <td>{{ r.amounts?.pp ?? '—' }}</td><td>{{ maskMoney(r.amounts?.gap ?? '—') }}</td><td>{{ maskMoney(r.amounts?.mid ?? '—') }}</td>
          <td>{{ r.buy==null?'—':maskMoney(showMinor(r.buy)) }}</td>
        </tr></tbody>
      </table></div>
      <small>偏差为当前权重减最近边界，区间内记零。金额正值为缺口，负值为超额。投资现金的下一笔为未分配余额，子类已包含在股票合计中。</small>
    </template>
    <p v-else>正在读取配置…</p>
  </section>
</template>
<style scoped>
.section-head{display:flex;align-items:center;justify-content:space-between}
.section-head h2{font-size:16px;margin:0}
[role=alert]{color:var(--pam-warning)}
.workbench{min-width:0;margin-bottom:14px;padding:16px}
.scroll{overflow:auto;margin:12px 0}
table{width:100%;border-spacing:0;font-size:13px;font-variant-numeric:tabular-nums}
th,td{white-space:nowrap;text-align:right;padding:10px 8px;border-bottom:1px solid var(--pam-border-soft)}
th:first-child{position:sticky;left:0;background:var(--pam-surface);text-align:left}
.sub,p,small{color:var(--pam-muted);font-size:13px}
.notice,td:last-child{color:var(--pam-link);font-weight:600}
.notice{padding:8px 12px;background:var(--pam-accent-soft);border-radius:8px}
</style>
