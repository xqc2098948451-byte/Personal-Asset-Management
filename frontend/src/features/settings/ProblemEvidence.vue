<script setup lang="ts">
import { computed } from 'vue'
import type { Health } from './contracts'
import type { MonitorProblem } from './problem-first'
import OperationalState from './OperationalState.vue'
import PolicyFacts from './PolicyFacts.vue'
import { yes, kind, present, when, operationalReason } from './format'
const props = defineProps<{ h: Health; problem: MonitorProblem }>()
const run = computed(() => props.h.retention_maintenance.last_run)
const source = computed(() => props.h.collectors.sources.find(item => props.problem.id === 'source:' + (item.collection_source_id ?? item.identifier)))
const unresolvedItems = computed(() => source.value?.items?.filter(item => item.status !== 'HEALTHY') ?? [])
const countFields = [{ key: 'candidates', name: '候选记录', unit: '条' }, { key: 'deleted_observations', name: '已提交删除观测', unit: '条' },
  { key: 'pruned_bodies', name: '已提交清理原文', unit: '份' }, { key: 'pruned_bytes', name: '已提交清理原文大小', unit: '字节' },
  { key: 'protected', name: '受保护记录', unit: '条' }, { key: 'skipped', name: '跳过记录', unit: '条' }] as const
</script>
<template>
  <template v-if="problem.root === 'retention'">
        <h3>数据留存运行</h3><OperationalState :status="h.retention_maintenance.status" :reason="h.retention_maintenance.reason" /><p class="read-note">以下仅显示运行已实际提交的计数；未提供的计数保留未知。</p>
        <dl class="fact-list evidence-facts"><template v-for="field in countFields" :key="field.key"><dt>{{ field.name }}</dt><dd :data-retention-count="field.key">{{ present(h.retention_maintenance.counts[field.key], field.unit) }}</dd></template></dl>
        <template v-if="run"><h4>最近运行及冻结策略</h4><OperationalState :status="run.status" :reason="run.error_category" /><dl class="fact-list evidence-facts"><dt>运行标识 / 计划槽位</dt><dd>{{ run.run_id }} / {{ when(run.scheduled_slot) }}</dd><dt>实际开始 / 完成时间</dt><dd>{{ when(run.started_at) }} / {{ when(run.finished_at) }}</dd><dt>冻结策略标识 / 版本</dt><dd>{{ present(run.policy_id) }} / {{ present(run.policy_version) }}</dd><dt>冻结运行起点</dt><dd>{{ when(run.run_started_at) }}</dd><dt>失败原因</dt><dd>{{ run.failure_reason ? operationalReason(run.failure_reason) : '无失败原因记录' }}</dd><dt>运行启用证据</dt><dd>{{ yes(run.enabled) }}</dd></dl>
          <h4>冻结截止日期</h4><dl v-if="run.cutoffs && Object.keys(run.cutoffs).length" class="fact-list evidence-facts"><template v-for="(date, category) in run.cutoffs" :key="category"><dt>{{ kind(category) }}</dt><dd>{{ date }}</dd></template></dl><p v-else>截止日期未提供。</p>
          <h4>检查点</h4><dl class="fact-list evidence-facts"><dt>阶段 / 待处理原文</dt><dd>{{ run.checkpoint_summary.phase === 'observation' ? '观测' : run.checkpoint_summary.phase === 'body' ? '原文' : run.checkpoint_summary.phase === 'complete' ? '完成' : '未提供' }} / {{ yes(run.checkpoint_summary.pending_body) }}</dd><dt>检查点原因</dt><dd>{{ operationalReason(run.checkpoint_summary.reason) }}</dd></dl>
          <h4>受保护与跳过原因</h4><dl v-if="run.protected_skipped_reasons && Object.keys(run.protected_skipped_reasons).length" class="fact-list evidence-facts"><template v-for="(count, code) in run.protected_skipped_reasons" :key="code"><dt>{{ operationalReason(code) }}</dt><dd>{{ present(count, '条') }}<details><summary>技术原因</summary>{{ code }}</details></dd></template></dl><p v-else>原因计数未提供。</p></template><p v-else class="read-empty">尚无留存运行记录；实际删除和检查点均未知。</p>
  </template>
  <PolicyFacts v-if="['retention', 'retention-policy'].includes(problem.root)" :policy="h.retention_maintenance.current_policy"
    :title="problem.root === 'retention' ? '健康读取时的当前留存策略' : '当前留存策略'" />
  <template v-if="source">
          <dl v-if="source.collection_source_id === 'EID_PRODUCT_SUMMARIES'" class="fact-list evidence-facts"><dt>最近检查时间</dt><dd>{{ when(source.checked_at) }}</dd><dt>最近原文抓取时间</dt><dd>{{ when(source.captured_at) }}</dd></dl>
          <details v-if="unresolvedItems.length"><summary>官方资料待核对事项（{{ unresolvedItems.length }}）</summary>
            <div class="table-scroll" tabindex="0" aria-label="官方资料待核对记录"><table><thead><tr><th>基金份额</th><th>核实状态</th><th>公告日期</th><th>原文抓取时间</th><th>自动检查时间</th><th>资料核对日期</th></tr></thead><tbody>
              <tr v-for="item in unresolvedItems" :key="item.code"><th scope="row">{{ item.code }}</th><td><OperationalState :status="item.status" :reason="item.reason" /><small v-for="issue in item.issues?.filter(issue => issue !== item.reason)" :key="issue">{{ operationalReason(issue) }}</small></td><td>{{ present(item.publication_date) }}</td><td>{{ when(item.captured_at) }}</td><td>{{ when(item.checked_at) }}</td><td>{{ present(item.verified_on) }}</td></tr>
            </tbody></table></div>
          </details>
  </template>
  <dl v-if="problem.root === 'scheduler'" class="fact-list evidence-facts">
    <dt>最近心跳</dt><dd>{{ when(h.scheduler.heartbeat_at) }}</dd>
    <dt>租约到期</dt><dd>{{ when(h.scheduler.lease_expires_at) }}</dd>
  </dl>
</template>

<style scoped>
.evidence-facts { padding: 9px 10px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-surface); }
.evidence-facts dd { min-width: 0; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.table-scroll { max-width: 100%; }
@media (max-width: 650px) {
  .evidence-facts { grid-template-columns: minmax(0, 1fr); gap: 2px; }
  .evidence-facts dd { margin-bottom: 6px; }
}
</style>
