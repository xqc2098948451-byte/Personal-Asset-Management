<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import { computed, inject } from 'vue'
import { routeLocationKey } from 'vue-router'
import ChartPanel from '../../components/ChartPanel.vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import type { ReadTransport } from '../read/resource'
import { problem, useResource } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { readEnvelope } from '../read/contracts'
import { snapshotCurrent, useSnapshotClock } from '../read/display-snapshot'
import { fixedDecimal, reason } from '../read/format'
import { balanceChart, readTimeline, repaymentCoverage } from './coverage'
import { showMinor } from './contracts'

const props = defineProps<{ transport: ReadTransport }>()
const route = inject(routeLocationKey, null)
const page = useResource(async () => {
  const [main, detail] = await Promise.allSettled([
    props.transport.request('/api/v1/finance/coverage/'),
    props.transport.request('/api/v1/finance/coverage/timeline/'),
  ])
  if (main.status === 'rejected') throw main.reason
  const coverage = readEnvelope(main.value, 'asset-read-v1', repaymentCoverage)
  try {
    if (detail.status === 'rejected') throw detail.reason
    return { ...coverage, timeline: readTimeline(coverage, detail.value), issue: '' }
  } catch (error) {
    return { ...coverage, timeline: null, issue: problem(error) }
  }
}, { key: 'finance:coverage:timeline', transport: props.transport })
useAutoRefresh(page.refresh, () => page.busy.value, 60_000, () => !!page.error.value)
defineExpose({ refresh: page.refresh, loaded: computed(() => !!page.value.value) })
const envelope = page.value
const timeline = computed(() => envelope.value?.timeline)
const steps = computed(() => timeline.value?.steps ?? [])
const chart = computed(() => balanceChart(steps.value))
const lowest = computed(() => steps.value.reduce((min, row) =>
  BigInt(row.intraday_after_payment_minor) < BigInt(min) ? row.intraday_after_payment_minor : min,
  steps.value[0]?.intraday_after_payment_minor))
