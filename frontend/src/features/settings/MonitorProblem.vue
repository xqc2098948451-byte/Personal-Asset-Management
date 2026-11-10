<script setup lang="ts">
import { computed } from 'vue'
import type { MonitorProblem } from './problem-first'
import { problemReason, monitorCadence, problemGuidance } from './problem-first'
import { checkFields, checkReasons, checkStatus } from './fund-checks'
import { amount } from '../read/format'
import { when, present } from './format'
import { windowLabel } from './today'
const props = defineProps<{ problem: MonitorProblem }>()
const fields = computed(() => props.problem.check ? checkFields.filter(field => props.problem.check!.comparison[field.key].status !== 'MATCH') : [])
const guidance = computed(() => problemGuidance(props.problem))
</script>
<template>
  <details class="monitor-problem" :data-problem-root="problem.root">
    <summary>
      <span class="problem-tag" :data-tone="['采集异常', '运行异常'].includes(problem.kind) ? 'bad' : 'warn'">{{ problem.kind }}</span>
      <span class="problem-text"><strong>{{ problem.title }}</strong><span>{{ problem.impact }}</span>
        <small v-if="problem.today" class="window-state">{{ windowLabel(problem.today, problem.reason) }}<b v-if="problem.today.continuing"> · 持续未恢复</b></small>
        <small>{{ monitorCadence(problem.root).tier }} · {{ problem.source }} · {{ problem.checkedAt ? `检查 ${when(problem.checkedAt)}` : '检查时间未提供' }}</small></span>
      <span class="disclosure-hint" aria-hidden="true"><span class="closed-hint">详情</span><span class="open-hint">收起</span> <span class="chevron">⌄</span></span>
    </summary>
    <div class="problem-body">
      <dl v-if="problem.today?.window_start" class="monitor-facts window-facts"><dt>本轮窗口</dt><dd>{{ when(problem.today.window_start) }} 至 {{ when(problem.today.window_end) }}</dd></dl>
      <template v-if="problem.check">
        <div class="table-scroll" tabindex="0" aria-label="基金核验差异"><table><thead><tr><th>指标</th><th class="numeric">系统预测</th><th class="numeric">人工确认</th><th class="numeric">差额（人工 − 系统）</th><th>结果</th></tr></thead><tbody>
          <tr v-for="field in fields" :key="field.key"><th scope="row">{{ field.title }}</th>
            <td class="numeric">{{ amount(problem.check.comparison[field.key].expected, field.unit, 2) }}</td>
            <td class="numeric">{{ amount(problem.check.comparison[field.key].reported, field.unit, 2) }}</td>
            <td class="numeric">{{ amount(problem.check.comparison[field.key].difference, field.unit, 2) }}</td>
            <td>{{ checkStatus(problem.check.comparison[field.key].status) }}</td></tr>
        </tbody></table></div>
        <p v-for="reason in problem.check.prediction.reasons" :key="reason" class="read-note">{{ checkReasons[reason] ?? '计算依据尚不完整，需核对输入资料。' }}</p>
        <dl class="monitor-facts"><dt>可能原因</dt><dd>未记录的买卖、渠道申购费用或分红均可能造成差异，暂不能确定原因。</dd>
          <dt>持仓怎么处理</dt><dd>保留人工确认的持仓，系统不会自动修改份额、成本或收益。</dd>
          <dt>继续核验</dt><dd>下次保存持仓时生成新记录，已有预测和差异保留。月度一致不代表 T+1 / T+2 已经单笔验证。</dd>
          <dt>持仓事实日期</dt><dd>{{ problem.businessDate }}</dd></dl>
      </template>
      <dl v-else class="monitor-facts"><dt>更新标准</dt><dd>{{ monitorCadence(problem.root).standard }}</dd><dt>当前原因</dt><dd>{{ problemReason(problem) }}</dd>
        <dt>影响范围</dt><dd>{{ problem.impact }}</dd>
        <dt>目前怎么展示</dt><dd>保留此前已接纳的有效资料；缺失或无法核实的指标保留未知，不以本次读取时间替代业务日期。</dd>
        <dt>最近有效业务日期</dt><dd>{{ present(problem.businessDate) }}</dd>
        <dt>上次成功</dt><dd>{{ when(problem.lastSuccess) }}</dd>
        <dt>下一计划检查</dt><dd>{{ when(problem.nextCheck) }}</dd>
        <dt>由谁处理</dt><dd>{{ guidance.owner }}</dd>
        <dt>下一步</dt><dd>{{ guidance.next }}</dd>
        <dt>如何确认恢复</dt><dd>{{ guidance.recovery }}</dd></dl>
      <details class="monitor-technical"><summary>技术依据</summary><p>观察时间：{{ when(problem.checkedAt) }}</p><p v-for="value in problem.technical" :key="value">{{ value }}</p></details>
    </div>
  </details>
</template>
<style scoped>
.monitor-problem { border-bottom: 1px solid var(--pam-border); }
.monitor-problem:last-child { border-bottom: 0; }
.monitor-problem > summary { display: grid; grid-template-columns: 90px minmax(0, 1fr) auto; align-items: start; gap: 18px; padding: 22px 0; list-style: none; cursor: pointer; }
summary::-webkit-details-marker { display: none; }
.problem-tag { width: fit-content; margin-top: 2px; padding: 4px 9px; border-radius: 4px; font-size: 12px; line-height: 1.5; background: #fff4dc; color: #936012; white-space: nowrap; }
.problem-tag[data-tone='bad'] { background: #fff0ed; color: #b1372a; }
.problem-text { display: grid; gap: 7px; min-width: 0; }
.problem-text strong { font-size: 15px; color: var(--pam-ink); font-weight: 650; }
.problem-text span { line-height: 1.65; }
.problem-text small, .disclosure-hint { color: var(--pam-muted); font-size: 12px; line-height: 1.6; }
.disclosure-hint { display: flex; gap: 7px; padding-top: 3px; white-space: nowrap; }
.open-hint { display: none; }
.monitor-problem[open] > summary .open-hint { display: inline; }
.monitor-problem[open] > summary .closed-hint { display: none; }
.monitor-problem[open] > summary .chevron { transform: rotate(180deg); }
.problem-body { margin: 0 0 22px 108px; padding: 18px 22px; border: 1px solid var(--pam-border); border-radius: 5px; background: var(--pam-bg, #f8f7f4); font-size: 13px; overflow-wrap: anywhere; }
.monitor-facts { display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 12px 22px; line-height: 1.75; margin: 0; }
.monitor-facts dt { color: var(--pam-muted); }.monitor-facts dd { margin: 0; }
.window-facts { margin-bottom: 12px; }.window-state b { color: #936012; font-weight: 600; }
.monitor-technical { border-top: 1px solid var(--pam-border); padding-top: 14px; margin-top: 16px; color: var(--pam-muted); }.monitor-technical summary { cursor: pointer; }.monitor-technical p { margin: 8px 0; }
table { min-width: 620px; }
@media(max-width: 700px) { .monitor-problem > summary { grid-template-columns: minmax(0, 1fr) auto; gap: 10px; padding: 18px 0; }.problem-tag { grid-column: 1; }.problem-text { grid-column: 1 / -1; grid-row: 2; }.disclosure-hint { grid-column: 2; grid-row: 1; }.problem-body { margin-left: 0; padding: 15px; }.monitor-facts { grid-template-columns: 1fr; gap: 3px; }.monitor-facts dd { margin-bottom: 9px; } }
</style>
