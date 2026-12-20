<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ApiClient } from '../../api/client'
import { readEnvelope, sameRun } from '../read/contracts'
import { reason } from '../read/format'
import { showMinor } from '../finance/contracts'
import { maskMoney } from '../theme/privacy'
import { decodeScenarios, names } from './scenarioComparison'

const props = defineProps<{client:ApiClient; version:string; runId:string|null; dataGeneration:number|null}>()
const result = ref<ReturnType<typeof decodeScenarios>>()
const busy = ref(false), error = ref('')
const fields = {personal_total_minor:'个人总资产',net_assets_minor:'净资产',strategic_base_minor:'战略基数',
  cash_available_minor:'可用现金',eligible_bond_minor:'合格债券',floor_shortfall_minor:'底线缺口'}
const reasons:Record<string,string> = {
  SELL_QUOTE_UNAVAILABLE:'缺少卖出全价', BOND_TERMS_UNAVAILABLE:'债券条款不可用',
  QUOTE_TERMS_MISMATCH:'报价与条款不匹配', ROUNDTRIP_FAILED:'价格复算不一致',
  INVALID_TERMS_OR_PRICE:'条款或价格无效', SKIPPED_BONDS_HELD_AT_BASELINE:'跳过的债券保留基准价',
  FLOOR_UNAVAILABLE:'底线未知', CASH_BRIDGE_UNAVAILABLE:'现金依据不足', NET_ASSETS_UNAVAILABLE:'净资产未知',
  CASH_EXCLUDED:'未计现金', BONDS_EXCLUDED:'未计债券', coverage:'偿债覆盖', equity:'股票市值',
  DCA_CALENDAR_BUDGET_UNKNOWN:'定投日历预算未知', FINANCIAL_STATE_UNSET:'未设置财务状态',
}
const noteLabel = (key:string) => reasons[key] ?? fields[key as keyof typeof fields] ?? reason(key)
const money = (v:string|number|null) => v == null ? '未知' : maskMoney(showMinor(v))
const ready = computed(() => props.client.state?.authenticated !== false && !!props.version && !!props.runId && props.dataGeneration !== null)
let revision = 0
watch(() => [props.client.state?.accountId,props.client.state?.authenticated,props.runId,props.version,props.dataGeneration], () => {
  revision++
  busy.value=false
  result.value=undefined
  error.value=''
},{flush:'sync'})
async function compare() {
  if (!ready.value || busy.value || !props.runId || props.dataGeneration === null) return
  const body = {run_id:props.runId,strategy_version_id:props.version,data_generation:props.dataGeneration}
  const id = ++revision
  busy.value=true
  error.value=''
  result.value=undefined
  try {
    const response = readEnvelope(await props.client.request('/api/v1/portfolio/trial/scenarios/',{method:'POST',body}),
      'asset-read-v1',decodeScenarios)
    if (id !== revision) return
    sameRun(response,body)
    result.value=response.data
  } catch {
    if (id === revision) error.value='无法核对同批情景，请刷新估值后重试。'
  } finally { if (id === revision) busy.value=false }
}
</script>
<template>
  <section class="bento-card stress">
    <header><h2>压力情景对比</h2>
      <button class="action-primary" :disabled="busy || !ready" @click="compare">{{ busy?'计算中…':'运行压力情景对比' }}</button>
    </header>
    <p>基于同批估值，金额单位为元。组合冲击同时计入收入中断、利率上升与股票下跌。</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="result">
      <p v-if="!result.baseline_parity_ok || result.parity_mismatches.length" role="alert">基准未通过复核，请谨慎解读。{{ result.parity_mismatches.map(noteLabel).join('、') }}</p>
      <p>收入中断至 {{ result.interruption_end_date }}，暂停定投按整个预测期计算。</p>
      <div class="comparisons">
        <article v-for="row in result.scenarios" :key="row.scenario" :data-scenario="row.scenario">
          <h3>{{ names[row.scenario] }}</h3>
          <dl>
            <div v-for="(title,key) in fields" :key="key"><dt>{{ title }}</dt><dd>{{ money(row[key]) }}</dd></div>
            <div><dt>偿债预测</dt><dd>{{ {READY:'完整',PARTIAL:'部分',UNAVAILABLE:'不可用'}[row.coverage.state] }}</dd></div>
            <div><dt>预测截至</dt><dd>{{ row.coverage.horizon_end_date ?? '未知' }}</dd></div>
            <div><dt>首次缺口日</dt><dd>{{ row.coverage.earliest_shortfall_date ?? (row.coverage.state==='READY'?'无':'未知') }}</dd></div>
            <div><dt>首次缺口</dt><dd>{{ money(row.coverage.earliest_shortfall_minor) }}</dd></div>
            <div><dt>最大缺口</dt><dd>{{ money(row.coverage.max_shortfall_minor) }}</dd></div>
            <div><dt>日内最低余额</dt><dd>{{ money(row.coverage.lowest_intraday_minor) }}</dd></div>
          </dl>
          <small v-if="row.coverage.first_unknown_month">自 {{ row.coverage.first_unknown_month }} 起未知</small>
          <small v-for="note in new Set([...row.caveats,...row.exclusions,...row.coverage.exclusions,row.coverage.reason])" :key="note ?? ''">{{ note && noteLabel(note) }}</small>
          <template v-if="row.scenario==='RATE_UP_150BP'">
            <p v-for="bond in row.rate_shock_details" :key="bond.holding_id">{{ bond.bond_code }} ·
              {{ bond.status==='SKIPPED' ? '跳过 · '+(reasons[bond.reason ?? ''] ?? bond.reason ?? '原因未知') : '重估变动 '+money(bond.delta_minor) }}</p>
          </template>
        </article>
      </div>
    </template>
  </section>
</template>
<style scoped>
.stress { min-width:0; overflow-wrap:anywhere; scroll-margin-top:calc(160px + var(--pam-safe-top)) }
header, dl div { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:4px }
.comparisons { display:grid; grid-template-columns:minmax(0,1fr); gap:12px }
article { padding:12px; border:1px solid var(--pam-border-soft); border-radius:12px }
[data-scenario^="COMBINED"] {  border-color:var(--pam-accent); background:color-mix(in srgb,var(--pam-accent) 6%,transparent) }
h3 { font-size:15px; margin:0 }
dl, p, small { font-size:13px; line-height:1.7 }
dd { margin:0; font-variant-numeric:tabular-nums; font-weight:600 }
small { display:block }
[role=alert], small { color:var(--pam-warning) }
@media(max-width:1100px){ .comparisons {  gap:6px } [data-scenario^="COMBINED"] { grid-column:auto } }
@media(max-width:600px){ article { padding:8px } article:not([data-scenario^="COMBINED"]) { grid-column:1/-1 } [data-scenario^="COMBINED"] dl div { display:block } }
@media(min-width:651px){ article dl { display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px; } article dl div {display:block;} }
</style>
