<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { useAutoRefresh } from '../read/auto-refresh'
import { useDisplaySnapshotReader } from '../read/display-snapshot'
import type { ReadTransport } from '../read/resource'
import { calendarName, calendarReason, readCalendars } from './calendar'
import type { CalendarMonitorState } from './calendar'
import { operationalLabel, operationalReason, when } from './format'

const props = withDefaults(defineProps<{ transport?: ReadTransport; visible?: boolean; path?: string }>(), {
  visible: true, path: '/api/v1/calendars/',
})
const emit = defineEmits<{ statusChange: [state: CalendarMonitorState] }>()
const display = useDisplaySnapshotReader(props.transport ?? api)
const stale = computed(() => !display.current(props.path))
const resource = display.resource(props.path, readCalendars, { key: `monitor:${props.path}`, transport: props.transport ?? api, freshForMs: 0 })
useAutoRefresh(resource.refresh, () => resource.busy.value, 60_000, () => !!resource.error.value)
defineExpose({ refresh: resource.refresh })
const current = computed(() => resource.value.value)
const update = computed(() => current.value?.updates)
watchEffect(() => emit('statusChange', {
  status: stale.value || resource.error.value || !update.value ? 'UNKNOWN' : update.value.status,
  reason: stale.value || resource.error.value || !update.value ? 'CALENDAR_STATUS_UNAVAILABLE' : update.value.reason,
  checkedAt: update.value?.store?.last_check?.checked_at ?? null,
  currentUnknown: stale.value || resource.error.value ? [] : current.value?.groups.flatMap(group => group.calendars.filter(calendar => calendar.today.status === 'UNKNOWN').map(calendar => calendarName(calendar.identifier))) ?? [],
  futureYears: update.value?.store?.uncovered.filter(gap => gap.year > Number(current.value?.evaluated_at.slice(0, 4))).map(gap => gap.year) ?? [],
}))
const summary = computed(() => {
  if (resource.error.value) return current.value ? '读取失败，保留旧视图' : '状态未获取'
  if (!current.value) return '状态未获取'
  if (stale.value) return '快照更新中，当前状态未知'
  return ({ DISABLED: '自动更新未启用', UNKNOWN: '状态无法判断', DEGRADED: '需核对', PARTIAL: '部分年份待核验', ACTIVE: '已发布版本生效' })[update.value?.status ?? 'UNKNOWN']
})
const checks = computed(() => update.value?.store?.checks ?? [])
const dayStatus = (value: string) => ({ OPEN: '开放', CLOSED: '休市', UNKNOWN: '未知' } as Record<string, string>)[value] ?? '未知'
const checkStatus = (value: string) => ({ ATTEMPT: '检查尚未完成', SUCCESS: '检查完成', FAILED: '检查失败', NOT_MODIFIED: '原文未变化' } as Record<string, string>)[value] ?? '未知'
</script>

<template>
  <details v-if="visible" class="collapsible-section bento-card mtx-card" data-calendar-status>
    <summary><h2>交易日历 · {{ summary }}</h2></summary>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!current" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <p v-if="stale || !current || resource.error.value" role="status">当前日历更新状态无法判断；已有覆盖与版本仅表示上次成功读取的依据。</p>
    <template v-if="current">
      <p class="read-note">日历开放不代表基金净值已披露，也不代表基金申购状态或金额限制已确认。页面每分钟读取一次状态。</p>
      <p>{{ calendarReason(update?.reason ?? 'CALENDAR_RUNTIME_UNAVAILABLE') }}</p>
      <dl class="fact-list"><dt>最近检查</dt><dd>{{ when(update?.store?.last_check?.checked_at) }}</dd>
        <dt>最近生效</dt><dd>{{ when(update?.store?.last_activation) }}</dd>
        <dt>运行版本缓存</dt><dd>{{ update?.runtime ? `${update.runtime.cache_max_age_seconds} 秒内刷新` : '状态未提供' }}</dd></dl>
      <p v-if="update?.runtime?.read_error" role="status">运行日历读取异常，{{ operationalReason(update.runtime.read_error) }}</p>
      <section v-if="update?.store?.uncovered.length" aria-label="待发布覆盖年份">
        <h3>待发布或待核验年份</h3><ul><li v-for="gap in update.store.uncovered" :key="`${gap.calendar_id}-${gap.year}`">
          {{ calendarName(gap.calendar_id) }} · {{ gap.year }}：{{ calendarReason(gap.reason) }}</li></ul>
      </section>
      <div v-if="checks.length" class="table-scroll" tabindex="0" aria-label="官方日历检查">
        <table><thead><tr><th>官方来源</th><th>最近检查</th><th>结果与原因</th></tr></thead><tbody>
          <tr v-for="check in checks" :key="check.id"><th scope="row"><a :href="check.url" target="_blank" rel="noopener noreferrer">{{ operationalLabel(check.source_key) === check.source_key ? '查看官方来源' : operationalLabel(check.source_key) }}</a></th>
            <td>{{ when(check.checked_at) }}</td><td>{{ checkStatus(check.status) }}<small v-if="check.reason">{{ calendarReason(check.reason) }}</small></td></tr>
        </tbody></table>
      </div>
      <section v-for="group in current.groups" :key="group.group">
        <article v-for="calendar in group.calendars" :key="calendar.identifier" class="calendar-entry">
          <h3>{{ calendarName(calendar.identifier) }} <small>{{ calendar.timezone }}</small></h3>
          <dl class="fact-list"><dt>覆盖范围</dt><dd><span v-for="(period, index) in (calendar.coverage_periods ?? [calendar.coverage])" :key="index">
            {{ period.start }} ～ {{ period.end }}<br></span><span v-if="calendar.coverage_periods?.length === 0">无已核验覆盖范围</span></dd><dt>当前业务日期</dt><dd>{{ calendar.today.date }} · {{ dayStatus(calendar.today.status) }}
              <small v-if="calendar.today.status === 'UNKNOWN'">{{ calendarReason(calendar.today.reason) }}</small>
              <small v-if="calendar.today_early_close">当日提前收市 {{ calendar.today_early_close }}（当地时间）</small></dd>
            <dt>日历版本</dt><dd><details><summary>技术依据</summary>{{ calendar.version }}</details></dd></dl>
          <p v-if="calendar.early_closes?.length" class="read-note">官方提前收市（当地时间）：<span v-for="session in calendar.early_closes" :key="session.date">{{ session.date }} {{ session.time }}；</span></p>
          <ul><li v-for="source in calendar.evidence" :key="source.url"><a :href="source.url" target="_blank" rel="noopener noreferrer">来源依据</a>
            · {{ source.published_on ? `发布 ${source.published_on}` : '官网未提供发布日期' }} · 核对 {{ source.reviewed_on }}</li></ul>
          <p v-if="calendar.components.length" class="read-note">共同开放依据：{{ calendar.components.map(part => calendarName(part.identifier)).join('、') }}</p>
        </article>
      </section>
    </template>
  </details>
</template>

<style scoped>
.collapsible-section { min-width: 0; overflow-wrap: anywhere; padding: 12px; box-shadow: none; }
.calendar-entry { min-width: 0; margin-top: 10px; padding: 10px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-paper); }
.calendar-entry h3 { margin-top: 0; }
.calendar-entry dd { overflow-wrap: anywhere; }
small { display: block; color: var(--pam-muted); margin-top: 4px; }
table { min-width: 540px; }
@media (max-width: 650px) { .fact-list { grid-template-columns: minmax(0, 1fr); gap: 3px; } .fact-list dd { margin-bottom: 6px; } }
</style>
