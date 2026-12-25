<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, ApiClient } from '../../api/client'
import { readEnvelope, type Summary, type Finding } from '../read/contracts'
import { label, reason } from '../read/format'
import { useResource, type ReadTransport } from '../read/resource'
import { currentData, readResolved } from './contracts'

const props = withDefaults(defineProps<{ client: ReadTransport; open?: boolean; runId?: string; summary?: Summary }>(), { open: undefined })
const emit = defineEmits<{ close: [] }>()
const session = props.client instanceof ApiClient ? props.client.state : api.state
const account = computed(()=>session.accountId ?? (session.authenticated && session.role===null?'owner':null))
const key = computed(()=>account.value==null ? null : 'pam:risk:last-seen:'+account.value)
const resolved = ref(false), seen = ref('')
const root = '/api/v1/risk/?current_or_resolved='
const ownerKey = () => `risk:timeline:${session.sessionEpoch}:${account.value}:${props.runId ?? ''}`
try {
  for (let i = localStorage.length - 1; i >= 0; i--) {
    const legacy = localStorage.key(i)
    if (legacy?.startsWith('pam:risk:last-seen:')) localStorage.removeItem(legacy)
  }
} catch { /* Storage may be disabled. Read markers stay in memory. */ }
function findingId(f: Finding) {
  return JSON.stringify([f.definition.module, f.definition.rule_id, f.definition.scope, f.status, f.reason])
}
const current = useResource(async()=>{
  const raw = await props.client.request(root+'current')
  const envelope = readEnvelope(raw,'risk-goal-read-v1',currentData)
  return [...envelope.data.known_findings,...envelope.data.unknown_rules].filter(f=>f.status!=='GREEN')
    .map(f=>({id:findingId(f),
      at:envelope.calculated_at, finding:f, resolved:''}))
}, {key:ownerKey,transport:props.client,freshForMs:0}, { immediate: props.open !== false, refreshOnKeyChange: props.open === undefined })
const history = useResource(async()=>{
  const first = readResolved(await props.client.request(root+'resolved'),0)
  const offset = Math.max(0,first.pagination.count-50)
  const latest = offset ? readResolved(await props.client.request(root+'resolved&offset='+offset),offset) : first
  const events = latest.data.resolved_findings.map(e=>({
    id:JSON.stringify([e.finding.definition.rule_id,e.finding.definition.scope,e.finding.status,e.resolution_reason,e.id]),
    at:e.resolved_at, finding:e.finding, resolved:e.resolution_reason}))
  return {events,truncated:offset>0}
}, {key:()=>ownerKey()+':resolved',transport:props.client},{immediate:false,refreshOnKeyChange:false})
watch(() => props.open, open => { if (open) void current.ensure(); else resolved.value = false })
watch(resolved, selected => { if (selected && props.open !== false) void history.ensure() })
const resource = computed(() => resolved.value ? history : current)
function scopeTitle(scope: string) {
  return scope.startsWith('holding_') ? label(scope) + ' · ' + scope.slice(-6) : label(scope)
}
const groups = computed(() => {
  const events = resolved.value ? history.value.value?.events : current.value.value
  const grouped = new Map<string, NonNullable<typeof events>[number][]>()
  for (const event of [...(events ?? [])].sort((a,b) => Date.parse(b.at) - Date.parse(a.at))) {
    const { definition, reason } = event.finding
    const id = JSON.stringify(event.resolved ? [event.at.slice(0,10), event.resolved, definition.scope]
      : [definition.module, definition.rule_id, definition.scope, reason])
    const rows = grouped.get(id) ?? []
    rows.push(event)
    grouped.set(id, rows)
  }
  return Array.from(grouped, ([id, rows]) => {
    const { finding, at, resolved } = rows[0]!
    const title = resolved ? at.slice(0,10) + ' · ' + label(resolved)
      : finding.reason?.includes('PURCHASE_CONSTRAINT_MISSING') ? '申购约束待核验'
      : label(finding.definition.module) + ' · ' + (finding.reason ? reason(finding.reason) : finding.definition.rule_id)
    return { id, scope: scopeTitle(finding.definition.scope), title, rows }
  })
})
watch(ownerKey, () => { if (props.open) emit('close') }, { flush: 'sync' })
watch(key, ()=>{
  resolved.value=false
  seen.value = ''
},{immediate:true,flush:'sync'})
const latest = computed(() => {
  const ids = current.value.value?.map(event => event.id) ?? (props.summary
    ? [...props.summary.known_findings, ...props.summary.unknown_rules].filter(f => f.status !== 'GREEN').map(findingId)
    : [])
  return ids.length ? JSON.stringify([...new Set(ids)].sort()) : ''
})
const unread = computed(() => !!key.value && !!latest.value && latest.value !== seen.value)
defineExpose({ unread })
watch([() => props.open === undefined ? resolved.value : props.open && !resolved.value,latest],([visible,id])=>{
  if (!visible || !id || !key.value) return
  seen.value=id
})
</script>
<template>
  <button v-if="open === undefined" type="button" :aria-expanded="resolved" @click="resolved = !resolved">
    已解除 <strong v-if="unread">未读</strong>
  </button>
  <section v-if="open ?? resolved" class="timeline">
    <div v-if="open" class="trend-periods" role="group" aria-label="风险状态">
      <button type="button" :aria-pressed="!resolved" @click="resolved=false">当前关注</button>
      <button type="button" :aria-pressed="resolved" @click="resolved=true">已解除</button>
    </div>
    <p v-if="resource.error.value" role="alert">风险记录读取失败。</p>
    <p v-else-if="resource.busy.value" role="status">正在读取…</p>
    <p v-else-if="!groups.length">暂无风险提醒。</p>
    <details v-for="group in groups" v-else :key="group.id">
      <summary>{{ group.scope }} · <span>{{ group.title }} · {{ group.rows.length }} 项</span></summary>
      <ol>
        <li v-for="event in group.rows" :key="event.id">
          <time :datetime="event.at">{{ new Date(event.at).toLocaleString('zh-CN') }}</time>
          <b>{{ label(event.finding.status) }}</b>
          {{ label(event.finding.definition.module) }} · {{ scopeTitle(event.finding.definition.scope) }}
          <small>{{ event.finding.reason ? reason(event.finding.reason) : event.finding.definition.rule_id }}</small>
        </li>
      </ol>
    </details>
    <p v-if="resolved && history.value.value?.truncated">仅显示最近 50 条解除记录。</p>
    <button type="button" :disabled="resource.busy.value" @click="resource.refresh()">刷新风险记录</button>
  </section>
</template>
<style scoped>
.timeline { font-size: 13px; overflow-wrap: anywhere; }
details { border-bottom: 1px solid var(--pam-border-soft); }
summary { padding-block: 14px; cursor: pointer; font-weight: 600; }
summary span { color: var(--pam-muted); font-weight: 500; }
ol { padding-left: 24px; }
li { padding-block: 6px; }
time, small { color: var(--pam-muted); margin-right: 8px; }
.timeline > button { margin-top: 12px; color: var(--pam-link); }
</style>
