<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, ApiClient } from '../../api/client'
import { readEnvelope } from '../read/contracts'
import { label, reason } from '../read/format'
import { useResource, type ReadTransport } from '../read/resource'
import { currentData, readResolved } from './contracts'

const props = defineProps<{client:ReadTransport}>()
const session = props.client instanceof ApiClient ? props.client.state : api.state
const account = computed(()=>session.accountId ?? (session.authenticated && session.role===null?'owner':null))
const key = computed(()=>account.value==null ? null : 'pam:risk:last-seen:'+account.value)
const open = ref(false), seen = ref('')
const root = '/api/v1/risk/?current_or_resolved='
const ownerKey = () => 'risk:timeline:'+session.sessionEpoch+':'+account.value
const current = useResource(async()=>{
  const raw = await props.client.request(root+'current')
  const envelope = readEnvelope(raw,'risk-goal-read-v1',currentData)
  return [...envelope.data.known_findings,...envelope.data.unknown_rules].filter(f=>f.status!=='GREEN')
    .map(f=>({id:JSON.stringify([f.definition.rule_id,f.definition.scope,f.status]),
      at:envelope.calculated_at, finding:f, resolved:''}))
}, {key:ownerKey,transport:props.client,freshForMs:0})
const history = useResource(async()=>{
  const first = readResolved(await props.client.request(root+'resolved'),0)
  const offset = Math.max(0,first.pagination.count-50)
  const latest = offset ? readResolved(await props.client.request(root+'resolved&offset='+offset),offset) : first
  const events = latest.data.resolved_findings.map(e=>({
    id:JSON.stringify([e.finding.definition.rule_id,e.finding.definition.scope,e.finding.status,e.resolution_reason,e.id]),
    at:e.resolved_at, finding:e.finding, resolved:e.resolution_reason}))
  return {events,truncated:offset>0}
}, {key:()=>ownerKey()+':resolved',transport:props.client},{immediate:false,refreshOnKeyChange:false})
watch(open,visible=>{ if (visible) void history.ensure() })
const busy = computed(()=>current.busy.value || history.busy.value)
const error = computed(()=>current.error.value || history.error.value)
function refresh() { void current.refresh(); void history.refresh() }
const events = computed(()=>{
  const all = [...(current.value.value??[]),...(history.value.value?.events??[])]
  return [...new Map(all.map(e=>[e.id,e])).values()].sort((a,b)=>Date.parse(b.at)-Date.parse(a.at))
})
watch(key, storage=>{
  open.value=false
  try { seen.value=storage ? localStorage.getItem(storage)??'' : '' } catch { seen.value='' }
},{immediate:true,flush:'sync'})
const latest = computed(()=>current.value.value?.length ? JSON.stringify([...new Set(current.value.value.map(e=>e.id))].sort()) : '')
watch([open,latest],([visible,id])=>{
  if (!visible || !id || !key.value) return
  seen.value=id
  try { localStorage.setItem(key.value,id) } catch { /* Private browsing: memory only. */ }
})
</script>
<template>
  <section class="timeline">
    <button type="button" :aria-expanded="open" @click="open=!open">风险时间线
      <strong v-if="key && latest && latest!==seen">未读</strong>{{ open?' 收起':' 展开' }}
    </button>
    <div v-if="open">
      <p v-if="error">风险记录读取失败。</p>
      <p v-else-if="busy">正在读取…</p>
      <p v-else-if="!events.length">暂无风险提醒。</p>
      <ol v-else>
        <li v-for="event in events" :key="event.id">
          <time :datetime="event.at">{{ new Date(event.at).toLocaleString('zh-CN') }}</time>
          <b>{{ event.resolved?'已解除':label(event.finding.status) }}</b>
          <div>{{ label(event.finding.definition.module) }} · {{ label(event.finding.definition.scope) }}</div>
          <small>{{ event.resolved?label(event.resolved):event.finding.reason?reason(event.finding.reason):event.finding.definition.rule_id }}</small>
        </li>
      </ol>
      <small v-if="history.value.value?.truncated">仅显示最近 50 条解除记录。</small>
      <button :disabled="busy" @click="refresh()">刷新风险记录</button>
    </div>
  </section>
</template>
<style scoped>
.timeline{margin-bottom:12px;font-size:13px}
button,strong{color:var(--pam-link);border-radius:var(--pam-pill-radius)}
strong{padding:2px 6px;background:var(--pam-accent-soft)}
ol{list-style:none;max-height:22rem;overflow:auto;padding:0 8px}
li{padding:10px 12px;border-left:2px solid var(--pam-border-soft);overflow-wrap:anywhere}
time,small{color:var(--pam-muted);margin-right:8px}
</style>
