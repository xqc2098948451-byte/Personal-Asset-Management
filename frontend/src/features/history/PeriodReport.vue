<script setup lang="ts">
import { computed } from 'vue'
import ChartPanel from '../../components/ChartPanel.vue'
import type { ChartData } from '../../api/types'
import type { ChartKind } from '../../charts/options'
import type { Detail, Snapshot } from './contracts'
import { frozenPositions, grossShare, historyMetric, months, reportDifference, reportMoney, reportOf, reportSum, trend } from './presentation'
import { label, percent } from '../read/format'

const props = defineProps<{ detail: Detail }>()
const report = computed(() => reportOf(props.detail))
const review = computed(() => props.detail.review)
const scopeNames = { equity: '股票基金', bond: '债券', gold: '黄金基金', cash: '现金' }
const movementNames: Record<string,string> = { SALARY: '工资到账', INCOME: '其他收入', EXPENSE: '实际支出', INVESTMENT_BUY: '投资买入', INVESTMENT_SELL: '投资卖出', BOND_COUPON: '债券票息', BOND_REDEMPTION: '债券还本' }
const fields = { gross: '总资产', debt: '未偿本金', net: '净资产' } as const
function balances(snapshot: Snapshot | null) {
  const gross = historyMetric(snapshot, 'allocation.personal_total'), net = historyMetric(snapshot, 'finance.net_assets')
  return { gross, debt: reportDifference(gross, net), net }
}
const points = computed(() => months(props.detail).map(row => ({ ...row, ...balances(row.snapshot) })))
const last = computed(() => points.value.at(-1))
const closing = computed(() => {
  if (!review.value) return last.value ?? { gross: null, debt: null, net: null }
  const gross = review.value.totals.gross.closing, net = review.value.totals.net.closing
  return { gross, net, debt: reportDifference(gross, net) }
})
const change = computed(() => {
  const gross = review.value?.totals.gross.change ?? null, net = review.value?.totals.net.change ?? null
  return { gross, net, debt: reportDifference(gross, net) }
})
const assets = computed(() => review.value?.assets ?? (Object.keys(scopeNames) as Array<keyof typeof scopeNames>).map(scope => ({
  scope, opening: null, closing: historyMetric(last.value?.snapshot ?? null, scope === 'cash' ? 'cashflow.balance' : 'allocation.' + scope),
  change: null, target: null, strategy_weight: null, status: null,
})))
const cash = computed(() => assets.value.find(row => row.scope === 'cash'))
const reconciliation = computed(() => {
  const data = review.value
  if (!data || !(data.pending_investment || data.simulated_pending_investment || data.cash_reconciliation)) return null
  const total = (key: 'opening' | 'closing' | 'change') => reportSum([
    ...assets.value.map(row => row[key]), data.pending_investment?.[key], data.cash_reconciliation?.[key],
  ])
  const { closing, change } = data.totals.gross
  return [
    { name: '在途定投（计入总资产）', amounts: data.pending_investment, pending: true },
    { name: '配置现金与账本现金差额', amounts: data.cash_reconciliation },
    { name: '资产明细加总', amounts: { opening: total('opening'), closing: total('closing'), change: total('change') } },
    { name: '冻结总资产', amounts: { opening: reportDifference(closing, change), closing, change } },
    { name: '模拟定投在途（供核对）', amounts: data.simulated_pending_investment },
  ]
})
const positions = computed(() => frozenPositions(last.value?.snapshot ?? null))
function direction(value: string | null) {
  if (value === null) return null
  return /^-?0(?:\.0+)?$/.test(value) ? 0 : value.startsWith('-') ? -1 : 1
}
function signedMoney(value: string | null | undefined) {
  const printed = reportMoney(value)
  return value != null && direction(value) === 1 && printed !== '0.00' ? '+' + printed : printed
}
function judgment(row: typeof assets.value[number]) {
  if (row.scope === 'cash') {
    const move = direction(row.change)
    return move === null ? '现金变动待核对' : move === 0 ? '现金余额持平' : move > 0 ? '现金余额增加' : '现金余额减少'
  }
  const current = row.strategy_weight, low = row.target?.lower, high = row.target?.upper
  if (current == null || low == null || high == null) return '配置评价待核对'
  if (direction(reportDifference(current, low)) === -1) return '低于目标'
  if (direction(reportDifference(current, high)) === 1) return '高于目标'
  return '处于目标区间'
}
const visual = computed<{ kind: ChartKind; chart: ChartData } | null>(() => {
  const historicalTrend = trend(props.detail)
  if (report.value && points.value.length > 1 && historicalTrend.series.some(series => series.values.some(value => value !== null))) {
    return { kind: 'line', chart: { ...historicalTrend, title: '月末资产走势' } }
  }
  const scopes = Object.keys(scopeNames) as Array<keyof typeof scopeNames>
  const dates = scopes.map(scope => scopeNames[scope])
  const rows = scopes.map(scope => assets.value.find(row => row.scope === scope))
  const opening = rows.map(row => row?.opening ?? null), closing = rows.map(row => row?.closing ?? null)
  if (opening.some((value, index) => value !== null && closing[index] !== null)) {
    return { kind: 'bar', chart: { ...historicalTrend, dates, title: '期末资产比较',
      description: '各资产类别的上期末与本期末余额，缺失值留空。',
      series: [{ name: '上期末', values: opening }, { name: '本期末', values: closing }],
    } }
  }
  if (closing.some(value => value === null || Number(value) < 0) || !closing.some(value => Number(value) > 0)) return null
  return { kind: 'donut', chart: { ...historicalTrend, dates, title: '本期末资产构成',
    description: '按四类资产的期末余额计算构成。',
    series: [{ name: '本期末', values: closing }],
  } }
})
</script>

