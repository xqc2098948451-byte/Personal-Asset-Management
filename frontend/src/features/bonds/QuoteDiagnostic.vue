<script setup lang="ts">
import { useResource, type ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { readDiagnostic, updateNames, outcomeNames, phaseName, diagnosticReason } from './diagnostic'
const props = defineProps<{ transport: ReadTransport }>()
const resource = useResource(() => readDiagnostic(props.transport))
useAutoRefresh(resource.refresh, () => resource.busy.value, 60_000, () => !!resource.error.value)
const when = (value: string | null) => value ? new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) + '（北京时间）' : '尚未记录'
</script>
<template>
  <div class="quote-diagnostic" aria-label="农行报价采集诊断">
    <template v-if="resource.value.value">
      <p><strong>农行报价 · {{ updateNames[resource.value.value.update_state] }}</strong> · {{ outcomeNames[resource.value.value.outcome] }}</p>
      <p>{{ diagnosticReason(resource.value.value.reason) }}</p>
      <small>最近诊断 {{ when(resource.value.value.checked_at) }} · 查询日期 {{ resource.value.value.query_date ?? '尚未记录' }}</small>
      <details><summary>诊断记录</summary>
        <p>最后阶段：{{ phaseName(resource.value.value.phase) }} · 原因：{{ resource.value.value.reason ?? '处理中' }}</p>
        <p>请求{{ resource.value.value.request_sent ? '已进入发送阶段' : '尚未确认发送' }}；响应{{ resource.value.value.response_received ? '已收到' : '尚未收到' }}<span v-if="resource.value.value.http_status">；HTTP {{ resource.value.value.http_status }}</span><span v-if="resource.value.value.row_count !== null">；响应记录 {{ resource.value.value.row_count }} 条</span>。</p>
        <ol><li v-for="(event, index) in resource.value.value.events" :key="index">{{ phaseName(event.phase) }} · {{ (event.elapsed_ms / 1000).toFixed(2) }} 秒</li></ol>
      </details>
    </template>
    <p v-else>农行报价诊断{{ resource.error.value ? '暂不可用；无法判断本轮是否更新。' : '读取中…' }}</p>
    <p v-if="resource.error.value && resource.value.value" role="status">诊断刷新失败，以上为上次读取结果。</p>
  </div>
</template>
<style scoped>
.quote-diagnostic{padding:14px 18px;margin-bottom:20px;background:var(--pam-surface-alt,#f3f3ef);border-left:3px solid var(--pam-accent);font-size:14px}.quote-diagnostic p{margin:6px 0}.quote-diagnostic small{color:var(--pam-muted)}details{margin-top:12px}summary{cursor:pointer}ol{padding-left:22px;columns:2}
</style>
