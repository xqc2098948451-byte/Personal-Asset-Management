<script setup lang="ts">
import { computed } from 'vue'
import DataStatusBadge from '../../components/DataStatusBadge.vue'
import InvestmentRiskBadge from '../../components/InvestmentRiskBadge.vue'
import FindingsTable from '../read/FindingsTable.vue'
import { amount, explain, label, reason } from '../read/format'
import type { Snapshot } from './contracts'
import { metricTitles, accountAmount, accountText } from './presentation'
const props = defineProps<{ snapshot: Snapshot }>()
const metrics = computed(() => {
  const saved = props.snapshot.publication?.metrics ?? []
  return [...Object.keys(metricTitles), ...saved.map(row => row.metric_key).filter(key => !(key in metricTitles))].map(key => ({ key, title: metricTitles[key] ?? key, metric: saved.find(row => row.metric_key === key) }))
})
const risk = computed(() => props.snapshot.publication?.risk_assessment)
const rebalance = computed(() => props.snapshot.publication?.rebalance_assessment)
</script>
<template>
  <article class="history-snapshot bento-card">
    <h3>{{ snapshot.period }} · 冻结月度事实</h3>
    <p class="read-note">历史数据日期 {{ snapshot.publication?.valuation_date ?? '未提供' }} · 月末 {{ snapshot.period_end }} · 捕获时间 {{ snapshot.captured_at }}</p>
    <div class="history-status"><InvestmentRiskBadge :status="snapshot.investment_risk_status" /><DataStatusBadge :status="snapshot.data_status" :as-of-date="snapshot.publication?.valuation_date ?? snapshot.period_end" /></div>
    <p>当时覆盖：{{ snapshot.coverage_status === 'COMPLETE' ? '完整' : '部分覆盖' }}。{{ snapshot.missing_reasons.map(reason).join('；') }}</p>
    <dl class="fact-list"><dt>历史策略版本</dt><dd>{{ snapshot.strategy?.id ?? '历史策略未绑定' }}</dd><dt>历史策略生效 / 激活</dt><dd>{{ snapshot.strategy?.effective_at ?? '未提供' }} / {{ snapshot.strategy?.activated_at ?? '未提供' }}</dd><dt>策略内容哈希</dt><dd>{{ snapshot.strategy?.content_hash ?? '未提供' }}</dd><dt>当时估值批次</dt><dd>{{ snapshot.publication?.run_id ?? '历史估值不可用' }}</dd></dl>
    <h4>总资产、四类配置与权益内部比例</h4><p class="read-note">四类比例、债券 YTM / 久期 / DV01、黄金、三类现金及长期目标均沿用历史保存值。应急现金与战略投资资产分母按当时策略保存；资产变化不等于精确投资收益。</p>
    <div class="table-scroll" tabindex="0" :aria-label="`${snapshot.period} 历史金融指标`"><table><caption>历史金融字段与评估依据</caption><thead><tr><th>字段</th><th>保存值 / 单位</th><th>评估与缺失说明</th><th>真实数据日期</th></tr></thead><tbody>
      <tr v-for="row in metrics" :key="row.key"><th scope="row">{{ row.title }}</th><td>{{ row.metric?.state === 'EVALUATED' ? amount(row.metric.value, row.metric.unit) : '无法可靠评估' }}</td><td>{{ row.metric ? row.metric.state === 'NOT_EVALUATED' ? reason(row.metric.not_evaluated_reason) : '历史已评估' : '历史未保存该指标' }}<small>{{ row.key }}</small></td><td>{{ row.metric?.as_of_date ?? '未提供' }}<small v-for="(input, index) in row.metric?.input_dates ?? []" :key="index">{{ input.as_of_date }} · {{ input.reference.entity_type }} / {{ input.reference.id }}</small></td></tr>
    </tbody></table></div>
    <details><summary>金融指标来源与计算版本</summary><ul><li v-for="row in snapshot.publication?.metrics ?? []" :key="row.metric_key">{{ metricTitles[row.metric_key] ?? row.metric_key }}：{{ row.calculator_version }}<small>输入哈希 {{ row.input_hash }}</small><small v-for="source in row.provenance" :key="`${source.entity_type}:${source.id}`">{{ source.entity_type }} / {{ source.id }} / 版本 {{ source.version ?? '未提供' }}</small></li></ul></details>
    <details open><summary>历史账户事实与更正来源</summary><p class="read-note">标量更正只改变明确引用的账户事实。原估值结果未重算；账户修订来源与其原值来源分别保留。</p>
      <div v-if="snapshot.accounts.length" class="table-scroll" tabindex="0" aria-label="历史账户事实"><table><thead><tr><th>模块 / 原修订</th><th>账户事实</th><th>日期 / 确认来源</th></tr></thead><tbody>
        <tr v-for="account in snapshot.accounts" :key="`${account.reference.entity_type}:${account.reference.id}`"><th scope="row">{{ label(account.module) }}<small>{{ account.reference.entity_type }} / {{ account.reference.id }}</small></th><td><span v-for="field in ['amount_minor', 'units_scaled', 'total_cost_minor', 'face_amount_minor']" :key="field">{{ accountAmount(account.data, field) }}</span><small>计划用途：{{ accountText(account.data, 'intended_asset_class') }}</small></td><td>{{ accountText(account.data, 'as_of_date') }}<small>确认 {{ account.confirmed_at }}</small><small>证据引用 {{ accountText(account.data, 'evidence_reference') }}</small><small>来源引用 {{ accountText(account.data, 'source_reference') }}</small></td></tr>
      </tbody></table></div><p v-else class="read-empty">未保存历史账户事实。</p>
      <ul><li v-for="confirmation in snapshot.confirmations" :key="confirmation.id">{{ label(confirmation.module) }} · {{ confirmation.source_kind === 'USER_MANUAL' ? '用户人工确认' : confirmation.source_kind }} · 业务日期 {{ confirmation.as_of_date }} · 确认 {{ confirmation.confirmed_at }}<small>{{ confirmation.id }}</small></li></ul>
    </details>
    <details v-if="risk" open><summary>当时风险、未知事项与评估覆盖</summary><p>适用 {{ risk.coverage.applicable_rules }} 项；可评估 {{ risk.coverage.evaluable_applicable_rules }} 项；关键未知 {{ risk.coverage.critical_unknown_rules }} 项。已知最严重风险 {{ label(risk.worst_known_risk) }}。</p><FindingsTable :rows="risk.known_findings" title="历史已知风险" /><FindingsTable :rows="risk.unknown_rules" title="历史未知与不可评估" /><FindingsTable :rows="risk.not_applicable_rules" title="历史不适用规则" /></details>
    <p v-else class="read-notice">历史风险详细评估不可用；保留已保存的历史风险与数据状态。</p>
    <details><summary>历史再平衡与长期目标口径</summary><p>长期目标路径与规划假设：当前历史合同未保存完整路径和假设字段，无法展示；不会读取当前策略补齐。</p>
      <template v-if="rebalance"><p>{{ rebalance.assessment_only ? '只作评估' : '评估口径未确认' }} · {{ rebalance.cashflows_received ? '已纳入现金流' : '尚未纳入现金流' }} · 历史策略 {{ rebalance.strategy_version_id }}</p><p>资金顺序：{{ rebalance.funding_order.map(label).join(' → ') }}</p>
        <div class="table-scroll" tabindex="0" aria-label="历史配置偏离"><table><caption>历史配置偏离</caption><thead><tr><th>范围</th><th>当时值 / 目标区间</th><th>状态 / 原因</th></tr></thead><tbody><tr v-for="row in rebalance.deviations" :key="row.scope"><th scope="row">{{ label(row.scope) }}</th><td>{{ amount(row.current, 'fraction') }} / {{ amount(row.target.lower, 'fraction') }} ～ {{ amount(row.target.upper, 'fraction') }}<small>偏离 {{ amount(row.deviation, 'fraction') }} · 容忍带 {{ amount(row.target.lower_tolerance, 'fraction') }} / {{ amount(row.target.upper_tolerance, 'fraction') }}</small></td><td>{{ row.status === null ? '不适用' : label(row.status) }}<small>{{ reason(row.reason) }}</small></td></tr></tbody></table></div>
        <ul v-if="rebalance.execution_constraints.length"><li v-for="(row, index) in rebalance.execution_constraints" :key="index">{{ row.code }} · {{ label(row.state) }} · {{ row.limit_text ?? '未提供限额' }} {{ row.limit_unit ?? '' }} · {{ row.channel ?? '渠道未提供' }}<small>{{ reason(row.reason) }} · 来源 {{ row.identity ?? '未提供' }}</small></li></ul><p v-else>当时未保存执行约束事项。</p><p>主要风险引用：{{ rebalance.major_risks.length ? rebalance.major_risks.map(row => explain(row)).join('、') : '当时无已知红黄风险引用' }}</p>
      </template><p v-else>历史未保存再平衡评估。</p></details>
  </article>
</template>
<style scoped>
.history-snapshot { margin-block: 10px; padding: clamp(10px, 2vw, 16px); background: var(--pam-glass-inset); box-shadow: var(--pam-glass-rim); }
h3 { margin-top: 0; }
.history-status { display: flex; gap: 8px 16px; flex-wrap: wrap; padding-block: 10px; border-block: 1px solid var(--pam-border-soft); }
small, td span { display: block; overflow-wrap: anywhere; }
dd, li { overflow-wrap: anywhere; }
h4 { margin-bottom: 8px; color: var(--pam-ink); }
summary { color: var(--pam-link); font-weight: 600; }
@media (max-width: 650px) { .history-snapshot :is(th, td) { overflow-wrap: anywhere; } }
</style>