<template>
  <div class="period-report">
    <p class="period-meta" v-if="report">期末估值 {{ (review ? review.closing_date : last?.snapshot?.publication?.valuation_date) ?? '未提供' }} · 月度原件 {{ report.present_snapshot_count }} / {{ report.expected_snapshot_count }} · {{ report.coverage_status === 'COMPLETE' ? '覆盖完整' : '部分覆盖' }}</p>
    <p class="period-meta" v-else>估值业务日 {{ review?.opening_date ?? '期初未提供' }} → {{ (review ? review.closing_date : last?.snapshot?.publication?.valuation_date) ?? '期末未提供' }}</p>
    <dl class="report-balances">
      <div v-for="(name, key) in fields" :key="key"><dt>{{ name }}</dt><dd>{{ reportMoney(closing[key]) }} <small>元</small></dd>
        <dd class="report-change">{{ report ? '较上期末' : '较上月末' }} {{ signedMoney(change[key]) }} 元</dd></div>
    </dl>
    <ChartPanel v-if="visual" class="report-chart" :chart="visual.chart" :kind="visual.kind" :show-data-table="false" />
    <p v-else class="period-meta">暂无足够的已评估数据绘制图表。</p>
    <section class="report-section">
      <h3>资产变化</h3>
      <div class="table-scroll" tabindex="0"><table :aria-label="report ? '报告期资产变化' : '月度资产变化'"><thead><tr><th>类别</th><th>上期末（元）</th><th>本期末（元）</th><th>变动（元）</th><th v-if="report">占总资产 / 期末评价</th></tr></thead><tbody>
        <tr v-for="row in assets" :key="row.scope">
          <th scope="row">{{ scopeNames[row.scope] }}</th><td>{{ reportMoney(row.opening) }}</td><td>{{ reportMoney(row.closing) }}</td><td>{{ signedMoney(row.change) }}</td>
          <td v-if="report">{{ grossShare(row.closing, closing.gross) ?? '—' }} · {{ judgment(row) }}
            <small class="basis-date"><template v-if="row.strategy_weight != null">投资资产占比 {{ percent(row.strategy_weight, 2) }}%</template><template v-if="row.target?.lower != null && row.target?.upper != null"> · 目标 {{ percent(row.target.lower) }}–{{ percent(row.target.upper) }}%</template><template v-if="row.status"> · {{ label(row.status) }}</template></small>
          </td>
        </tr>
      </tbody></table></div>
    </section>
    <section class="report-section">
      <h3>资金变化</h3>
      <div class="table-scroll"><table aria-label="报告期资金变化"><thead><tr><th>项目</th><th>金额（元）</th></tr></thead><tbody>
        <tr><th>{{ report ? '期初现金' : '上月末现金' }}</th><td>{{ reportMoney(cash?.opening) }}</td></tr>
        <tr v-for="(value,key) in review?.cash_movements" :key="key"><th>{{ movementNames[key] ?? key }}</th><td>{{ signedMoney(value) }}</td></tr>
        <tr v-if="review?.cash_movements == null"><th>实际收付</th><td>当期缺少冻结流水</td></tr>
        <tr v-if="direction(review?.unexplained_cash_change ?? null) !== 0"><th>待核对差额</th><td>{{ signedMoney(review?.unexplained_cash_change) }}</td></tr>
        <tr><th>{{ report ? '期间现金净变动' : '本月现金净变动' }}</th><td>{{ signedMoney(cash?.change) }}</td></tr><tr><th>{{ report ? '期末现金（账本）' : '本月末现金（账本）' }}</th><td>{{ reportMoney(cash?.closing) }}</td></tr>
      </tbody></table></div>
    </section>
    <details v-if="reconciliation" class="report-section">
      <summary>在途定投与总资产核对</summary>
      <p class="period-meta">资产明细加总包含股票、债券、黄金、账本现金、计入总资产的在途定投及现金口径差额。</p>
      <div class="table-scroll"><table aria-label="总资产核对"><thead><tr><th scope="col">项目</th><th scope="col">期初（元）</th><th scope="col">期末（元）</th><th scope="col">变动（元）</th></tr></thead><tbody>
        <tr v-for="row in reconciliation" :key="row.name" :data-pending-investment="row.pending ? '' : undefined">
          <th scope="row">{{ row.name }}</th><td>{{ reportMoney(row.amounts?.opening) }}</td>
          <td>{{ reportMoney(row.amounts?.closing) }}</td><td>{{ signedMoney(row.amounts?.change) }}</td>
        </tr>
      </tbody></table></div>
    </details>
    <details v-if="report" class="report-section"><summary>月度数值与覆盖</summary>
      <div class="table-scroll" aria-label="月度数值表" tabindex="0"><table><thead><tr><th>月份</th><th v-for="name in fields" :key="name">{{ name }}（元）</th></tr></thead><tbody>
        <tr v-for="row in points" :key="row.period"><th>{{ row.period }} {{ row.snapshot ? '' : '· 缺月' }}</th><td v-for="(_,key) in fields" :key="key">{{ reportMoney(row[key]) }}</td></tr>
      </tbody></table></div>
    </details>
    <details v-if="!report" class="report-section"><summary>月末持仓、现金与负债</summary>
      <div v-if="positions.length" class="table-scroll"><table aria-label="月末持仓与现金"><thead><tr><th>持仓或账户</th><th>金额依据 / 业务日</th><th>市值或余额（元）</th></tr></thead><tbody>
        <tr v-for="row in positions" :key="row.id"><th scope="row">{{ row.name }}</th><td>{{ row.basis }}<small class="basis-date">{{ row.date ?? '日期未提供' }}</small></td><td>{{ reportMoney(row.amount) }}</td></tr>
      </tbody></table></div><p v-else class="period-meta">未提供月末持仓与账户明细。</p>
      <div v-if="review?.liabilities?.length" class="table-scroll"><table aria-label="月末负债本金"><thead><tr><th>负债</th><th>未偿本金（元）</th></tr></thead><tbody>
        <tr v-for="(debt, i) in review.liabilities" :key="i"><th scope="row">{{ debt.name }}</th><td>{{ reportMoney(debt.principal) }}</td></tr>
      </tbody></table></div><p v-else class="period-meta">{{ review?.liabilities ? '已确认无负债。' : '本期原件未确认负债。' }}</p>
    </details>
    <p class="period-meta">净资产变动包含外部收支和负债变化，投资收益需单独核算。</p>
  </div>
