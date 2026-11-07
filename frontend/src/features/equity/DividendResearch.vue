<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { useResource, type ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { sortPoolByFee, type FeeOrder } from './fee-sort'
import { decodeDividendResearch } from './dividend-research'
import { decodeDividendReturns, type DividendBenchmarkMode } from './dividend-returns'

const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => decodeDividendResearch(await client.request('/api/v1/equity/dividend-research/')))
const selectedGroup = ref('ALL'), selectedIndex = ref('ALL')
const feeOrder = ref<FeeOrder>('DEFAULT'), deviationOrder = ref<FeeOrder>('DEFAULT'), offset = ref(0), pageSize = 10
const returnKind = ref<'quarter' | 'year'>('quarter')
const benchmarkMode = ref<DividendBenchmarkMode>('TRACKED_TOTAL_RETURN')
const deviationLabel = computed(() => benchmarkMode.value === 'TRACKED_TOTAL_RETURN' ? '跟踪偏差' : '相对收益')
const returns = useResource(async () => {
  const mode = benchmarkMode.value, kind = returnKind.value
  return decodeDividendReturns(await client.request(`/api/v1/equity/dividend-returns/?kind=${kind}&mode=${mode}`), mode)
})
const selectedReturns = computed(() => returns.value.value?.benchmark_policy === benchmarkMode.value
  && returns.value.value.bounds.kind === (returnKind.value === 'quarter' ? 'QUARTERLY' : 'ANNUAL') ? returns.value.value : null)
const methods = computed(() => Object.fromEntries((page.value.value?.methods ?? []).map(m => [m.index_code, m])))
const returnByCode = computed(() => Object.fromEntries((selectedReturns.value?.rows ?? []).map(r => [r.share_code, r])))
const rows = computed(() => (page.value.value?.records ?? []).flatMap(parent => parent.shares.map(share => ({
  ...share, share_code: share.code, index_code: parent.index_code, parent_code: parent.parent_code,
  review_flag: parent.review_flag, eid_fund_id: parent.eid_fund_id,
}))))
const indexes = computed(() => (page.value.value?.methods ?? []).filter(method => selectedGroup.value === 'ALL'
  || method.rule_group === selectedGroup.value))
const filtered = computed(() => rows.value.filter(row => (selectedGroup.value === 'ALL'
  || methods.value[row.index_code]?.rule_group === selectedGroup.value)
  && (selectedIndex.value === 'ALL' || row.index_code === selectedIndex.value)))
