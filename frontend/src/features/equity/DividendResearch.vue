<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { useResource, type ReadTransport } from '../read/resource'
import { sortPoolByFee, type FeeOrder } from './fee-sort'
import { decodeDividendResearch } from './dividend-research'
import { decodeDividendReturns } from './dividend-returns'

const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => decodeDividendResearch(await client.request('/api/v1/equity/dividend-research/')))
const selectedGroup = ref('ALL'), feeOrder = ref<FeeOrder>('DEFAULT'), offset = ref(0), pageSize = 10
const returnKind = ref<'quarter' | 'year'>('quarter')
const returns = useResource(async () => decodeDividendReturns(await client.request(
  `/api/v1/equity/dividend-returns/?kind=${returnKind.value}`)))
const methods = computed(() => Object.fromEntries((page.value.value?.methods ?? []).map(m => [m.index_code, m])))
const returnByCode = computed(() => Object.fromEntries((returns.value.value?.rows ?? []).map(r => [r.share_code, r])))
const rows = computed(() => (page.value.value?.records ?? []).flatMap(parent => parent.shares.map(share => ({
  ...share, share_code: share.code, index_code: parent.index_code, parent_code: parent.parent_code,
  review_flag: parent.review_flag, eid_fund_id: parent.eid_fund_id,
}))))
const filtered = computed(() => rows.value.filter(row => selectedGroup.value === 'ALL'
  || methods.value[row.index_code]?.rule_group === selectedGroup.value))
