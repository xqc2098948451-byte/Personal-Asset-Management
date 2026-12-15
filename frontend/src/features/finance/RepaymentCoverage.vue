<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import { computed } from 'vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import type { ReadTransport } from '../read/resource'
import { useResource } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { readEnvelope } from '../read/contracts'
import { snapshotCurrent, useSnapshotClock } from '../read/display-snapshot'
import { fixedDecimal, reason } from '../read/format'
import { repaymentCoverage } from './coverage'
import { showMinor } from './contracts'

const props = defineProps<{ transport: ReadTransport }>()
const page = useResource(async () => readEnvelope(await props.transport.request('/api/v1/finance/coverage/'), 'asset-read-v1', repaymentCoverage),
  { key: 'finance:coverage', transport: props.transport })
useAutoRefresh(page.refresh, () => page.busy.value)
defineExpose({ refresh: page.refresh })
const envelope = page.value
const data = computed(() => envelope.value?.data)
const snapshot = computed(() => envelope.value?.snapshot ?? null)
const now = useSnapshotClock(() => [snapshot.value])
const snapshotIssue = computed(() => snapshotCurrent(snapshot.value, now.value) ? ''
  : snapshot.value?.state === 'ERROR' ? '偿债预测更新失败' : '偿债预测已过期')
const timestamp = computed(() => snapshot.value?.generated_at ?? envelope.value?.calculated_at)
const timeFormat = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium' })
const generatedAt = computed(() => {
  const date = Date.parse(timestamp.value ?? '')
  return Number.isFinite(date) ? timeFormat.format(date) : null
})

const groupDigits = (value: string) => value.replace(/\B(?=(\d{3})+\.)/g, ',')
const minor = (value: number | string) => maskMoney(groupDigits(showMinor(value)))
const money = (value: number | string) => minor(value) + ' 元'
const payments = computed(() => data.value?.forecast.payments ?? [])
const ready = computed(() => data.value?.forecast.state === 'READY')
const resultStatus = computed(() => ready.value ? '已评估' : payments.value.length ? '部分可评估' : '暂不可评估')
const largestGap = computed(() => {
  let largest = 0n
  for (const row of payments.value) {
    const gap = BigInt(row.shortfall_minor)
    if (gap > largest) largest = gap
  }
  return payments.value.length ? largest.toString() : null
})
const principal = computed(() => data.value?.forecast.outstanding_principal_minor ?? null)
const netAssets = computed(() => data.value?.net_assets.state === 'EVALUATED' ? data.value.net_assets.value : null)
const resultNote = computed(() => {
  switch (data.value?.forecast.reason) {
    case 'CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED': return '请在余额校对中确认本月工资实际到账状态。'
    case 'DCA_CALENDAR_BUDGET_UNKNOWN': return '后续月份的定投预算待确认。表格仅列出有依据的还款期数。'
    case 'FINANCIAL_STATE_UNSET': return '请先核对负债明细和偿债资金来源。'
    case 'FINANCIAL_POLICY_NOT_CAPTURED': return '这次估值未包含偿债预测。'
    default: return ready.value ? (payments.value.length ? '' : '已明确无待偿还期数。')
      : '请核对现金余额、固定生活费、负债、工资、定投计划与日历和债券资料。新设置将在下一估值批次更新。'
  }
})
</script>

