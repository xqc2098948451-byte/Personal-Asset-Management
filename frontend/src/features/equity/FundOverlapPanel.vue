<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import type { ApiClient } from '../../api/client'
import { record } from '../read/decode'
import { percent } from '../read/format'
import { reportSum } from '../history/presentation'
import { decodeOverlap, fundLabel, hasPositiveWeight, marketLabel, pendingLabel, statuses } from './fundOverlap'

const props = defineProps<{client:Pick<ApiClient,'request'> & {state?:Pick<ApiClient['state'],'accountId'|'authenticated'>}; valuationDate:string|null; runId?:string|null}>()
const error = ref(''), busy = ref(false)
const result = shallowRef<ReturnType<typeof decodeOverlap>>()
type Group = NonNullable<ReturnType<typeof decodeOverlap>['proxy']>
const expanded = ref<string[]>([])
const disclosure = ref<HTMLDialogElement>()
const canShowWeights = computed(() => result.value?.status==='READY' || result.value?.status==='PARTIAL')
const acquisition = computed(() => {
  const data = result.value
  if (!data || data.mode==='MANUAL' || !canShowWeights.value) return null
  const pending = new Set(data.pending_holdings.map(row => row.share_code))
  const total = new Set([...data.owner_fund_codes, ...pending, ...data.disclosures.map(row => row.share_code)])
  const covered = data.disclosures.filter(row => row.disclosure && !pending.has(row.share_code)
    && row.coverage_kind !== 'TARGET_UNAVAILABLE')
  const count = new Set(covered.map(row => row.share_code)).size
  if (!total.size) return null
  const quantity = count===total.size ? `全部 ${count}` : `${count}/${total.size}`
  return {count,total:total.size,description:`已获取${quantity} 只持仓基金可用持仓披露，`}
})
const mixedPeriods = computed(() => {
  const dates = result.value?.disclosures.flatMap(row =>
    [row.disclosure?.report_end_date, row.target_disclosure?.report_end_date])
  return new Set(dates?.filter(Boolean)).size > 1
})
const coverageLabel = computed(() => {
  if (!result.value) return busy.value ? '核验中' : '披露待更新'
  const info = acquisition.value
  return info ? `已获取 ${info.count}/${info.total} 只` : statuses[result.value.status]
})
function splitPairs<T extends {overlap_lower_bound:string|null}>(pairs:T[]) {
  return {
    positive:pairs.filter(pair => hasPositiveWeight(pair.overlap_lower_bound)),
    zero:pairs.filter(pair => pair.overlap_lower_bound!==null && !hasPositiveWeight(pair.overlap_lower_bound)),
    unknown:pairs.filter(pair => pair.overlap_lower_bound===null),
  }
}
function group(name:string, data:Group) {
  const indices = new Map(data.index_groups.map(index => [index.index_id,index]))
  const ungrouped = new Set(data.ungrouped_funds.map(fund => fund.share_code))
  const fundPairs = indices.size
    ? data.pairs.filter(pair => ungrouped.has(pair.fund_a) || ungrouped.has(pair.fund_b))
    : data.pairs
  const indexPairs = data.index_pairs.map(pair => {
    const a = indices.get(pair.index_a), b = indices.get(pair.index_b)
    return {...pair, label:`${a?.index_name ?? pair.index_a} × ${b?.index_name ?? pair.index_b}`,
      members:(a?.member_codes.length ?? 0)+(b?.member_codes.length ?? 0)}
  })
  // The projection orders securities by descending portfolio weight.
  const top = data.look_through.slice(0,5)
  const concentration = top.length ? reportSum(top.map(row => row.portfolio_weight)) : null
  const peak = Number(top[0]?.portfolio_weight ?? 0)
  return {name,data,concentration,peak,index:splitPairs(indexPairs),...splitPairs(fundPairs)}
}
const groups = computed(() => {
  const data = result.value
  if (!data || !canShowWeights.value) return []
  const items = [group('实际',data)]
  if (data.proxy) items.push(group('代理',data.proxy))
  return items
})
function issuerLabel(issuer: Group['issuer_groups'][number]) {
  const symbols = '(' + issuer.share_classes.join('/') + ')'
  return issuer.issuer_name.endsWith(symbols) ? issuer.issuer_name : issuer.issuer_name + ' ' + symbols
}
function pct(value:string|null) {
  if (value===null) return '未知'
  const rounded=percent(value,2)
  if (rounded==='0.00' && hasPositiveWeight(value)) return '<0.01%'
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
watch(() => [props.client.state?.accountId,props.client.state?.authenticated,props.valuationDate,props.runId], () => {
  reset()
  if (props.client.state?.authenticated !== false) void preview()
},{immediate:true,flush:'sync'})
async function preview() {
  if (props.client.state?.authenticated === false) return
  reset()
  const id=revision
  busy.value=true
  try {
    const url='/api/v1/equity/portfolio-disclosures/' +
      (props.valuationDate ? '?valuation_date=' + encodeURIComponent(props.valuationDate) : '')
    const response=record(await props.client.request(url))
    if (id!==revision) return
    if (response.valuation_date && props.valuationDate && response.valuation_date!==props.valuationDate) throw new Error()
    const decoded=decodeOverlap(response.data)
    if (decoded.run_id != null && props.runId != null && decoded.run_id !== props.runId) throw new Error()
    result.value=decoded
  } catch { if (id===revision) error.value='披露核验暂不可用，重合度未知。' }
  finally { if (id===revision) busy.value=false }
}
</script>
<template>
  <section class="bento-card asset-card overlap">
    <div class="heading">
      <h2>持仓穿透与重合度</h2>
      <span class="pill">{{ coverageLabel }}</span>
      <button type="button" :disabled="busy" @click="preview()">重新核验披露</button>
    </div>
    <p class="note">
      <strong v-if="result && result.mode==='MANUAL'">手动预览 · </strong>
      截至 {{ valuationDate ?? result?.owner_valuation_date ?? '服务端当日' }}
      <template v-if="result && canShowWeights">
        · {{ acquisition?.description }}已识别重仓占权益组合 {{ pct(result.disclosed_coverage) }}（其余部分可能包括非前十大成分股、现金或衍生品等，保持未知，未补全至 100%）
      </template>
    </p>
    <p v-if="mixedPeriods" class="note">当前各持仓披露报告期不完全一致（含多期报告混用），跨期重合下限仅供参考。</p>
    <p v-if="error" role="status">{{ error }}</p>
    <div v-if="result?.pending_holdings.length" class="pending" role="status">
      {{ result.pending_holdings.length }} 只持仓基金底层持仓待更新：
      <span v-for="(row,i) in result.pending_holdings" :key="row.share_code">
        {{ i ? '、' : '' }}{{ fundLabel(row.share_code) }} · {{ pendingLabel(row) }}
      </span>
    </div>
    <article v-for="{name,data,concentration,peak,index,positive,zero,unknown} in groups" :key="name">
      <h3 v-if="name==='代理'">代理组（单列） · 披露覆盖 {{ pct(data.disclosed_coverage) }}</h3>
      <div class="xray-summary">
        <div class="xray-box">
          <template v-if="data.index_groups.length">
            <h3>指数间重合提醒</h3>
            <p class="note">按已核验的跟踪指数归组，按持仓市值加权。下限仅计共同披露的持仓。</p>
            <div v-for="pair in index.positive" :key="pair.index_a + ':' + pair.index_b" class="pair index-card">
              <b>{{ pair.label }}</b>
              <strong>组合共同敞口下限 {{ pct(pair.portfolio_common_exposure_lower_bound) }}</strong>
              <div class="bar" aria-hidden="true"><span :style="{transform:'scaleX('+pair.overlap_lower_bound+')'}"></span></div>
              <span>篮子重合下限 {{ pct(pair.overlap_lower_bound) }}</span>
              <small>{{ pair.members }} 只基金 · {{ pair.member_pair_count }} 对可比
                <template v-if="pair.member_pair_min!==null && pair.member_pair_max!==null">
                  · 逐对重合 {{ pct(pair.member_pair_min) }} – {{ pct(pair.member_pair_max) }}
                </template>
              </small>
            </div>
            <details v-if="index.zero.length">
              <summary>{{ index.zero.length }} 组指数暂无已披露重合（0.00%）</summary>
              <p v-for="pair in index.zero" :key="pair.label">{{ pair.label }} · 0.00%</p>
            </details>
            <details v-if="index.unknown.length">
              <summary>{{ index.unknown.length }} 组指数披露不足，暂不可比较</summary>
              <p v-for="pair in index.unknown" :key="pair.label">{{ pair.label }} · 重合下限未知</p>
            </details>
            <p v-if="!data.index_pairs.length">暂无可比较的指数对。</p>
          </template>
          <h3 v-else>基金重仓重合提醒</h3>
          <div v-if="data.ungrouped_funds.length" class="pending">
            未核验单一跟踪指数，以下基金单独列示
            <div v-for="fund in data.ungrouped_funds" :key="fund.share_code">{{ fundLabel(fund.share_code) }}</div>
          </div>
          <p v-if="!data.index_groups.length || data.ungrouped_funds.length" class="note">重合下限仅计共同披露的持仓，逐项取较小净值权重。</p>
          <div v-for="pair in positive" :key="JSON.stringify([pair.fund_a,pair.fund_b])" class="pair">
            <div>{{ fundLabel(pair.fund_a) }} 与 {{ fundLabel(pair.fund_b) }}
              <small v-if="pair.same_parent" class="pill">同一母基金</small>
            </div>
            <strong>重合下限 {{ pct(pair.overlap_lower_bound) }}</strong>
            <div class="bar" aria-hidden="true"><span :style="{transform:'scaleX('+pair.overlap_lower_bound+')'}"></span></div>
          </div>
          <details v-if="zero.length">
            <summary>其余 {{ zero.length }} 组暂无已披露重合</summary>
            <p v-for="pair in zero" :key="JSON.stringify([pair.fund_a,pair.fund_b])">
              {{ fundLabel(pair.fund_a) }} 与 {{ fundLabel(pair.fund_b) }} · 0.00%
              <small v-if="pair.same_parent">同一母基金</small>
            </p>
          </details>
          <details v-if="unknown.length">
            <summary>{{ unknown.length }} 组重合下限未知</summary>
            <p v-for="pair in unknown" :key="JSON.stringify([pair.fund_a,pair.fund_b])">
              {{ fundLabel(pair.fund_a) }} 与 {{ fundLabel(pair.fund_b) }}
            </p>
          </details>
          <p v-if="!data.index_groups.length && !data.pairs.length">缺少可比较的基金对。</p>
        </div>
        <div class="xray-box">
          <h3>Top 5 集中度</h3>
          <strong class="concentration">{{ pct(concentration) }}</strong>
          <div v-if="concentration !== null" class="bar" aria-hidden="true"><span :style="{transform:'scaleX('+concentration+')'}"></span></div>
          <small>已披露前五项占{{ name }}组合的权重 · 未知权重 {{ pct(data.unknown_weight) }}</small>
        </div>
      </div>
      <div v-if="data.look_through.length" class="holdings">
        <div class="heading">
          <h3>{{ name }}穿透底层持仓 {{ expanded.includes(name) ? '全部' : 'Top 5' }}</h3>
          <button v-if="data.look_through.length>5" type="button" :aria-expanded="expanded.includes(name)"
            @click="expanded=expanded.includes(name) ? expanded.filter(n => n!==name) : [...expanded,name]">
            {{ expanded.includes(name) ? '收起' : '展开全部' }}
          </button>
        </div>
        <small>点击查看各基金贡献，条长以首项为基准。</small>
        <details v-for="(row,i) in data.look_through.slice(0, expanded.includes(name) ? undefined : 5)" :key="JSON.stringify([row.market,row.security_id])">
          <summary>
            <span>{{ i+1 }}</span><span class="pill">{{ marketLabel(row.market) }}</span>
            <span>{{ row.security_name || (row.market==='FUND' ? fundLabel(row.security_id) : row.security_id) }}
              <small v-if="row.security_name">{{ row.security_id }}</small>
            </span>
            <span class="bar" aria-hidden="true"><span :style="{transform:'scaleX('+(peak ? Number(row.portfolio_weight)/peak : 0)+')'}"></span></span>
            <strong>{{ pct(row.portfolio_weight) }}</strong>
          </summary>
          <div class="parts">
            <small>{{ row.contributions.length ? '贡献明细' : '暂无贡献明细' }}</small>
              <p v-for="part in row.contributions" :key="part.share_code">
                {{ fundLabel(part.share_code) }} · 组合贡献 {{ pct(part.portfolio_weight) }}
                <span v-if="hasPositiveWeight(part.direct_weight)"> · 直接持股 {{ pct(part.direct_weight) }}</span>
                <span v-if="part.target_etf_code && hasPositiveWeight(part.target_equity_weight)">
                  · 通过 {{ part.target_etf_code }} ETF 穿透（{{ pct(part.target_weight) }} × {{ pct(part.target_equity_weight) }}）
                </span>
              </p>
          </div>
        </details>
      </div>
      <p v-else>暂无已披露的底层持仓。</p>
      <p v-if="data.issuer_groups.length" class="note">同一发行人多类股份合计：
        <span v-for="(issuer,i) in data.issuer_groups" :key="issuer.issuer_id">{{ i ? '、' : '' }}{{ issuerLabel(issuer) }} {{ pct(issuer.portfolio_weight) }}</span>
      </p>
      <details v-if="data.index_groups.length" class="products">
        <summary>同指数产品与逐对明细</summary>
        <div v-for="item in data.index_groups" :key="item.index_id" class="index-card">
          <b>{{ item.index_name }} · {{ item.member_codes.length }} 只基金</b>
          <div>组合权重 {{ pct(item.portfolio_weight) }} · 已披露 {{ pct(item.disclosed_coverage) }} · 未知 {{ pct(item.unknown_weight) }}</div>
          <div v-for="code in item.member_codes" :key="code">{{ fundLabel(code) }}</div>
        </div>
        <details v-if="data.pairs.length" class="raw">
          <summary>全部基金逐对明细（{{ data.pairs.length }} 对）</summary>
          <p v-for="pair in data.pairs" :key="JSON.stringify([pair.fund_a,pair.fund_b])">
            {{ fundLabel(pair.fund_a) }} 与 {{ fundLabel(pair.fund_b) }}
            <small v-if="pair.same_parent">同一母基金</small>
            · 重合下限 {{ pct(pair.overlap_lower_bound) }}
          </p>
        </details>
      </details>
      <details v-if="data.funds.length && (name==='代理' || !result?.disclosures.length)">
        <summary>各基金披露占比</summary>
        <p v-for="fund in data.funds" :key="fund.fund_code">{{ fundLabel(fund.fund_code) }} · {{ pct(fund.disclosed_coverage) }}</p>
      </details>
    </article>
    <template v-if="canShowWeights && result?.disclosures.length">
      <button type="button" aria-haspopup="dialog" @click="disclosure?.showModal()">查看各持仓基金披露明细</button>
      <dialog ref="disclosure" class="metadata" aria-label="持仓基金披露明细">
        <div class="heading"><h3>持仓基金披露明细</h3><button type="button" @click="disclosure?.close()">关闭</button></div>
      <table>
        <thead><tr><th>基金名称 / 代码</th><th>穿透链路</th><th>报告期与发布日</th><th>披露占比</th></tr></thead>
        <tbody><tr v-for="row in result.disclosures" :key="row.share_code">
          <td>{{ fundLabel(row.share_code) }}</td>
          <td>
            <span v-if="!row.target_etf_code && (!row.parent_code || row.parent_code===row.share_code)">直接持股</span>
            <span v-if="row.parent_code && row.parent_code!==row.share_code">母基金 {{ row.parent_code }} </span>
            <span v-if="row.target_etf_code">{{ fundLabel(row.target_etf_code,true) }}（{{ pct(row.target_weight) }}）</span>
          </td>
          <td>
            <template v-if="row.disclosure">{{ row.disclosure.report_end_date ?? '报告期待核验' }} · 发布 {{ row.disclosure.published_at?.slice(0,10) ?? '待核验' }}</template>
            <template v-else>披露待更新</template>
            <div v-if="row.target_disclosure">ETF {{ row.target_disclosure.report_end_date ?? '报告期待核验' }} · 发布 {{ row.target_disclosure.published_at?.slice(0,10) ?? '待核验' }}</div>
          </td>
          <td>{{ row.disclosure ? pct(row.disclosed_coverage) : '未知' }}</td>
        </tr></tbody>
      </table>
      </dialog>
    </template>
  </section>
</template>
<style scoped>
.overlap {
  min-width:0; overflow-wrap:anywhere; scroll-margin-top:calc(160px + var(--pam-safe-top));
  font-variant-numeric:tabular-nums; container-type:inline-size;
}
.heading, .pair { display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap }
.heading h2, h3 { margin:0; font-size:1rem }
.heading h2 { font-size:clamp(15px,5cqi,19px) }
.note, small { color:var(--pam-muted) }
.note { font-size:.85rem; margin:6px 0 0 }
.pill { font-size:12px; border-radius:1em; padding:4px 8px; color:var(--pam-text); background:var(--pam-inset); border:1px solid var(--pam-border-soft); font-weight:600; display:inline-block; box-sizing:border-box; max-width:100% }
.pending { margin-top:12px; border-inline-start:3px solid var(--pam-accent-border); background:var(--pam-inset); padding:10px 12px; border-radius:var(--pam-control-radius); font-size:.9rem }
article, .overlap > details { border-top:1px solid var(--pam-border-soft); margin-top:16px; padding-top:14px }
h3 + h3 { margin-top:14px }
.pair { margin:16px 0; font-size:.9rem }
.pair strong { color:var(--pam-text) }
.index-card { margin:12px 0; border:1px solid var(--pam-border-soft); border-radius:var(--pam-control-radius); padding:12px; font-size:.9rem }
.products { margin-top:14px }
.bar { width:100%; height:5px; background:var(--pam-inset); border-radius:5px; overflow:hidden }
.bar span { display:block; height:100%; background:var(--pam-accent); transform-origin:left }
summary { cursor:pointer; color:var(--pam-link); font-size:.9rem }
details + details, td details { margin-top:6px }
td summary, td p { font-size:.82rem }
table { width:100%; margin:10px 0 }
.xray-summary { display:grid; grid-template-columns:1.25fr 1fr; gap:10px; margin-bottom:12px }
.xray-box,.parts { min-width:0; background:var(--pam-inset); padding:12px; border-radius:var(--pam-control-radius); font-size:13px }
.xray-box h3,.holdings h3 { font-size:14px; font-weight:600 }
.xray-box .note,.xray-box summary,.xray-box .pair { font-size:12px; margin:5px 0 }
.concentration { display:block; font:600 24px var(--pam-numeric-font); margin:10px 0 }
.xray-box .bar { margin-bottom:6px; background:var(--pam-surface) }
.xray-box .index-card { border:none; padding:0; margin:6px 0 }
.holdings summary { display:grid; grid-template-columns:22px auto minmax(110px,1.3fr) 1fr 68px; gap:8px; align-items:center; padding:8px 0; color:var(--pam-ink); border-top:1px solid var(--pam-border-soft) }
.holdings summary:hover { background:var(--pam-inset) }
.holdings strong { text-align:right; font-weight:600 }
.parts p { margin:4px 0 }
.metadata { width:min(780px,92vw); max-height:80dvh; background:var(--pam-surface); color:var(--pam-ink); border:1px solid var(--pam-border-soft); border-radius:var(--pam-radius) }
.metadata::backdrop { background:rgb(10 20 40 / .35) }
.overlap table { min-width:0; table-layout:fixed; border-collapse:collapse }
.overlap :is(th,td,caption) { white-space:normal; text-align:left; padding:10px 4px; border-bottom:1px solid var(--pam-border-soft); vertical-align:top }
.overlap :is(th,td):last-child { text-align:right; width:5.5rem }

.metadata th:first-child { width:32% }
.metadata table { font-size:.85rem }
button { max-width:100%; margin:4px 0 }
@container (max-width: 560px) {
  .heading { gap:4px }
  .xray-summary { grid-template-columns:1fr }
  .holdings summary { grid-template-columns:16px auto 1fr auto; gap:4px; font-size:12px }
  .holdings .bar { grid-column:2/-1; grid-row:2 }
  .xray-box { padding:8px 10px }
  .pill { padding:3px 6px }
  .overlap table { font-size:.85rem }
  .metadata :is(table,tbody,tr,td) { display:block; width:auto }
  .metadata thead { display:none }
  .metadata tr { padding:8px 0; border-bottom:1px solid var(--pam-border-soft) }
  .metadata tr td, .metadata tr td:last-child { width:auto; border:0; padding:2px 0; text-align:left }
  .metadata td:first-child { font-weight:600 }
  .metadata td:last-child::before { content:'披露占比 ' }
}
</style>
