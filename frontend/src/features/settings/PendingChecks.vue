<script setup lang="ts">
import { computed } from 'vue'
import type { MonitorIssue } from './monitoring'
import { operationalReason, present, when } from './format'

const props = defineProps<{ rows: readonly MonitorIssue[]; complete: boolean }>()
const guidance: Record<string, { title: string; description: string }> = {
  EXECUTION_POLICY_MISSING: { title: '申购状态的风险提示规则待补全',
    description: '系统缺少部分申购状态的风险级别。请维护者核对正常、限额或暂停申购时的提示设置。' },
  PURCHASE_CONSTRAINT_MISSING: { title: '基金申购状态缺少依据',
    description: '本次评估无法确定相关基金能否申购、是否限额。请维护者核对申购公告及其生效日期。' },
  YTM_MODE_MISSING: { title: '债券收益率的评估方式待确定',
    description: '本次评估缺少判断债券收益率所用的方式，请核对当前策略的收益率设置。' },
  NO_SNAPSHOT_RECORD: { title: '月末资产记录', description: '尚无月度快照，暂时无法从快照查看某个月末的资产情况。' },
  NO_MAINTENANCE_RECORD: { title: '最近一次系统维护', description: '尚无维护记录，暂时无法确认最近一次维护的时间和内容。' },
}
const statusOrder: Partial<Record<MonitorIssue['status'], number>> = { 待配置: 0, 待确认: 1, 待交付: 2 }
function describe(row: MonitorIssue) {
  if (row.detail && guidance[row.detail]) return guidance[row.detail]!
  const module = row.source.replace(/（\d+ 项规则）$/, '')
  if (row.detail === 'TARGET_OR_TOLERANCE_MISSING') return { title: `${module}的目标范围待补全`,
    description: '请核对当前策略的目标上下限和允许偏离的幅度。缺少其中一项，系统就无法判断是否超出范围。' }
  const description = operationalReason(row.detail)
  if (row.rules?.length) return { title: `${module} · ${description}`,
    description: row.status === '待配置' ? '请维护者核对受影响规则的设置。' : '本次评估的资料还需核对，涉及的规则和输入见下方依据。' }
  return { title: row.source, description }
}
function priority(row: MonitorIssue) {
  if (row.rules?.some(rule => rule.module === 'EXECUTION')) return 0
  return row.rules?.length ? 1 : 2
}
const items = computed(() => props.rows.map(row => ({ row, ...describe(row) }))
  .sort((a, b) => priority(a.row) - priority(b.row) || (statusOrder[a.row.status] ?? 3) - (statusOrder[b.row.status] ?? 3)))
</script>

<template>
  <section class="pending-checks" aria-label="待办事项">
    <header><h3>待办事项</h3><span v-if="items.length">{{ complete ? '' : '已发现 ' }}{{ items.length }} 项</span></header>
    <p v-if="!complete" class="pending-notice">部分资料尚未取得或已过期。{{ items.length ? '以下仅列出已有当前依据的事项。' : '暂时无法判断还有哪些待办事项。' }}</p>
    <p v-else-if="!items.length" class="pending-empty">本次检查没有发现待办事项。</p>
    <ul v-if="items.length" class="pending-list">
      <li v-for="{ row, title, description } in items" :key="row.id" class="pending-item">
        <div class="pending-title"><h4>{{ title }}</h4><span>{{ row.status }}</span></div>
        <p>{{ description }}</p>
        <details>
          <summary>查看依据</summary>
          <dl>
            <dt>涉及项目</dt><dd>{{ row.source }}</dd>
            <dt>{{ row.rules ? '评估时间' : '检查时间' }}</dt><dd>{{ when(row.checkedAt) }}</dd>
            <dt>最近业务日期</dt><dd>{{ present(row.businessDate) }}</dd>
            <template v-if="row.rules?.length">
              <dt>关联规则</dt><dd><div v-for="rule in row.rules" :key="JSON.stringify([rule.module, rule.rule_id, rule.rule_version, rule.scope])">
                <code>{{ rule.module }} · {{ rule.rule_id }} · {{ rule.rule_version }} · {{ rule.scope }}</code></div></dd>
            </template>
            <template v-if="row.dependencies?.length"><dt>关联输入</dt><dd><code>{{ row.dependencies.join('、') }}</code></dd></template>
            <dt>原始原因</dt><dd><code>{{ row.rawReasons?.join('；') || present(row.detail) }}</code></dd>
          </dl>
        </details>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.pending-checks { min-width: 0; }
.pending-checks header, .pending-title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 7px 12px; }
.pending-checks header h3, .pending-title h4 { margin: 0; color: var(--pam-ink); }
.pending-checks header h3 { font-size: 16px; }
.pending-checks header span, .pending-checks dd, .pending-checks summary { font-size: 12px; }
.pending-checks header span, .pending-checks dt, .pending-checks summary, .pending-empty { color: var(--pam-muted); }
.pending-notice { color: var(--pam-warning); }
.pending-list { padding: 0; margin: 10px 0 0; list-style: none; }
.pending-item { padding: 12px 0; border-top: 1px solid var(--pam-border); }
.pending-title h4 { font-size: 14px; font-weight: 650; }
.pending-title span { color: var(--pam-warning); font-size: 12px; }
.pending-item p, .pending-empty, .pending-notice { font-size: 13px; line-height: 1.7; margin: 6px 0; }
.pending-checks summary { cursor: pointer; width: fit-content; }
.pending-checks dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 16px; margin: 8px 0 0; font-size: 12px; line-height: 1.65; }
.pending-checks dd { margin: 0; overflow-wrap: anywhere; }
</style>
