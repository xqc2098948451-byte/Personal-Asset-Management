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
const { value, error, refresh, busy } = useResource(async()=>{
  const [raw, history] = await Promise.all([props.client.request(root+'current'),props.client.request(root+'resolved')])
  const current = readEnvelope(raw,'risk-goal-read-v1',currentData)
  const first = readResolved(history,0)
  // The API pages oldest first. Fetch the latest window without walking the full history.
  const offset = Math.max(0,first.pagination.count-50)
  const latest = offset ? readResolved(await props.client.request(root+'resolved&offset='+offset),offset) : first
  const active = [...current.data.known_findings,...current.data.unknown_rules].filter(f=>f.status!=='GREEN')
    .map(f=>({id:current.data.assessment_id+f.input_hash, at:current.calculated_at, finding:f, resolved:''}))
  const resolved = latest.data.resolved_findings.map(e=>({id:e.id, at:e.resolved_at, finding:e.finding, resolved:e.resolution_reason}))
  return { events:[...active,...resolved].sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)), truncated:offset>0 }
}, {key:()=> 'risk:timeline:'+session.sessionEpoch+':'+account.value,transport:props.client,freshForMs:0})
watch(key, storage=>{
  open.value=false
  try { seen.value=storage ? localStorage.getItem(storage)??'' : '' } catch { seen.value='' }
},{immediate:true,flush:'sync'})
const latest = computed(()=>value.value?.events[0]?.id??'')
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
      <p v-else-if="!value?.events.length">暂无风险提醒。</p>
      <ol v-else>
        <li v-for="event in value.events" :key="event.id">
          <time :datetime="event.at">{{ new Date(event.at).toLocaleString('zh-CN') }}</time>
          <b>{{ event.resolved?'已解除':label(event.finding.status) }}</b>
          <div>{{ label(event.finding.definition.module) }} · {{ label(event.finding.definition.scope) }}</div>
          <small>{{ event.resolved?label(event.resolved):event.finding.reason?reason(event.finding.reason):event.finding.definition.rule_id }}</small>
        </li>
      </ol>
      <small v-if="value?.truncated">仅显示最近 50 条解除记录。</small>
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
