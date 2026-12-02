<script setup lang="ts">
import { computed } from 'vue'
import type { MonitorProblem } from './problem-first'
import { problemReason, monitorCadence, problemGuidance } from './problem-first'
import { when, present } from './format'
import { windowLabel } from './today'
const props = defineProps<{ problem: MonitorProblem; formal?: boolean }>()
const guidance = computed(() => problemGuidance(props.problem))
</script>
<template>
  <details class="monitor-problem" :data-problem-root="problem.root">
    <summary>
      <span class="problem-tag" :data-tone="['采集异常', '运行异常'].includes(problem.kind) ? 'bad' : 'warn'">{{ problem.kind }}</span>
      <span class="problem-text"><strong>{{ problem.title }}</strong><span>{{ problem.impact }}</span>
        <span v-if="problem.failure?.summary" class="failure-summary">{{ problem.failure.summary }}</span>
        <small v-if="problem.failure && (problem.nextCheck || problem.failure.retry)">
          <template v-if="problem.nextCheck">下一计划检查 <time :datetime="problem.nextCheck">{{ when(problem.nextCheck) }}</time></template>
          <template v-if="problem.failure.retry">{{ problem.nextCheck ? ' · ' : '' }}{{ problem.failure.retry }}</template>
        </small>
        <small v-if="problem.today" class="window-state">{{ windowLabel(problem.today, problem.reason) }}<b v-if="problem.today.continuing"> · 持续未恢复</b></small>
        <small><template v-if="!formal">{{ monitorCadence(problem.root).tier }} · </template>{{ problem.source }} · {{ problem.checkedAt ? `检查 ${when(problem.checkedAt)}` : '检查时间未提供' }}</small></span>
      <span class="disclosure-hint" aria-hidden="true"><span class="closed-hint">详情</span><span class="open-hint">收起</span> <span class="chevron">⌄</span></span>
    </summary>
    <div class="problem-body">
      <dl v-if="problem.today?.window_start" class="monitor-facts window-facts"><dt>本轮窗口</dt><dd>{{ when(problem.today.window_start) }} 至 {{ when(problem.today.window_end) }}</dd></dl>
      <dl class="monitor-facts"><template v-if="!formal"><dt>更新标准</dt><dd>{{ monitorCadence(problem.root).standard }}</dd></template><dt>当前原因</dt><dd>{{ problemReason(problem) }}</dd>
        <dt>影响范围</dt><dd>{{ problem.impact }}</dd>
        <dt>目前怎么展示</dt><dd>保留此前已接纳的有效资料；缺失或无法核实的指标保留未知，不以本次读取时间替代业务日期。</dd>
        <dt>最近有效业务日期</dt><dd>{{ present(problem.businessDate) }}</dd>
        <dt>上次成功</dt><dd>{{ when(problem.lastSuccess) }}</dd>
        <dt>下一计划检查</dt><dd>{{ when(problem.nextCheck) }}</dd>
        <dt>由谁处理</dt><dd>{{ guidance.owner }}</dd>
        <dt>下一步</dt><dd>{{ guidance.next }}</dd>
        <dt>如何确认恢复</dt><dd>{{ guidance.recovery }}</dd></dl>
      <slot name="failure-details" />
      <details class="monitor-technical"><summary>技术依据</summary><p>观察时间：{{ when(problem.checkedAt) }}</p><p v-for="value in problem.technical" :key="value">{{ value }}</p><slot /></details>
    </div>
  </details>
</template>
<style scoped>
.monitor-problem { border-bottom: 1px solid var(--pam-border); }
.monitor-problem:last-child { border-bottom: 0; }
.monitor-problem > summary { display: grid; grid-template-columns: 74px minmax(0, 1fr) auto; align-items: start; gap: 10px; padding: 11px 0; list-style: none; cursor: pointer; }
summary::-webkit-details-marker { display: none; }
.problem-tag { width: fit-content; margin-top: 2px; padding: 0; font-size: 12px; line-height: 1.5; color: var(--pam-warning); white-space: nowrap; }
.problem-tag[data-tone='bad'] { color: var(--pam-danger); }
.problem-text { display: grid; gap: 3px; min-width: 0; }
.problem-text strong { font-size: 13px; color: var(--pam-ink); font-weight: 650; }
.problem-text span { line-height: 1.65; }
.failure-summary { font-weight: 600; }
.problem-text small, .disclosure-hint { color: var(--pam-muted); font-size: 12px; line-height: 1.6; }
.disclosure-hint { display: flex; gap: 7px; padding-top: 3px; white-space: nowrap; }
.open-hint { display: none; }
.monitor-problem[open] > summary .open-hint { display: inline; }
.monitor-problem[open] > summary .closed-hint { display: none; }
.monitor-problem[open] > summary .chevron { transform: rotate(180deg); }
.problem-body { margin: 0 0 14px 84px; padding: 4px 0 4px 14px; border-left: 2px solid var(--pam-border); font-size: 13px; overflow-wrap: anywhere; }
.monitor-facts { display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 12px 22px; line-height: 1.75; margin: 0; }
.monitor-facts dt { color: var(--pam-muted); }.monitor-facts dd { margin: 0; }
.window-facts { margin-bottom: 12px; }.window-state b { color: var(--pam-warning); font-weight: 600; }
.monitor-technical { border-top: 1px solid var(--pam-border); padding-top: 14px; margin-top: 16px; color: var(--pam-muted); }.monitor-technical summary { cursor: pointer; }.monitor-technical p { margin: 8px 0; }
@media(max-width: 700px) { .monitor-problem > summary { grid-template-columns: minmax(0, 1fr) auto; gap: 10px; padding: 18px 0; }.problem-tag { grid-column: 1; }.problem-text { grid-column: 1 / -1; grid-row: 2; }.disclosure-hint { grid-column: 2; grid-row: 1; }.problem-body { margin-left: 0; padding: 15px; }.monitor-facts { grid-template-columns: 1fr; gap: 3px; }.monitor-facts dd { margin-bottom: 9px; } }
</style>
