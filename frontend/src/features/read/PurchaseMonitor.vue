<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ReadTransport } from './resource'
import { useResource } from './resource'
import ResourceFeedback from './ResourceFeedback.vue'

const props = defineProps<{ transport: ReadTransport; pool: 'equity' | 'gold' }>()
type NoticeEvent = { operation: string; effect: string; effective_date: string; end_date: string | null;
  limit: string | null; inclusive: boolean | null; channel: string; customer: string; aggregation: string | null;
  document_id: string; published_on: string }
type Share = { code: string; check_status: string; reason: string | null; checked_at: string | null; events: NoticeEvent[] }
type Monitor = { schema_version: string; data: { business_date: string; shares: Share[] } }
const initialized = ref(false), search = ref(''), page = ref(0), all = ref(false)
const state = useResource(async () => {
  const response = await props.transport.request<Monitor>(`/api/v1/fund-purchase-monitor/?pool=${all.value ? 'all' : props.pool}`)
  if (response.schema_version !== 'purchase-monitor-v1' || !Array.isArray(response.data?.shares)) {
    throw new TypeError('Invalid purchase notice read contract')
  }
  return response.data
}, undefined, { immediate: false })
const shares = computed(() => (state.value.value?.shares ?? []).filter(row => row.code.includes(search.value.trim())))
const rows = computed(() => shares.value.slice(page.value * 8, (page.value + 1) * 8))
const amounts = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 4 })
const dates = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' })
const operations: Record<string, string> = { PURCHASE: '申购', DCA: '定投', TRANSFER_IN: '转换转入' }
const effects: Record<string, string> = { OPEN: '公告开放', LIMITED: '限额', SUSPENDED: '暂停', LIMIT_REMOVED: '该项限额已解除', CONFLICT: '公告冲突，待核验' }
const reasons: Record<string, string> = { OFFICIAL_NOTICE_PENDING: '有公告待核验', NO_EFFECTIVE_PERSONAL_NOTICE: '未核实当前个人申购公告',
  EID_SHARE_IDENTITY_UNVERIFIED: '基金官方份额身份待核验' }
const checks: Record<string, string> = { IN_PROGRESS: '检查进行中', CHECK_FAILED: '上次检查未完成', NOT_CHECKED: '尚未检查',
  CHECK_STALE: '本日尚未检查', CHECKED_WITH_PENDING_DOCUMENTS: '有公告未核实' }
function open(event: Event) {
  if (event.currentTarget instanceof HTMLDetailsElement && event.currentTarget.open && !initialized.value) {
    initialized.value = true
    void state.refresh()
  }
}
function changeScope() {
  all.value = !all.value
  page.value = 0
  void state.refresh()
}
</script>

<template>
  <details class="common-card purchase-monitor" @toggle="open">
    <summary>申购公告</summary>
    <ResourceFeedback :busy="state.busy.value" :error="state.error.value" :has-value="!!state.value.value"
      :received-at="state.receivedAt.value" @retry="state.refresh" />
    <template v-if="state.value.value">
      <label>基金代码 <input v-model="search" inputmode="numeric" @input="page = 0"></label>
      <button v-if="pool === 'equity'" type="button" @click="changeScope">{{ all ? '仅看股票基金' : '查看全部基金' }}</button>
      <div class="table-scroll" tabindex="0" aria-label="基金申购公告">
        <table class="holdings-table">
          <thead><tr><th>份额代码</th><th>公告规则</th><th>目录检查日期</th></tr></thead>
          <tbody>
            <tr v-for="row in rows" :key="row.code">
              <th scope="row">{{ row.code }}</th>
              <td>
                <span v-if="row.reason">{{ reasons[row.reason] ?? '待核验' }}</span>
                <span v-else-if="!row.events.length">待核验</span>
                <ul v-if="row.events.length">
                  <li v-for="item in row.events" :key="[item.document_id,item.operation,item.channel,item.effect].join('-')">
                    {{ operations[item.operation] }} · {{ effects[item.effect] }}
                    <span v-if="item.limit && item.aggregation === 'DAILY_ACCOUNT_SHARE'"> · 单账户单份额每日累计</span>
                    <span v-if="item.limit">{{ amounts.format(Number(item.limit)) }} 元{{ item.inclusive ? '（含）' : '' }}</span>
                    <span v-if="item.customer === 'PERSONAL'"> · 个人投资者</span>
                    <span v-if="item.channel === 'MANAGER_OWN_DIRECT'"> · 管理人直销</span>
                    · {{ item.effective_date }} 生效
                    <span v-if="item.end_date"> · 至 {{ item.end_date }}</span>
                    <small>公告 {{ item.published_on }} · 编号 {{ item.document_id }}</small>
                  </li>
                </ul>
              </td>
              <td>{{ row.checked_at ? dates.format(new Date(row.checked_at)) : '—' }} <small v-if="checks[row.check_status]">{{ checks[row.check_status] }}</small></td>
            </tr>
            <tr v-if="!rows.length"><td colspan="3">没有匹配的份额。</td></tr>
          </tbody>
        </table>
      </div>
      <div v-if="shares.length > 8" class="read-actions">
        <button type="button" :disabled="page === 0" @click="page--">上一页</button>
        <span>第 {{ page + 1 }} 页 · 共 {{ shares.length }} 个份额</span>
        <button type="button" :disabled="(page + 1) * 8 >= shares.length" @click="page++">下一页</button>
      </div>
    </template>
  </details>
</template>

<style scoped>
.purchase-monitor { margin-top: 20px; }
.purchase-monitor summary { cursor: pointer; font-weight: 600; }
.purchase-monitor label { display: block; margin: 12px 0; }
.purchase-monitor ul { margin: 0; padding-inline-start: 1.3em; }
.purchase-monitor small { display: block; color: var(--pam-muted); }
</style>
