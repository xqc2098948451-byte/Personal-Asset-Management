<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Health } from './contracts'
import { operationalReason, when } from './format'
import { laneWindow } from './today'

type Lane = NonNullable<Health['collectors']['lanes']>[number]
const props = defineProps<{ lanes: Lane[] }>()
const frequencies = { INTRADAY: '日内多次', DAILY: '每日检查', WEEKLY: '每周复核', MONTHLY: '月度复核', REPORT: '报告期' }
const groups = { SP500: '标普 500 基金', NASDAQ100: '纳斯达克 100 基金', DIVIDEND: '红利基金', GOLD: '黄金基金' }
const group = ref(''), frequency = ref(''), term = ref(''), status = ref('')
const statuses = ['异常', '已发布', '未变化', '未到期', '月度完成']
const opened = ref<string | null>(null)
function laneStatus(lane: Lane) {
  if (lane.today?.status === 'DISABLED') return '已停用'
  if (lane.today?.unresolved?.recovery_status === 'UNKNOWN') return '待核验'
  if (lane.today?.unresolved || lane.today?.status === 'FAILED' || lane.today?.status === 'OVERDUE') return '异常'
  if (lane.today?.reason === 'FEE_MONTH_VERIFIED') return '月度完成'
  if (lane.today?.status === 'RUNNING') return '采集中'
  if (lane.today?.status === 'WAITING' || lane.today?.status === 'NOT_DUE') return '未到期'
  if (lane.today?.status === 'UNKNOWN') return '待核验'
  return { PENDING: '待核验', RUNNING: '采集中', CHANGED: '已发布', UNCHANGED: '未变化', FAILED: '异常', UNKNOWN: '待核验' }[lane.status]
}
const referenceSources: Record<string, string> = {
  SP500: '东方财富', NASDAQ100: '东方财富', SGE_AU9999: '上海黄金交易所', XAU_CFD: '新浪财经',
  'abc-bond': '中国债券信息网', 'yield-curve': '中国货币网',
}
function sourceLabel(lane: Lane) {
  return referenceSources[lane.lane] ?? ''
}
function groupLabel(lane: Lane) {
  return lane.groups?.map(key => groups[key as keyof typeof groups]).filter(Boolean).join('、') || ''
}
const filtered = computed(() => props.lanes.filter(lane =>
  (!group.value || (group.value === 'OTHER' ? !lane.groups?.length : lane.groups?.includes(group.value))) &&
  (!frequency.value || lane.frequency === frequency.value) && (!status.value || status.value === laneStatus(lane)) &&
  ([lane.name, sourceLabel(lane), groupLabel(lane)].join(' ')).toLowerCase().includes(term.value.trim().toLowerCase())))
