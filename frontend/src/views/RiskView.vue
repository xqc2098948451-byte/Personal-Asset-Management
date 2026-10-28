<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '../api/client'
import RiskSummary from '../features/read/RiskSummary.vue'
import FindingsTable from '../features/read/FindingsTable.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import RunContext from '../features/read/RunContext.vue'
import DataStatusBadge from '../components/DataStatusBadge.vue'
import { readEnvelope } from '../features/read/contracts'
import { reason, label } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import { currentData, readResolved } from '../features/risk/contracts'
import FindingsEvidence from '../features/risk/FindingsEvidence.vue'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const mode = ref<'current' | 'resolved'>('current'), requestedOffset = ref(0)
const current = useResource(async () => readEnvelope(await client.request('/api/v1/risk/'), 'risk-goal-read-v1', currentData))
const resolved = useResource(async () => mode.value === 'resolved'
  ? readResolved(await client.request(`/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=${requestedOffset.value}`), requestedOffset.value) : null)
const data = computed(() => current.value.value?.data)
const active = computed(() => mode.value === 'current' ? current : resolved)
const red = computed(() => data.value?.known_findings.filter(row => row.status === 'RED') ?? [])
const yellow = computed(() => data.value?.known_findings.filter(row => row.status === 'YELLOW') ?? [])
const green = computed(() => data.value?.known_findings.filter(row => row.status === 'GREEN') ?? [])
const notApplicable = computed(() => data.value?.not_applicable_rules.map(row => ({ ...row, status: row.status ?? 'NOT_APPLICABLE' })) ?? [])
async function select(next: 'current' | 'resolved') {
  if (mode.value === next) return
  mode.value = next
  if (next === 'resolved' && !resolved.value.value) await resolved.refresh()
}
async function page(offset: number) { requestedOffset.value = offset; await resolved.refresh() }
</script>
<template>
  <div class="read-page">
    <header class="page-actions">
      <button type="button" :disabled="active.busy.value" @click="active.refresh">重新读取</button></header>
    <div class="risk-modes" role="group" aria-label="风险事项范围"><button type="button" data-mode="current" :aria-pressed="mode === 'current'" @click="select('current')">当前事项</button>
      <button type="button" data-mode="resolved" :aria-pressed="mode === 'resolved'" @click="select('resolved')">已解除事项</button></div>
    <ResourceFeedback :busy="active.busy.value" :error="active.error.value" :has-value="!!active.value.value" :received-at="active.receivedAt.value" @retry="active.refresh" />
    <template v-if="mode === 'current' && current.value.value && data">
      <RunContext :context="current.value.value" />
      <details class="common-card collapsible-section"><summary><h2>投资风险与数据状态</h2></summary><RiskSummary :summary="data" :date="current.value.value.valuation_date" />
        <p class="read-note">总体结论：{{ reason(data.reason) }}。红色事项仅提示人工检查；信息事项独立展示。</p>
        <div class="metric-grid compact"><p data-count="RED">当前红色事项 <strong>{{ red.length }}</strong> 项</p><p data-count="YELLOW">当前黄色事项 <strong>{{ yellow.length }}</strong> 项</p><p data-count="INFO">信息事项 <strong>{{ data.info_items.length }}</strong> 项</p></div>
      </details>
      <details class="common-card collapsible-section"><summary><h2>当前红色事项</h2></summary><FindingsTable :rows="red" title="当前红色事项明细" /></details>
      <details class="common-card collapsible-section"><summary><h2>当前黄色事项</h2></summary><FindingsTable :rows="yellow" title="当前黄色事项明细" /></details>
      <details class="common-card collapsible-section"><summary><h2>信息事项</h2></summary><p class="read-note">信息事项提供独立解释，投资风险总状态沿用服务端结论。</p>
        <ul v-if="data.info_items.length"><li v-for="(item, index) in data.info_items" :key="`${item.item_id}:${index}`"><strong>{{ item.item_id === 'goal_path' ? '目标路径' : item.item_id }}</strong>：{{ reason(item.reason) }}
          <small>数据日期：{{ [...new Set(item.input_dates.map(row => row.as_of_date))].join('、') || '未提供' }}</small><details><summary>信息技术依据</summary>{{ item.item_id }} · {{ item.reason }}</details></li></ul><p v-else class="read-empty">信息事项：暂无记录。</p>
      </details>
      <details class="common-card collapsible-section"><summary><h2>未知与不可评估</h2></summary><p class="read-note">当前规则 {{ data.evaluation_coverage.total_current_rules }} 项；适用 {{ data.evaluation_coverage.applicable_rules }} 项；可评估 {{ data.evaluation_coverage.evaluable_applicable_rules }} 项；关键未知 {{ data.evaluation_coverage.critical_unknown_rules }} 项。</p>
        <FindingsTable :rows="data.unknown_rules" title="未知规则与缺失原因" /></details>
      <details class="common-card collapsible-section"><summary><h2>数据问题</h2></summary><div v-if="data.data_issues.length" class="table-scroll" tabindex="0" aria-label="数据问题明细"><table><caption>独立数据状态与规则可靠性</caption><thead><tr><th>数据状态</th><th>依赖 / 受影响规则</th><th>原因</th><th>对规则是否可靠</th><th>真实数据日期</th></tr></thead><tbody>
        <tr v-for="(issue, index) in data.data_issues" :key="index"><td><DataStatusBadge :status="issue.data_status" :as-of-date="issue.input_dates[0]?.as_of_date ?? null" /></td><td>{{ issue.dependency_id }}<small v-for="rule in issue.affected_rule_keys" :key="`${rule.rule_id}:${rule.scope}`">{{ label(rule.module) }} · {{ label(rule.scope) }} / {{ rule.rule_id }} · {{ rule.rule_version }}</small></td>
          <td>{{ reason(issue.reason) }}</td><td>{{ issue.reliable_for_rule ? '可靠' : '不可靠' }}</td><td>{{ [...new Set(issue.input_dates.map(row => row.as_of_date))].join('、') || '未提供' }}</td></tr>
      </tbody></table></div><p v-else class="read-empty">数据问题：暂无记录。</p></details>
      <section class="common-card"><h2>规则与输入依据</h2><FindingsEvidence :rows="[...data.known_findings, ...data.unknown_rules, ...notApplicable]" /><details><summary>区间内与不适用规则</summary><FindingsTable :rows="green" title="区间内规则" /><FindingsTable :rows="notApplicable" title="不适用规则与原因" /></details></section>
    </template>
    <section v-if="mode === 'resolved' && resolved.value.value" class="common-card"><h2>已解除事项</h2><p class="read-note">历史解除记录保留原策略与输入日期，独立于当前风险评估。</p>
      <article v-for="event in resolved.value.value.data.resolved_findings" :key="event.id" class="resolved-event"><h3>{{ label(event.resolution_reason) }}</h3>
        <dl class="fact-list"><dt>解除时间</dt><dd>{{ event.resolved_at }}</dd><dt>原策略 / 原批次</dt><dd>{{ event.previous_strategy_version_id }} / {{ event.previous_run_id }}</dd>
          <dt>新策略 / 新批次</dt><dd>{{ event.new_strategy_version_id }} / {{ event.new_run_id }}</dd><dt>新评估数据日期</dt><dd>{{ event.valuation_date }}</dd></dl>
        <details><summary>解除技术依据</summary><dl class="fact-list"><dt>解除原因标识</dt><dd>{{ event.resolution_reason }}</dd><dt>解除事件 / 新评估</dt><dd>{{ event.id }} / {{ event.new_assessment_id }}</dd></dl></details>
        <FindingsTable :rows="[event.finding]" title="原风险事项与数据日期" /><FindingsEvidence :rows="[event.finding]" /></article>
      <p v-if="!resolved.value.value.data.resolved_findings.length" class="read-empty">已解除事项：暂无记录。</p>
      <div class="read-pagination"><button type="button" aria-label="上一页已解除事项" :disabled="resolved.busy.value || resolved.value.value.pagination.offset === 0" @click="page(Math.max(0, resolved.value.value!.pagination.offset - 50))">上一页</button>
        <span>共 {{ resolved.value.value.pagination.count }} 项 · 当前偏移 {{ resolved.value.value.pagination.offset }}</span>
        <button type="button" aria-label="下一页已解除事项" :disabled="resolved.busy.value || resolved.value.value.pagination.offset + 50 >= resolved.value.value.pagination.count" @click="page(resolved.value.value!.pagination.offset + 50)">下一页</button></div>
    </section>
  </div>
</template>
<style scoped>
.risk-modes, .read-pagination { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.risk-modes [aria-pressed="true"] { background: var(--pam-accent-soft); color: var(--pam-link); border-color: var(--pam-accent-border); }
.resolved-event { padding: 14px 0; border-bottom: 1px solid var(--pam-border); }
small { display: block; overflow-wrap: anywhere; }
</style>