const rates = computed(() => Object.fromEntries(filtered.value.map(row => [row.share_code, row.fee?.comprehensive_rate ?? null])))
const sorted = computed(() => {
  if (deviationOrder.value === 'DEFAULT') return sortPoolByFee(filtered.value, rates.value, feeOrder.value)
  return [...filtered.value].sort((left, right) => {
    const a = returnByCode.value[left.share_code]?.deviation_pp, b = returnByCode.value[right.share_code]?.deviation_pp
    if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1
    return (Number(a) - Number(b)) * (deviationOrder.value === 'ASC' ? 1 : -1)
  })
})
const visible = computed(() => sorted.value.slice(offset.value, offset.value + pageSize))
const groups = computed(() => [...new Set((page.value.value?.methods ?? []).map(m => m.rule_group))])
const missing = computed(() => (page.value.value?.records ?? []).filter(r => r.status === 'UNVERIFIED').length)
const noShares = computed(() => (page.value.value?.records ?? []).filter(r => r.shares.length === 0))
const navCount = computed(() => rows.value.filter(row => row.live_nav?.status === 'ACCEPTED').length)
const feeCount = computed(() => rows.value.filter(row => row.fee?.comprehensive_rate != null).length)
watch(selectedGroup, () => {
  if (!indexes.value.some(method => method.index_code === selectedIndex.value)) selectedIndex.value = 'ALL'
})
watch([selectedGroup, selectedIndex, feeOrder, deviationOrder, returnKind, benchmarkMode], () => { offset.value = 0 })
watch([returnKind, benchmarkMode], () => returns.refresh())
watch(sorted, members => { if (offset.value >= members.length) offset.value = 0 })
useAutoRefresh(() => Promise.all([page.refresh(), returns.refresh()]), () => page.busy.value || returns.busy.value)
function toggleFeeSort() { feeOrder.value = feeOrder.value === 'ASC' ? 'DESC' : 'ASC'; deviationOrder.value = 'DEFAULT' }
function toggleDeviationSort() { deviationOrder.value = deviationOrder.value === 'ASC' ? 'DESC' : 'ASC'; feeOrder.value = 'DEFAULT' }
function rateText(value: string | null | undefined) { return value == null ? '未核验' : `${Number(value).toFixed(2)}%` }
function deviationText(value: string | null | undefined) {
  return value == null ? '待核验' : `${Number(value) >= 0 ? '+' : ''}${Number(value).toFixed(2)} 个百分点`
}
function reasonText(reason: string | null | undefined) {
  const labels: Record<string, string> = {
    LATEST_SUMMARY_CHECK_FAILED: '较新概要核验失败，当前费率待确认',
    OFFICIAL_REPORT_NOT_COLLECTED: '官方收益报告待采集', FULL_PERIOD_RETURN_MISSING: '报告缺少完整期间收益',
    AMBIGUOUS_REPORT_TABLE: '报告收益表存在歧义', BENCHMARK_HISTORY_NOT_COLLECTED: '全收益指数历史端点待采集',
    BENCHMARK_MAPPING_NOT_VERIFIED: '跟踪指数的全收益映射待核验', BENCHMARK_MAPPING_UNAVAILABLE: '暂无已核验全收益映射',
    BENCHMARK_ENDPOINT_MISSING: '全收益指数历史端点缺失', BENCHMARK_BASE_MISSING: '全收益指数基期端点缺失',
    BENCHMARK_END_MISSING: '全收益指数期末端点缺失', PROFILE_NOT_COLLECTED: '官方产品资料待采集',
    TOTAL_RETURN_HISTORY_NOT_COLLECTED: '全收益指数历史端点待采集',
    TOTAL_RETURN_MAPPING_UNVERIFIED: '跟踪指数的全收益映射待核验',
    BENCHMARK_CURRENCY_PENDING: '全收益指数的人民币币种待核验',
    BENCHMARK_HISTORY_PENDING: '全收益指数历史数据待核验', BENCHMARK_IDENTITY_PENDING: '全收益指数身份待核验',
    EID_COMPREHENSIVE_NOT_DISCLOSED: '概要未披露基金运作综合费率',
    EID_COMPREHENSIVE_VALUE_AMBIGUOUS: '概要综合费率存在歧义，待核验',
    EID_COMPREHENSIVE_NOT_MEASURED: '概要暂未测算基金运作综合费率',
  }
  return reason ? labels[reason] ?? '官方资料尚待核验，请查阅披露依据' : '官方收益与全收益指数数据待采集'
}
</script>
<template>
  <section class="common-card">
    <h2>A 股红利指数候选</h2>
    <p class="read-note">按已确认的 5 个编制规则组和跟踪指数筛选。产品资料、费率和每日净值只读取已入库的官方数据；名称未采集时显示身份提示。收益比较采用完整季度或自然年，基金报告净值增长率减同期人民币全收益指数收益率。可见且联网时每 60 秒自动刷新。</p>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!page.value.value"
      :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="page.value.value">
      <p>固定范围 {{ page.value.value.candidate_leads }} 条产品线索；{{ rows.length }} 个场外人民币份额，{{ navCount }} 个有已接受净值、{{ feeCount }} 个有综合费率。{{ missing ? `${missing} 条详情待核验。` : '' }}最近资料检查：{{ page.value.value.observed_on ?? '尚未采集' }}。</p>
      <p v-if="noShares.length" class="read-note">尚无可核验份额的主代码：<span v-for="(lead, index) in noShares" :key="lead.parent_code">{{ index ? '、' : '' }}<a :href="`http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=${lead.eid_fund_id}`" target="_blank" rel="noopener noreferrer">{{ lead.parent_code }} {{ lead.fund_name ?? '名称待核' }}</a></span>。</p>
      <div class="read-actions" role="group" aria-label="红利编制规则筛选">
        <label>编制规则组 <select v-model="selectedGroup" aria-label="红利编制规则组">
          <option value="ALL">全部保留组</option>
          <option v-for="group in groups" :key="group" :value="group">{{ group }}</option>
        </select></label>
        <label>跟踪指数 <select v-model="selectedIndex" aria-label="红利跟踪指数">
          <option value="ALL">全部跟踪指数</option>
          <option v-for="index in indexes" :key="index.index_code" :value="index.index_code">{{ index.index_code }} {{ index.index_name }}</option>
        </select></label>
        <label>收益期间 <select v-model="returnKind" aria-label="红利收益期间">
          <option value="quarter">最近完整季度</option><option value="year">最近完整年度</option>
        </select></label>
        <label>比较基准 <select v-model="benchmarkMode" aria-label="红利比较基准">
          <option value="TRACKED_TOTAL_RETURN">跟踪偏差 · 各自跟踪指数全收益</option>
          <option value="COMMON_TOTAL_RETURN">相对收益 · 中证红利全收益 H00922</option>
        </select></label>
        <span role="status">{{ filtered.length }} 个份额</span>
      </div>
      <ResourceFeedback :busy="returns.busy.value" :error="returns.error.value" :has-value="!!selectedReturns"
        :received-at="selectedReturns ? returns.receivedAt.value : null" @retry="returns.refresh" />
      <p v-if="selectedReturns" class="read-note">收益期间：{{ selectedReturns.period }}（{{ selectedReturns.bounds.start }} 至 {{ selectedReturns.bounds.end }}），基期日 {{ selectedReturns.bounds.base }}。{{ deviationLabel }}以百分点显示；非交易日采用不晚于端点的最近官方值，最多回溯 14 日。缺失数据保留待核验。</p>
      <div v-if="visible.length" class="table-scroll" tabindex="0" aria-label="A股红利指数场外份额">
        <table class="pool-table"><thead><tr>
          <th>份额代码 / 名称</th><th>跟踪指数 / 编制规则</th><th>单位净值 / 日期</th>
          <th class="numeric">基金报告收益</th><th class="numeric">{{ benchmarkMode === 'TRACKED_TOTAL_RETURN' ? '跟踪指数全收益' : '中证红利全收益 H00922' }}</th>
          <th class="numeric" :aria-sort="deviationOrder === 'ASC' ? 'ascending' : deviationOrder === 'DESC' ? 'descending' : 'none'">
            <button type="button" class="pool-fee-sort" :aria-label="`按${deviationLabel}${deviationOrder === 'ASC' ? '降序' : '升序'}排序`" @click="toggleDeviationSort">
              {{ deviationLabel }}<span aria-hidden="true">{{ deviationOrder === 'ASC' ? '↑' : deviationOrder === 'DESC' ? '↓' : '↕' }}</span>
            </button>
          </th>
          <th class="numeric" :aria-sort="feeOrder === 'ASC' ? 'ascending' : feeOrder === 'DESC' ? 'descending' : 'none'">
            <button type="button" class="pool-fee-sort" :aria-label="`按基金运作综合费率${feeOrder === 'ASC' ? '降序' : '升序'}排序`" @click="toggleFeeSort">
              基金运作综合费率<span aria-hidden="true">{{ feeOrder === 'ASC' ? '↑' : feeOrder === 'DESC' ? '↓' : '↕' }}</span>
            </button>
          </th><th>披露依据</th>
        </tr></thead><tbody>
          <tr v-for="row in visible" :key="row.share_code">
            <th scope="row"><a :href="`http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=${row.eid_fund_id}`" target="_blank" rel="noopener noreferrer">{{ row.share_code }}</a><small class="fund-name">{{ row.share_name }}</small><small v-if="row.profile_status === 'MISSING'">身份提示 · 官方资料待采集</small></th>
            <td>{{ row.index_code }} {{ methods[row.index_code]?.index_name }}<small>{{ methods[row.index_code]?.rule_group }}</small></td>
            <td>{{ row.live_nav?.status === 'ACCEPTED' ? row.live_nav.unit_nav : '暂无已接受净值' }}
              <small>{{ row.live_nav?.as_of_date ?? '暂无净值日期' }}</small>
              <small v-if="row.live_nav?.status === 'CONFLICT'">净值证据冲突</small><small v-else-if="row.live_nav?.status === 'UNVERIFIED'">净值证据待核验</small></td>
            <td class="numeric">{{ rateText(returnByCode[row.share_code]?.nav_return_pct) }}</td>
            <td class="numeric">{{ rateText(returnByCode[row.share_code]?.benchmark_return_pct) }}
              <small v-if="returnByCode[row.share_code]?.benchmark_code">{{ returnByCode[row.share_code]?.benchmark_code }} {{ returnByCode[row.share_code]?.benchmark_name }}</small>
              <small v-if="returnByCode[row.share_code]?.benchmark_base_date">实际端点 {{ returnByCode[row.share_code]?.benchmark_base_date }} 至 {{ returnByCode[row.share_code]?.benchmark_end_date ?? '待采集' }}</small></td>
            <td class="numeric">{{ deviationText(returnByCode[row.share_code]?.deviation_pp) }}
              <small v-if="!returnByCode[row.share_code] || returnByCode[row.share_code]?.status === 'PENDING'">{{ reasonText(returnByCode[row.share_code]?.reason) }}</small>
              <small v-if="returnByCode[row.share_code]?.publication_date">报告发布 {{ returnByCode[row.share_code]?.publication_date }}</small></td>
            <td class="numeric">{{ rateText(row.fee?.comprehensive_rate) }}<small>{{ row.fee?.publication_date ?? '概要待采集' }}</small>
              <small v-if="row.fee?.reason">{{ reasonText(row.fee.reason) }}</small>
              <details v-if="row.fee" class="fee-details"><summary>费率明细与原文</summary>
                <dl class="fee-components">
                  <dt>管理费</dt><dd>{{ rateText(row.fee.management_fee) }}</dd>
                  <dt>托管费</dt><dd>{{ rateText(row.fee.custody_fee) }}</dd>
                  <dt>销售服务费</dt><dd>{{ rateText(row.fee.sales_service_fee) }}</dd>
                </dl>
                <template v-if="row.fee.legal_fee_excerpt">
                  <p>申购与赎回等费率条款（原文）</p><pre class="fee-excerpt">{{ row.fee.legal_fee_excerpt }}</pre>
                </template>
                <small v-else>概要未提供可展示的费率条款原文</small>
              </details></td>
            <td><a v-if="methods[row.index_code]" :href="methods[row.index_code]!.methodology_url" target="_blank" rel="noopener noreferrer">指数编制方案</a>
              <small><a v-if="row.fee" :href="row.fee.document_url" target="_blank" rel="noopener noreferrer">基金产品资料概要</a><span v-else>概要待核验</span></small>
              <small><a v-if="returnByCode[row.share_code]?.source_url" :href="returnByCode[row.share_code]?.source_url ?? undefined" target="_blank" rel="noopener noreferrer">收益报告</a></small>
              <small><a v-if="returnByCode[row.share_code]?.benchmark_source_url" :href="returnByCode[row.share_code]?.benchmark_source_url ?? undefined" target="_blank" rel="noopener noreferrer">全收益指数来源</a></small>
              <details v-if="returnByCode[row.share_code]?.report_benchmark_return_pct != null"><summary>原报告基准（仅供查阅）</summary>
                <small>原报告③ {{ rateText(returnByCode[row.share_code]?.report_benchmark_return_pct) }}，①−③ {{ deviationText(returnByCode[row.share_code]?.report_deviation_pp) }}。报告可能采用指数与现金的混合基准，与当前全收益基准口径不同。</small>
              </details></td>
          </tr>
        </tbody></table>
      </div>
      <p v-else class="read-empty">当前筛选下暂无已核验份额。</p>
      <div v-if="sorted.length > pageSize" class="read-actions" aria-label="红利候选分页">
        <button type="button" :disabled="offset === 0" @click="offset -= pageSize">上一页</button>
        <span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ sorted.length }} 个份额</span>
        <button type="button" :disabled="offset + pageSize >= sorted.length" @click="offset += pageSize">下一页</button>
      </div>
    </template>
  </section>
</template>
<style scoped>
.pool-fee-sort { display: inline-flex; align-items: center; gap: 8px; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; cursor: pointer; }
.pool-fee-sort:hover { color: var(--pam-accent); }
.fee-details { margin-top: 6px; text-align: left; }
.fee-components { display: grid; grid-template-columns: auto auto; gap: 4px 12px; margin: 8px 0; }
.fee-components dd { margin: 0; text-align: right; }
.fee-excerpt { max-width: 32rem; max-height: 18rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; }
</style>