function sectionLabel(lane: Lane) {
  if (lane.frequency === 'INTRADAY') {
    if (['SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'].includes(lane.lane)) return '交易时段 · 每 30 分钟'
    if (lane.lane === 'abc-bond') return '交易日 · 每小时'
  }
  return lane.frequency ? frequencies[lane.frequency] : '频率待核验'
}
const sectionOrder = ['交易时段 · 每 30 分钟', '交易日 · 每小时', ...Object.values(frequencies), '频率待核验']
const sections = computed(() => sectionOrder.map(label => ({
  label, rows: filtered.value.filter(lane => sectionLabel(lane) === label),
})).filter(section => section.rows.length))
const modes = { PENDING: '尚未取得回执', RUNNING: '采集中', CHANGED: '数据已更新', UNCHANGED: '已检查，未变化', FAILED: '检查失败', UNKNOWN: '待核验' }
const clock = (date: string | null | undefined) => date ? when(date).slice(11,16) : '—'
</script>
<template>
  <section class="collection-tasks" aria-label="采集任务">
    <header><h2>采集任务</h2><small>北京时间</small></header>
    <div class="task-filters">
      <select v-model="group" aria-label="基金组"><option value="">全部采集</option><option v-for="(name,key) in groups" :key="key" :value="key">{{ name }}</option><option value="OTHER">其他任务</option></select>
      <select v-model="frequency" aria-label="频率"><option value="">全部频率</option><option v-for="(name,key) in frequencies" :key="key" :value="key">{{ name }}</option></select>
      <div class="task-status" role="group" aria-label="按状态筛选任务"><button v-for="choice in ['', ...statuses]" :key="choice" type="button" :aria-pressed="choice === status" @click="status=choice">{{ choice || '全部' }}</button></div>
      <input v-model="term" type="search" aria-label="搜索任务或来源" placeholder="搜索任务或来源" />
    </div>
    <div class="table-scroll" tabindex="0" aria-label="独立采集计划"><table>
      <thead><tr><th>任务 / 来源</th><th>轮次 / 周期</th><th>状态</th><th>实际产出</th><th>数据日期</th><th>操作</th></tr></thead>
      <tbody v-for="section in sections" :key="section.label"><tr class="frequency"><th scope="rowgroup" colspan="6">{{ section.label }} <small>{{ section.rows.length }} 项</small></th></tr>
        <template v-for="lane in section.rows" :key="lane.lane"><tr>
          <th scope="row">{{ lane.name }}<small v-if="sourceLabel(lane)">{{ sourceLabel(lane) }}</small></th>
          <td>{{ clock(lane.today?.window_start ?? lane.scheduled_slot) }}</td>
          <td><span class="outcome" :class="{ bad: laneStatus(lane)==='异常', good: laneStatus(lane)==='已发布' }">{{ laneStatus(lane) }}</span></td>
          <td>{{ lane.round_expected != null ? '本轮份额 '+(lane.round_checked ?? '—')+' / '+lane.round_expected : modes[lane.status] }}</td>
          <td>{{ lane.business_date ?? '—' }}</td>
          <td><button class="detail" type="button" :aria-expanded="opened === lane.lane" @click="opened=opened === lane.lane ? null : lane.lane">{{ opened === lane.lane ? '收起详情' : '查看详情' }}</button></td>
        </tr><tr v-if="opened === lane.lane"><td colspan="6" class="task-detail">
          {{ laneWindow(lane) }}<span v-if="lane.reason"> · {{ operationalReason(lane.reason) }}</span>
          <div>最近实际检查 {{ when(lane.checked_at) }} · 下一计划 {{ when(lane.today?.next_start ?? lane.next_slot) }}</div>
        </td></tr></template>
      </tbody></table></div>
    <p v-if="!sections.length" class="read-note">{{ lanes.length ? '当前筛选下没有采集项目。' : '尚无可用的采集任务记录。' }}</p>
    <small v-else role="status">筛选结果 {{ filtered.length }} / {{ lanes.length }} 项</small>
  </section>
</template>
<style scoped>
.collection-tasks { border-top: 1px solid var(--pam-border); padding: 17px 0 8px; min-width: 0; }
header,.task-filters,.task-status { display: flex; align-items: center; }
header { justify-content: space-between; }
h2 { margin: 0; font-size: 16px; }
small { color: var(--pam-muted); font-size: 12px; font-weight: 400; }
.task-filters { gap: 9px; flex-wrap: wrap; margin: 15px 0; }
.task-filters select,.task-filters input { min-height: 34px; padding: 5px 8px; max-width: 100%; }
.task-filters input { margin-left: auto; }
.task-status { max-width: 100%; flex-wrap: wrap; gap: 3px; padding: 2px; border-radius: 5px; background: var(--pam-paper); }
.task-status button { padding: 4px 6px; border: 1px solid transparent; background: transparent; color: var(--pam-muted); }
.task-status button[aria-pressed=true] { color: var(--pam-ink); background: var(--pam-surface); border-color: var(--pam-border); }
.collection-tasks table { min-width: 595px; width: 100%; border-collapse: collapse; }
.collection-tasks th,.collection-tasks td { padding: 11px 8px; font-size: 12px; vertical-align: middle; background: transparent; border: 0; border-bottom: 1px solid var(--pam-border); text-align: left; }
.collection-tasks th:first-child { min-width: 140px; padding-left: 0; }
.collection-tasks :is(th,td):last-child { text-align: right; padding-right: 0; }
.collection-tasks tbody th { color: var(--pam-ink); }
.collection-tasks .frequency th { background: var(--pam-paper); padding: 8px; text-align: left; }
.collection-tasks tbody small { display: block; }
.collection-tasks .frequency small { display: inline; margin-left: 7px; }
.outcome { white-space: nowrap; }.outcome::before { content: '●'; font-size: 9px; margin-right: 5px; color: var(--pam-muted); }
.outcome.bad::before { color: var(--pam-danger); }.outcome.good::before { color: var(--pam-accent); }
.detail { color: var(--pam-link); border: 0; background: transparent; padding: 4px 0; white-space: nowrap; }
.collection-tasks .task-detail { text-align: left; background: var(--pam-paper); }
@media(max-width:650px) { .task-filters input { margin-left: 0; width: 100%; } }
</style>