</template>

<style scoped>
.period-meta,.report-change { color:var(--pam-muted); font-size:12px; margin:6px 0 12px; }
.report-balances { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%, 190px),1fr)); gap:8px; margin:16px 0; }
.report-balances > div { min-width:0;padding:10px 12px;border:1px solid var(--pam-glass-border);border-radius:var(--pam-radius);background:var(--pam-glass-surface); }
.report-balances dt { font-size:12px;color:var(--pam-muted); }
.report-balances dd { margin:4px 0 0;font-size:clamp(16px,2.3vw,24px);font-variant-numeric:tabular-nums;white-space:nowrap;overflow-x:auto; }
.report-balances dd small,.report-balances dd.report-change { display:inline;font-size:12px; }
.report-balances dd.report-change { display:block; }
.period-report .report-chart { min-width:0;margin:0;padding:12px;border:1px solid var(--pam-glass-border);background:var(--pam-glass-surface);box-shadow:none; }
.report-section { margin:21px 0 0;padding-top:15px;border-top:1px solid var(--pam-border); }
.report-section h3,.report-section summary { margin:0;font-weight:650;font-size:14px; }
.basis-date { display:block;color:var(--pam-muted);font-size:11px; }
.period-report table { margin:7px 0 0;min-width:0; }
.period-report th,.period-report td { padding:9px 3px;background:transparent; }
.period-report th:not(:first-child),.period-report td { text-align:right; }
</style>
