<script setup lang="ts">
import { computed } from 'vue'
import { displayFund, holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import { amount, percent } from '../read/format'
import type { CheckView } from '../read/fund-evidence'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { checkFields as fields, checkReasons as reasons, checkStatus, type FundCheck } from './fund-checks'
import { when } from './format'

const props = defineProps<{ module: 'equity' | 'gold'; section: 'holdings' | 'dca'; view: CheckView }>()
defineEmits<{ retry: [] }>()
const goldIdentity = useGoldIdentity()
function relevant(row: { module: string; fund_code: string }) {
  return row.module === props.module && (props.module !== 'equity' || displayFund(row.fund_code))
}
const rows = computed(() => props.view.data?.rows.filter(relevant) ?? [])
const upcoming = computed(() => props.view.data?.upcoming.filter(relevant) ?? [])
function fund(code: string) {
  const name = goldIdentity(code)?.name ?? holdingFundName(code)
  return name === '名称未提供' ? code : `${code} · ${name}`
}
function result(row: FundCheck) {
  const statuses = Object.values(row.comparison).map(value => value.status)
  if (statuses.includes('DIFFERENCE')) return '存在差异'
  if (statuses.every(status => status === 'NOT_EVALUATED')) return '无法核验'
  return statuses.includes('NOT_EVALUATED') ? '部分指标无法核验' : '各项一致'
}
function measurement(value: string | null, unit: string, difference = false) {
  if (difference && unit === 'fraction' && value !== null) return percent(value) + ' 个百分点'
  return amount(value, unit, unit === 'CNY' ? 2 : undefined)
}
</script>

<template>
  <section class="bento-card mtx-card fund-checks" :aria-label="section === 'holdings' ? '持仓校对记录' : '预计定投安排'">
    <h2>{{ section === 'holdings' ? '持仓校对记录' : '预计定投安排' }}</h2>
    <ResourceFeedback :busy="view.busy" :error="view.error" :has-value="!!view.data" :received-at="view.receivedAt" @retry="$emit('retry')" />
    <template v-if="section === 'dca'">
      <div v-if="upcoming.length" class="table-scroll" tabindex="0"><table class="upcoming-dca">
        <colgroup><col style="width:36%"><col style="width:14%"><col style="width:15%"><col style="width:15%"><col style="width:20%"></colgroup>
        <thead><tr><th>基金</th><th class="numeric">计划金额</th><th>预计申请日</th><th>预计确认日</th><th>申购费用依据</th></tr></thead>
        <tbody><tr v-for="plan in upcoming" :key="plan.plan_id">
          <th scope="row">{{ fund(plan.fund_code) }}</th><td class="numeric">{{ amount(plan.amount, 'CNY', 2) }}</td>
          <td class="check-date">{{ plan.confirmation?.application_date ?? '无法推算' }}
            <small v-if="plan.confirmation?.reason === 'CALENDAR_UNKNOWN' || plan.confirmation?.reason === 'APPLICATION_DAY_CLOSED'">开放日待核实</small></td>
          <td class="check-date">{{ plan.confirmation?.expected_confirmation_date ?? '无法推算' }}
            <small v-if="plan.confirmation?.reason">{{ reasons[plan.confirmation.reason] ?? '日历或确认规则依据不完整' }}</small></td>
          <td>{{ plan.fee_status === 'FEE_CONFIRMED' ? '申购费用已确认' : '申购费用未知' }}</td>
        </tr></tbody>
      </table><p class="read-note">按计划与开放日历推算，实际申请与确认以渠道记录为准。</p></div>
      <p v-else-if="view.data && !view.error" class="read-empty">暂无预计定投安排。</p>
    </template>
    <template v-else>
      <details v-for="row in rows" :key="row.id" class="check-record">
        <summary>{{ fund(row.fund_code) }} · {{ row.as_of_date }} · {{ result(row) }}</summary>
        <p class="read-note">确认月份 {{ row.period }} · 事实截至 {{ row.as_of_date }} · 记录时间 {{ when(row.checked_at) }}</p>
        <p v-for="reason in row.prediction.reasons" :key="reason">{{ reasons[reason] ?? '计算所需资料不完整，需核对输入依据' }}</p>
        <div class="table-scroll" tabindex="0"><table><thead><tr><th>指标</th><th class="numeric">系统预测</th><th class="numeric">人工确认</th><th class="numeric">差额（人工 − 系统）</th><th>结果</th></tr></thead><tbody>
          <tr v-for="field in fields" :key="field.key"><th scope="row">{{ field.title }}</th>
            <td class="numeric">{{ measurement(row.comparison[field.key].expected, field.unit) }}</td>
            <td class="numeric">{{ measurement(row.comparison[field.key].reported, field.unit) }}</td>
            <td class="numeric">{{ measurement(row.comparison[field.key].difference, field.unit, true) }}</td><td>{{ checkStatus(row.comparison[field.key].status) }}</td></tr>
        </tbody></table></div>
        <details v-if="row.prediction.applications.length"><summary>模拟申购明细</summary><ul>
          <li v-for="application in row.prediction.applications" :key="application.date">{{ application.date }} · {{ amount(application.amount, 'CNY', 2) }} · 预计确认 {{ application.confirmation.expected_confirmation_date ?? '无法推算' }}</li>
        </ul></details>
      </details>
      <p v-if="rows.length" class="read-note">记录保留当次预测和人工确认值。单笔申请及确认日期以渠道记录为准。</p>
      <p v-else-if="view.data && !view.error" class="read-empty">暂无持仓校对记录。</p>
      <p v-if="view.data" class="read-note">从账户最近 120 条常规校对中筛选。查看某天的历史校对，可在相应持仓点击“校对”并选择事实日期。</p>
    </template>
  </section>
</template>
<style scoped>
.fund-checks { min-width: 0; padding: clamp(12px, 2vw, 20px); }
.fund-checks h2 { margin-top: 0; }
.upcoming-dca .numeric { padding-inline-end: 14px; white-space: nowrap; }
.upcoming-dca .numeric + :is(th, td) { padding-inline-start: 14px; }
.check-record { margin-top: 8px; padding: 8px 10px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-paper); }
.check-record > summary { cursor: pointer; color: var(--pam-link); font-weight: 600; }
.fund-checks .table-scroll { max-width: 100%; }
.fund-checks td:is(.numeric, .check-date) { font-family: var(--pam-numeric-font); font-variant-numeric: tabular-nums; }
.fund-checks small { display: block; white-space: normal; font-family: var(--pam-font); }
</style>
