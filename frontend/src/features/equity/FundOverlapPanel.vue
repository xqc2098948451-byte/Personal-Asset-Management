<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import type { ApiClient } from '../../api/client'
import { record } from '../read/decode'
import { percent } from '../read/format'
import { privacyMode } from '../theme/privacy'
import { decodeOverlap, disclosureBody, limit, pendingLabel, statuses } from './fundOverlap'

const props = defineProps<{client:Pick<ApiClient,'request'> & {state?:Pick<ApiClient['state'],'accountId'|'authenticated'>}; valuationDate:string|null}>()
const source = ref(''), error = ref(''), busy = ref(false)
const result = shallowRef<ReturnType<typeof decodeOverlap>>()
type Group = NonNullable<ReturnType<typeof decodeOverlap>['proxy']>
const expanded = ref<string[]>([])
const manual = ref(false)
const canShowWeights = computed(() => result.value?.status==='READY' || result.value?.status==='PARTIAL')
const kinds:Record<string,string> = {
  DIRECT:'直接持股', ETF_FEEDER:'ETF 联接', TARGET_UNAVAILABLE:'目标 ETF 同期披露缺失',
  DISCLOSURES_MISSING:'待补充披露',
}
const groups = computed(() => {
  const data = result.value
  if (!data || !canShowWeights.value) return []
  const items:{name:string;data:Group}[] = [{name:'实际持仓',data}]
  if (data.proxy)
    items.push({name:'代理组（单列）',data:data.proxy})
  return items
})
function pct(value:string|null) {
  if (value===null) return '未知'
  const rounded=percent(value,2)
  if (rounded==='0.00' && /[1-9]/.test(value)) return '<0.01%'
  if (rounded==='100.00' && value.startsWith('0.')) return '>99.99%'
  return rounded+'%'
}
let revision = 0
function reset() {
  revision++
  result.value=undefined
  expanded.value=[]
  busy.value=false
  error.value=''
}
watch(source,reset,{flush:'sync'})
watch(() => [props.client.state?.accountId,props.client.state?.authenticated,props.valuationDate], () => {
  source.value=''
  reset()
  if (props.client.state?.authenticated !== false) void preview(true)
},{immediate:true,flush:'sync'})
async function load(event:Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value=''
  if (!file) return
  source.value=''
  reset()
  const id=revision
  if (file.size>limit) { error.value='文件超过 512,000 字节。'; return }
  try {
    const value=await file.text()
    if (id===revision) source.value=value
  } catch { if (id===revision) error.value='无法读取文件。' }
}
async function preview(empty=false) {
  if (props.client.state?.authenticated === false) return
  reset()
  const id=revision
  let body
  try {
    body=empty ? (props.valuationDate ? {valuation_date:props.valuationDate} : {}) : disclosureBody(source.value,props.valuationDate)
  } catch { error.value='请核对 JSON、估值日和大小。金额请使用安全整数分，或改用组合权重。'; return }
  manual.value=!empty
  busy.value=true
  try {
    const response=record(await props.client.request('/api/v1/equity/overlap/',{method:'POST',body}))
    if (id!==revision) return
    if (response.valuation_date && props.valuationDate && response.valuation_date!==props.valuationDate) throw new Error()
    result.value=decodeOverlap(response.data)
  } catch { if (id===revision) error.value='披露核验暂不可用，重合度未知。' }
  finally { if (id===revision) busy.value=false }
}
</script>
<template>
  <section class="bento-card asset-card overlap">
    <h2>基金重合度与集中度</h2>
    <div class="badges">
      <strong>{{ (result?.mode ?? (manual ? 'MANUAL' : 'AUTO'))==='AUTO' ? '自动接入 · AUTO' : '手动预览 · MANUAL' }}</strong>
      <template v-if="result && result.mode!=='MANUAL' && (result.mode || !manual)">
        <span>已披露 {{ result.disclosures.filter(item => item.disclosure).length }}</span>
        <span>待处理 {{ result.pending_holdings.length }}</span>
      </template>
    </div>
    <p>截至 {{ valuationDate ?? '服务端当日' }} · {{ result ? statuses[result.status] : busy ? '核验中' : '待补充披露 / 未知' }}
      <span v-if="result?.reason && result.reason!=='UNKNOWN'"> · {{ result.reason }}</span></p>
    <p>重合下限仅计两只基金共同披露的较小净值权重。未披露部分未知，代理组不并入实际持仓。</p>
    <details>
      <summary>预览已核验披露 JSON</summary>
      <p>提供 funds 数组，可附 direct_holdings。使用组合权重或统一市值（分），最多 512,000 字节。仅提交至重合度接口，不保存。</p>
      <template v-if="!privacyMode">
        <input type="file" accept=".json,application/json" aria-label="选择披露文件" @change="load">
        <textarea v-model="source" aria-label="披露 JSON" rows="4" autocomplete="off" spellcheck="false" placeholder='{"funds":[]}'></textarea>
        <button :disabled="busy || !source.trim()" @click="preview()">预览重合度</button>
      </template>
      <span v-else>隐私模式下隐藏披露原文。</span>
      <button :disabled="busy" @click="source=''; preview(true)">清空并重新核验</button>
    </details>
    <p v-if="error" role="status">{{ error }}</p>
    <template v-if="result && result.status!=='REJECTED_FUTURE_DISCLOSURE'">
      <div v-if="result.pending_holdings.length" class="cards" role="status">
        <div v-for="row in result.pending_holdings" :key="row.share_code" class="pending">
          <strong>份额 {{ row.share_code }}</strong>
          <span v-if="row.parent_code"> → 母基金 {{ row.parent_code }}</span>
          <span v-if="row.target_etf_code"> → 目标 ETF {{ row.target_etf_code }}</span>
          <p>{{ pendingLabel(row) }}</p>
        </div>
      </div>
      <p v-if="result.owner_valuation_date">账户估值 {{ result.owner_valuation_date }} · 已纳入 {{ result.owner_fund_codes.length }} 只基金</p>
      <div class="cards" v-if="result.disclosures.length">
        <div v-for="row in result.disclosures" :key="row.share_code">
          <strong>份额 {{ row.share_code }}</strong> → 母基金 {{ row.parent_code ?? '待核验' }}
          <template v-if="row.target_etf_code"> → 目标 ETF {{ row.target_etf_code }}
            <span v-if="canShowWeights">（{{ pct(row.target_weight) }}）</span>
          </template>
          <p>{{ kinds[row.coverage_kind ?? ''] ?? row.coverage_kind }} {{ row.stale_reason }}</p>
          <p v-if="row.disclosure">报告期末 {{ row.disclosure.report_end_date }} · 发布 {{ row.disclosure.published_at }}</p>
          <p v-if="row.target_disclosure">ETF 报告期末 {{ row.target_disclosure.report_end_date }} · 发布 {{ row.target_disclosure.published_at }}</p>
          <p v-if="canShowWeights && row.disclosure">覆盖 {{ pct(row.disclosed_coverage) }} · 未知 {{ pct(row.unknown_weight) }}</p>
        </div>
      </div>
    </template>
    <article v-for="{name,data} in groups" :key="name">
      <h3>{{ name }}</h3>
      <p>披露覆盖 {{ pct(data.disclosed_coverage) }} · 未知权重 {{ pct(data.unknown_weight) }}</p>
      <details v-if="data.funds.length"><summary>各基金覆盖率</summary>
        <p v-for="fund in data.funds" :key="fund.fund_code">{{ fund.fund_code }} · 已披露 {{ pct(fund.disclosed_coverage) }} · 未知 {{ pct(fund.unknown_weight) }}</p>
      </details>
      <div class="pairs">
        <p v-for="pair in data.pairs" :key="JSON.stringify([pair.fund_a,pair.fund_b])">{{ pair.fund_a }} / {{ pair.fund_b }} <small v-if="pair.same_parent">同母基金</small> · 重合下限 {{ pct(pair.overlap_lower_bound) }}</p>
        <p v-if="!data.pairs.length">重合下限未知，缺少可比较的基金对。</p>
      </div>
      <table v-if="data.look_through.length">
        <caption>穿透持仓 {{ expanded.includes(name) ? '全部' : 'Top 10' }}
          <button v-if="data.look_through.length>10" type="button" :aria-expanded="expanded.includes(name)"
            @click="expanded=expanded.includes(name) ? expanded.filter(n => n!==name) : [...expanded,name]">
            {{ expanded.includes(name) ? '收起' : '查看全部' }}
          </button>
        </caption>
        <thead><tr><th>市场</th><th>证券名称 / 代码</th><th>组合权重</th></tr></thead>
        <tbody><tr v-for="row in data.look_through.slice(0, expanded.includes(name) ? undefined : 10)" :key="JSON.stringify([row.market,row.security_id])">
          <td>{{ row.market }}</td><td>
            <strong v-if="row.security_name">{{ row.security_name }} </strong>{{ row.security_id }}
            <details v-if="row.contributions.length">
              <summary>贡献明细（{{ row.contributions.length }}）</summary>
              <p v-for="part in row.contributions" :key="part.share_code">
                份额 {{ part.share_code }} · 组合贡献 {{ pct(part.portfolio_weight) }}
                <span v-if="part.direct_weight!==null"> · 直接持股 {{ pct(part.direct_weight) }}</span>
                <span v-if="part.target_etf_code"> · ETF {{ part.target_etf_code }} {{ pct(part.target_weight) }} × 持股 {{ pct(part.target_equity_weight) }}</span>
              </p>
            </details>
          </td><td>{{ pct(row.portfolio_weight) }}</td>
        </tr></tbody>
      </table>
    </article>
  </section>