const rates = computed(() => Object.fromEntries(filtered.value.map(row => [row.share_code, row.fee?.comprehensive_rate ?? null])))
const sorted = computed(() => sortPoolByFee(filtered.value, rates.value, feeOrder.value))
const visible = computed(() => sorted.value.slice(offset.value, offset.value + pageSize))
const groups = computed(() => [...new Set((page.value.value?.methods ?? []).map(m => m.rule_group))])
const missing = computed(() => (page.value.value?.records ?? []).filter(r => r.status === 'UNVERIFIED').length)
const noShares = computed(() => (page.value.value?.records ?? []).filter(r => r.shares.length === 0))
const navCount = computed(() => rows.value.filter(row => row.live_nav?.status === 'ACCEPTED').length)
const feeCount = computed(() => rows.value.filter(row => row.fee?.comprehensive_rate != null).length)
watch([selectedGroup, feeOrder], () => { offset.value = 0 })
watch(returnKind, () => returns.refresh())
watch(sorted, members => { if (offset.value >= members.length) offset.value = 0 })
function toggleFeeSort() { feeOrder.value = feeOrder.value === 'ASC' ? 'DESC' : 'ASC' }
function rateText(value: string | null | undefined) { return value == null ? '未核验' : `${Number(value).toFixed(2)}%` }
</script>
<template>
  <section class="common-card">
    <h2>A 股红利指数候选</h2>
    <p class="read-note">按已确认的 5 个编制规则组筛选。产品身份与费率来自 {{ page.value.value?.observed_on ?? '待读取' }} 采集快照；已接受的每日净值可进入持仓估值。季度和年度偏差采用同一份官方报告的基金收益率①减业绩比较基准收益率③。</p>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!page.value.value"
      :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="page.value.value">
      <p>已采集 {{ page.value.value.collected_leads }} / {{ page.value.value.candidate_leads }} 条产品线索；{{ rows.length }} 个场外份额，{{ navCount }} 个有已接受净值、{{ feeCount }} 个有综合费率。{{ missing ? `${missing} 条详情待核验。` : '' }}</p>
      <p v-if="noShares.length" class="read-note">尚无可核验份额的主代码：<span v-for="(lead, index) in noShares" :key="lead.parent_code">{{ index ? '、' : '' }}<a :href="`http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=${lead.eid_fund_id}`" target="_blank" rel="noopener noreferrer">{{ lead.parent_code }} {{ lead.fund_name ?? '名称待核' }}</a></span>。</p>
      <div class="read-actions" role="group" aria-label="红利编制规则筛选">
        <label>编制规则组 <select v-model="selectedGroup" aria-label="红利编制规则组">
          <option value="ALL">全部保留组</option>
          <option v-for="group in groups" :key="group" :value="group">{{ group }}</option>
        </select></label>
        <label>收益期间 <select v-model="returnKind" aria-label="红利收益期间">
          <option value="quarter">最近完整季度</option><option value="year">最近完整年度</option>
        </select></label>
        <span role="status">{{ filtered.length }} 个份额</span>
      </div>
      <p v-if="returns.busy.value" class="read-note">正在读取官方报告收益。</p>
      <p v-else-if="returns.error.value" class="read-note">{{ returns.error.value }}</p>
      <p v-else-if="returns.value.value" class="read-note">收益期间：{{ returns.value.value.period }}。缺少官方报告或完整期间数据的份额不计算偏差。</p>
      <div v-if="visible.length" class="table-scroll" tabindex="0" aria-label="A股红利指数场外份额">
        <table class="pool-table"><thead><tr>
          <th>份额代码 / 名称</th><th>跟踪指数 / 编制规则</th><th>单位净值 / 日期</th>
          <th class="numeric">基金收益①</th><th class="numeric">官方基准③</th><th class="numeric">偏差</th>
          <th class="numeric" :aria-sort="feeOrder === 'ASC' ? 'ascending' : feeOrder === 'DESC' ? 'descending' : 'none'">
            <button type="button" class="pool-fee-sort" :aria-label="`按基金运作综合费率${feeOrder === 'ASC' ? '降序' : '升序'}排序`" @click="toggleFeeSort">
              基金运作综合费率<span aria-hidden="true">{{ feeOrder === 'ASC' ? '↑' : feeOrder === 'DESC' ? '↓' : '↕' }}</span>
            </button>
          </th><th>披露依据</th>
        </tr></thead><tbody>
          <tr v-for="row in visible" :key="row.share_code">
            <th scope="row"><a :href="`http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=${row.eid_fund_id}`" target="_blank" rel="noopener noreferrer">{{ row.share_code }}</a><small class="fund-name">{{ row.share_name }}</small><small v-if="row.review_flag">产品状态待核</small></th>
            <td>{{ row.index_code }} {{ methods[row.index_code]?.index_name }}<small>{{ methods[row.index_code]?.rule_group }}</small></td>
            <td>{{ row.live_nav?.status === 'ACCEPTED' ? row.live_nav.unit_nav : '暂无已接受净值' }}
              <small>{{ row.live_nav?.as_of_date ?? (row.nav?.as_of_date ? `研究快照 ${row.nav.as_of_date}` : '暂无净值日期') }}</small></td>
            <td class="numeric">{{ returnByCode[row.share_code]?.nav_return_pct == null ? '待核验' : `${Number(returnByCode[row.share_code]!.nav_return_pct).toFixed(2)}%` }}</td>
            <td class="numeric">{{ returnByCode[row.share_code]?.benchmark_return_pct == null ? '待核验' : `${Number(returnByCode[row.share_code]!.benchmark_return_pct).toFixed(2)}%` }}</td>
            <td class="numeric">{{ returnByCode[row.share_code]?.deviation_pp == null ? '待核验' : `${Number(returnByCode[row.share_code]!.deviation_pp) >= 0 ? '+' : ''}${Number(returnByCode[row.share_code]!.deviation_pp).toFixed(2)} 个百分点` }}
              <small v-if="returnByCode[row.share_code]?.publication_date">报告发布 {{ returnByCode[row.share_code]?.publication_date }}</small></td>
            <td class="numeric">{{ rateText(row.fee?.comprehensive_rate) }}<small>{{ row.fee?.publication_date ?? '概要未核验' }}</small></td>
            <td><a v-if="methods[row.index_code]" :href="methods[row.index_code]!.methodology_url" target="_blank" rel="noopener noreferrer">指数编制方案</a>
              <small><a v-if="row.fee" :href="row.fee.document_url" target="_blank" rel="noopener noreferrer">基金产品资料概要</a><span v-else>概要待核验</span></small>
              <small><a v-if="returnByCode[row.share_code]?.source_url" :href="returnByCode[row.share_code]?.source_url ?? undefined" target="_blank" rel="noopener noreferrer">收益报告</a></small></td>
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
</style>