const selected = computed(() => steps.value.find(row => row.date === route?.query.date))
const ordered = computed(() => selected.value ? [selected.value, ...steps.value.filter(row => row !== selected.value)] : steps.value)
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
const nextValuation = '本次估值缺少预测依据，请在下次估值后查看。'
const checkCash = '请核对现金账户余额和实际收支记录。'
const checkBudget = '请核对固定支出预算和本月已付金额。'
const timelineReasons: Record<string, string> = {
  BUDGET_CASH_OR_BOND_INPUT_UNSET: '请核对还款计划、支出和定投预算，并补齐纳入预测的现金、工资或债券资料。',
  FINANCIAL_STATE_UNSET: '请先核对负债明细和偿债资金来源。',
  FINANCIAL_STATE_NOT_CAPTURED: nextValuation,
  FINANCIAL_POLICY_NOT_CAPTURED: nextValuation,
  FORECAST_POLICY_UNSUPPORTED: '本次估值使用旧版预测规则，请查看最新估值。',
  FORECAST_INPUTS_INVALID: '预测资料有误，请核对还款计划和资金来源。',
  FORECAST_MISMATCH: '重算结果与本次估值不一致，请刷新后核对。',
  BUDGET_NOT_CAPTURED: nextValuation,
  BOND_INPUTS_NOT_CAPTURED: '本次估值缺少债券资料，请核对持仓后等待下次估值。',
  BOND_CONFIRMATION_MISSING: '请先确认本期债券持仓。',
  BOND_TERMS_UNAVAILABLE: '债券还本付息资料不全，请核对到期日和付息安排。',
  CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED: '请在余额校对中确认本月工资是否到账。',
  SALARY_INPUTS_UNSET: '请补齐工资金额和发薪日。',
  LIABILITIES_UNCONFIRMED: '请确认负债和还款计划。',
  DCA_CALENDAR_BUDGET_UNKNOWN: '部分月份的定投扣款尚不确定，请核对计划和交易日历。',
  DCA_BUDGET_UNSET: '请核对定投计划和本月剩余扣款。',
  EXPENSE_BUDGET_UNAVAILABLE: checkBudget,
  EXPENSE_BUDGET_UNSET: checkBudget,
  CASH_BASELINE_UNSET: '请先在现金页校对账户余额。',
  CASH_CONFIRMATION_MISSING: '请先确认本期现金余额。',
  CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED: '请核对待确认的实际扣款。',
  CASH_RECONCILIATION_NOT_CAPTURED: nextValuation,
  EXPENSE_POLICY_UNSUPPORTED: nextValuation,
  CASHFLOW_INVALID: checkCash,
  CHECKPOINT_MISMATCH: checkCash,
  CASH_BRIDGE_MISMATCH: checkCash,
  BRIDGE_INPUTS_MISSING: checkCash,
  CLOSURE_NOT_CAPTURED: nextValuation,
  CLOSURE_EVIDENCE_MISSING: checkCash,
  CASHFLOW_NOT_CAPTURED: nextValuation,
}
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

      <section id="repayment-timeline" aria-label="偿债余额时间轴">
        <h3>偿债余额时间轴</h3>
        <p v-if="envelope.issue" class="read-error">时间轴读取失败 · {{ envelope.issue }} <button type="button" @click="page.refresh">重试</button></p>
        <template v-else-if="timeline">
          <p v-if="timeline.state !== 'READY'" class="coverage-note-warning">
            {{ timeline.state === 'PARTIAL' ? '部分可评估' : '暂不可评估' }}
            <template v-if="timeline.first_unknown_month"> · 自 {{ timeline.first_unknown_month }} 起缺少依据</template>
            · {{ timelineReasons[timeline.reason ?? ''] ?? '请核对偿债资料，待估值更新后再查看。' }}
          </p>
          <p class="coverage-note">按事件日先预留、再还款、最后计入工资及净回款。
            <span v-if="timeline.include_cash === false">未纳入现金和工资。</span>
            <span v-if="timeline.include_bonds === false">未纳入债券。</span>
          </p>
          <template v-if="steps.length">
            <dl class="coverage-metrics">
              <div><dt>最低日内还款后余额</dt><dd :class="{ shortfall: BigInt(lowest) < 0n }">{{ money(lowest) }}</dd></div>
              <div><dt>末次日终余额</dt><dd>{{ money(steps[steps.length - 1].closing_minor) }}</dd></div>
            </dl>
            <ChartPanel :chart="chart" kind="step" compact :height="240" :show-data-table="false" />
            <h3>每日资金来源（元）</h3>
            <p v-if="route?.query.date && !selected">指定日期不在已评估事件日内。</p>
            <p v-else-if="selected">指定日期已置顶{{ route?.query.bond && !selected.bonds.some(b => b.code === route?.query.bond) ? '，当天未纳入指定债券' : '' }}</p>
            <div class="table-scroll sources" role="region" aria-label="每日资金来源" tabindex="0">
              <table class="source-table">
                <thead><tr><th>日期 / 明细</th><th>期初</th><th>还款后</th><th>缺口</th><th>日终</th></tr></thead>
                <tbody><tr v-for="row in ordered" :key="row.date" :class="{ selected: row === selected }">
                  <th scope="row">
                    <details :open="row === selected"><summary>{{ row.date }}</summary>
                      <small>固定预留 {{ minor(row.fixed_reserve_minor) }} · 定投预留 {{ minor(row.dca_reserve_minor) }}</small>
                      <small>还款 {{ minor(row.payment_minor) }}</small>
                      <small v-for="p in row.payments" :key="p.id + p.date"><span class="payment-name" :title="p.name">{{ p.name }}</span> {{ minor(p.amount_minor) }}</small>
                      <small>工资 {{ minor(row.salary_minor) }} · 债券净回款 {{ minor(row.net_bond_minor) }}</small>
                      <small v-for="(b, i) in row.bonds" :key="i" :class="{ matched: row === selected && b.code && b.code === route?.query.bond }">
                        {{ b.code || '未提供代码' }} · 应收 {{ minor(b.gross_minor) }} · 已结算 {{ minor(b.settled_minor) }} · 净额 {{ minor(b.net_minor) }}
                      </small>
                    </details>
                  </th>
                  <td data-label="期初">{{ minor(row.opening_minor) }}</td><td data-label="还款后">{{ minor(row.intraday_after_payment_minor) }}</td>
                  <td data-label="缺口" :class="{ shortfall: BigInt(row.shortfall_minor) > 0n }">{{ minor(row.shortfall_minor) }}</td><td data-label="日终">{{ minor(row.closing_minor) }}</td>
                </tr></tbody>
              </table>
            </div>
          </template>
          <p v-else-if="timeline.state === 'READY'">暂无预测事件。</p>
        </template>
      </section>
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
.payment-name { display:inline-block; max-width:70%; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-size:12.5px; font-weight:500; vertical-align:bottom; }
.source-table summary { font-size:12px; font-weight:600; margin-bottom:4px; }

#repayment-timeline { scroll-margin-top: 84px; margin-bottom: 18px; overflow-wrap: anywhere; }
#repayment-timeline .chart-panel { margin-bottom: 14px; min-width: 0; }
.sources { max-height: 420px; overflow: auto; }
.sources .source-table { width: 100%; min-width: 0; font-variant-numeric: tabular-nums; }
.source-table :is(th, td) { text-align: right; padding: 9px; }
.source-table th:first-child { text-align: left; }
.source-table small { display: block; margin-top: 4px; color: var(--pam-muted); font-weight: 400; }
.source-table .shortfall { color: var(--pam-warning); }
@media (max-width: 650px) {
  .source-table, .source-table tbody { display: block; }
  .source-table thead { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden; }
  .source-table tbody tr { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); border-radius: var(--pam-radius); padding: 0 8px; }
  .source-table tbody th { grid-column: 1 / -1; white-space: normal; }
  .source-table td { text-align: left; white-space: normal; }
  .source-table td::before { content: attr(data-label); display: block; color: var(--pam-muted); font-size: 12px; }
}
.sources summary { color: var(--pam-link); cursor: pointer; }
.sources .selected { background: var(--pam-accent-soft); }
.sources small.matched { color: var(--pam-link); font-weight: 700; text-decoration: underline; }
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