</template>
<style scoped>
.overlap { min-width:0; overflow-wrap:anywhere; scroll-margin-top:calc(160px + var(--pam-safe-top)); font-variant-numeric:tabular-nums }
input, textarea, table { display:block; width:100%; max-width:100%; box-sizing:border-box; margin:10px 0 }
textarea { color:inherit; background:transparent; border:1px solid var(--pam-border-soft); padding:8px }
.overlap table { min-width:0; display:table; table-layout:fixed; border-collapse:collapse }
th,td,caption { white-space:normal; text-align:left; padding:6px; border-bottom:1px solid var(--pam-border-soft) }
th:last-child,td:last-child { text-align:right }
article { border-top:1px solid var(--pam-border-soft); margin-top:12px }
.pairs { max-height:14rem; overflow:auto }
button { margin:4px }
summary { cursor:pointer }
.badges { display:flex; flex-wrap:wrap; align-items:center; gap:8px }
.badges span, small { border-radius:1em; padding:3px 9px; background:var(--pam-inset) }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr)); gap:10px; margin-top:12px }
.cards > div { padding:12px; border-radius:var(--pam-control-radius); background:var(--pam-inset) }
.cards .pending { border-inline-start:3px solid var(--pam-accent-border) }
.cards p, td p { margin:6px 0 0 }
th:first-child { width:15% }
th:last-child { width:25% }
td { vertical-align:top }
td details { margin-top:4px; font-size:.9em }
</style>
