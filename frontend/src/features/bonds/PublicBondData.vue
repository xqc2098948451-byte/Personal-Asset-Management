<script setup lang="ts">
import { computed } from 'vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { bool, day, dictionary, integer, list, nullable, oneOf, shape, text } from '../read/decode'
import { useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'

const props = defineProps<{ transport: ReadTransport }>()
const contract = shape({ instrument_code: text, name: text, issuer: text, category: text, document_date: day,
  fetched_at: nullable(text), source_url: text, source_id: oneOf('SOURCE06'), revision_id: nullable(text),
  status: oneOf('PARTIAL_DATED_FACT_REVISION', 'CONFLICT', 'MISSING', 'EXCLUDED'), reason: text,
  effectivity: oneOf('DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN'), fields: dictionary(text) })
const source = shape({ source_id: oneOf('SOURCE05', 'SOURCE05_ICBC', 'SOURCE05_BOC', 'SOURCE05_CCB', 'SOURCE05_BOCOM', 'SOURCE05_CMB', 'SOURCE06'),
  bank_name: (v: unknown) => v === undefined ? null : text(v), enabled: nullable(bool),
  status: oneOf('PUBLISHED', 'UNCHANGED_RECONFIRMED', 'ARCHIVED_ACCEPTED', 'PARTIAL', 'FAILED', 'SKIPPED', 'UNKNOWN'),
  job_status: oneOf('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'SKIPPED', 'NO_ATTEMPT'), attempted_at: nullable(text),
  finished_at: nullable(text), last_success_at: nullable(text), error_category: nullable(text) })
const decode = shape({ schema_version: oneOf('bond-market-read-v1'), observed_at: text,
  data: shape({ contracts: list(contract), quote_count: integer, sources: list(source) }) })
const resource = useResource(async () => decode(await props.transport.request('/api/v1/bonds/market-data/')), { key: 'bonds:public-data', transport: props.transport })
const data = computed(() => resource.value.value?.data)
const categories: Record<string, string> = { TREASURY: '国债', LOCAL_GOVERNMENT: '地方政府债', CDB: '国家开发银行债', ADBC: '农业发展银行债', EXIMBANK: '进出口银行债' }
const statuses: Record<string, string> = { PUBLISHED: '资料已入库', UNCHANGED_RECONFIRMED: '原资料已重新核对', ARCHIVED_ACCEPTED: '已有归档资料', PARTIAL: '部分完成', FAILED: '采集失败', SKIPPED: '本次跳过，已采集资料仍保留', UNKNOWN: '采集结果未知', QUEUED: '等待执行', RUNNING: '采集中', SUCCEEDED: '作业结束（可能跳过）', NO_ATTEMPT: '暂无执行记录' }
function when(value: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return '未提供'
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
}
function officialLink(value: string) {
  try { const url = new URL(value); return url.protocol === 'https:' && url.hostname === 'www.chinamoney.com.cn' && !url.username && !url.password ? url.href : null } catch { return null }
}
defineExpose({ refresh: resource.refresh, busy: resource.busy })
</script>
<template>
  <section class="common-card" data-bond-market>
    <h2>已采集债券资料</h2>
    <p class="read-note">公开资料独立于个人持仓与估值。以下为来源页面披露的债券资料，当前合同效力仍未知，不据此补算收益率、久期或交易成本。</p>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!data" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <template v-if="data">
      <p>已入库资料 {{ data.contracts.length }} 只 · 已接受报价 {{ data.quote_count }} 只</p>
      <p class="read-note">报价数量不表示本次采集成功或当前时效；具体报价日期见行情表。</p>
      <div class="metric-grid">
        <div v-for="item in data.sources" :key="item.source_id">
          <h3>{{ item.source_id === 'SOURCE06' ? '债券披露资料' : item.bank_name ? `中债${item.bank_name}报价` : '中债农行报价' }}</h3>
          <p :role="item.status === 'FAILED' ? 'status' : undefined">{{ item.source_id !== 'SOURCE06' && item.status === 'FAILED' ? '报价采集失败' : statuses[item.status] }}<span v-if="item.enabled === false"> · 调度已停用</span></p>
          <p class="read-note">最近采集尝试 {{ when(item.attempted_at) }}（北京时间）<br>最新调度：{{ statuses[item.job_status] }}<br v-if="item.status === 'FAILED' || item.status === 'UNKNOWN'"><span v-if="item.status === 'FAILED' || item.status === 'UNKNOWN'">{{ item.error_category }}；具体失败环节待排查。</span></p>
        </div>
      </div>
      <p v-if="!data.quote_count" class="read-empty">暂无已接受的公开报价；已采集的披露资料仍在下表展示。资料中的票面利率、发行价格不代表当前买卖报价。</p>
      <p v-if="!data.contracts.length" class="read-empty">尚无已入库的债券披露资料。</p>
      <div v-else class="table-scroll" tabindex="0" aria-label="已采集债券资料"><table><thead><tr><th>代码 / 名称</th><th>发行人 / 类型</th><th>票面利率（%）</th><th>披露兑付日</th><th>披露日期 / 抓取时间</th><th>来源与详情</th></tr></thead><tbody>
        <tr v-for="row in data.contracts" :key="row.instrument_code">
          <th scope="row">{{ row.instrument_code }}<small>{{ row.name }}</small></th>
          <td>{{ row.issuer }}<small>{{ categories[row.category] ?? row.category }}</small></td>
          <td>{{ row.fields['票面利率/浮动债首次票面利率(%)'] ?? '未提供' }}</td><td>{{ row.fields['兑付日'] ?? '未提供' }}</td>
          <td>{{ row.document_date }}<small>抓取 {{ when(row.fetched_at) }}（北京时间）</small></td>
          <td><a v-if="officialLink(row.source_url)" :href="officialLink(row.source_url)!" target="_blank" rel="noopener noreferrer">中国外汇交易中心原文</a>
            <p v-if="row.status === 'CONFLICT'">同日资料存在冲突，未选择字段值。</p>
            <details v-else><summary>披露字段</summary><dl><template v-for="(field, key) in row.fields" :key="key"><dt>{{ key }}</dt><dd>{{ field }}</dd></template></dl></details>
          </td>
        </tr>
      </tbody></table></div>
    </template>
  </section>
</template>