<template>
  <section class="repayment-coverage" aria-label="偿债覆盖预测">
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="data && envelope">
      <div v-if="snapshotIssue" class="read-notice snapshot-status" role="status" data-snapshot-warning>
        <strong>{{ snapshotIssue }}，显示上次结果。</strong>
        <span>生成时间（北京） <time :datetime="timestamp">{{ generatedAt }}</time></span>
      </div>
      <div class="coverage-meta">
        <span class="status-badge" :class="{ 'status-ready': ready, 'status-partial': !ready && payments.length }">{{ resultStatus }}</span>
        <span v-if="!snapshotIssue && generatedAt">生成时间（北京） <time :datetime="timestamp">{{ generatedAt }}</time></span>
        <span>估值业务日 <time :datetime="envelope.valuation_date">{{ envelope.valuation_date }}</time></span>
      </div>
      <p v-if="resultNote" class="coverage-note" :class="{ 'coverage-note-warning': !ready }">{{ resultNote }}</p>

      <dl class="coverage-metrics">
        <div><dt>未偿本金</dt><dd>{{ principal === null ? '待核验' : minor(principal) }} <small v-if="principal !== null">元</small></dd></div>
        <div><dt>净资产（扣除未偿本金）</dt><dd>{{ netAssets === null ? '待核验' : maskMoney(groupDigits(fixedDecimal(netAssets))) }} <small v-if="netAssets !== null">元</small></dd></div>
        <div><dt>已评估还款期数</dt><dd>{{ ready || payments.length ? payments.length : '—' }} <small v-if="ready || payments.length">期</small></dd></div>
        <div><dt>已评估最大同日缺口</dt><dd :class="{ shortfall: largestGap !== null && largestGap !== '0' }">{{ largestGap === null ? '—' : minor(largestGap) }} <small v-if="largestGap !== null">元</small></dd></div>
      </dl>

      <template v-if="payments.length">
        <h3>逐期偿还覆盖</h3>
        <div class="table-scroll" role="region" tabindex="0" aria-label="负债偿还覆盖表">
          <table class="payment-table">
            <thead><tr><th scope="col">负债 / 到期日</th><th scope="col">应还本息</th><th scope="col">可用于偿还</th><th scope="col">同日资金缺口</th></tr></thead>
            <tbody>
              <tr v-for="row in payments" :key="row.id + ':' + row.date">
                <th scope="row">{{ row.name }}<small><time :datetime="row.date">{{ row.date }}</time>{{ row.overdue ? '（逾期未结清）' : '' }}</small></th>
                <td>{{ money(row.amount_minor) }}</td>
                <td>{{ money(row.available_before_minor) }}</td>
                <td><strong :class="{ shortfall: BigInt(row.shortfall_minor) > 0n }">{{ money(row.shortfall_minor) }}</strong>
                  <small v-if="row.same_day_count > 1">同日 {{ row.same_day_count }} 笔应还合计 {{ money(row.same_day_total_minor) }}</small></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </template>

    <details class="coverage-basis">
      <summary>预测依据</summary>
      <p v-if="data && netAssets === null">净资产暂不可评估。{{ reason(data.net_assets.not_evaluated_reason) }}。</p>
      <p>按已选资金来源，使用预留后的可用现金、预计工资和债券自然回款。月初预留固定生活费和定投。同日先还后收，多笔到期款共用当日资金缺口。按合同日期预测，实际到账可能顺延。</p>
    </details>
  </section>
</template>

<style scoped>
.coverage-meta, .snapshot-status { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 14px; font-size: 12px; }
.coverage-meta { color: var(--pam-muted); }
.coverage-meta time { color: var(--pam-ink); }
.snapshot-status { margin: 0 0 10px; }
.status-ready { color: var(--pam-link); background: var(--pam-accent-soft); border-color: var(--pam-accent-border); }
.status-partial { color: var(--pam-partial); background: var(--pam-partial-soft); border-color: var(--pam-partial-border); }
.coverage-note { margin: 10px 0 0; font-size: 13px; color: var(--pam-muted); }
.coverage-note-warning { color: var(--pam-warning); }
.coverage-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 14px 0 18px; }
.coverage-metrics > div { min-width: 0; padding: 10px 12px; background: var(--pam-paper); border: 1px solid var(--pam-border-soft); border-radius: var(--pam-radius); }
.coverage-metrics dt, .coverage-metrics small { color: var(--pam-muted); font: 12px/1.55 var(--pam-font); }
.coverage-metrics dd { margin: 4px 0 0; overflow-wrap: anywhere; font: 19px/1.3 Bahnschrift, "Segoe UI", var(--pam-font); font-variant-numeric: tabular-nums; color: var(--pam-ink); }
h3 { font-size: 14px; margin: 0 0 6px; }
.payment-table { width: 100%; min-width: 450px; margin: 0; }
.payment-table :is(th, td) { padding: 9px; text-align: right; vertical-align: middle; }
.payment-table :is(th, td):first-child { text-align: left; overflow-wrap: anywhere; }
.payment-table td { font-variant-numeric: tabular-nums; }
.payment-table td:not(:last-child), .payment-table strong { white-space: nowrap; }
.payment-table small { display: block; margin-top: 3px; color: var(--pam-muted); font-size: 11px; font-weight: 400; }
.coverage-metrics .shortfall, .payment-table .shortfall { color: var(--pam-warning); }
.coverage-basis { margin-top: 12px; padding: 8px 0; }
.coverage-basis summary { width: fit-content; color: var(--pam-link); font-weight: 600; }
.coverage-basis p { margin: 5px 0 0; color: var(--pam-muted); }
@media (max-width: 850px) {
  .coverage-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 620px) {
  .payment-table { min-width: 0; }
  .payment-table :is(th, td) { padding: 8px 4px; overflow-wrap: anywhere; }
  .payment-table td:not(:last-child), .payment-table strong { white-space: normal; }
}
@media (max-width: 430px) {
  .coverage-metrics > div { padding: 8px; }
  .coverage-metrics dd { font-size: 16px; }
}
</style>
