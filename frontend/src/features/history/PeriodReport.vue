<script setup lang="ts">
import { computed, ref } from 'vue'
import ChartPanel from '../../components/ChartPanel.vue'
import AssetTrendControls from '../../components/AssetTrendControls.vue'
import type { PeriodChartData } from '../../charts/options'
import type { Detail, Snapshot } from './contracts'
import { wealthBridge, frozenPositions, grossShare, historyMetric, months, reportDifference, reportMoney, reportOf, reportSum, trend } from './presentation'
import { privacyMode } from '../theme/privacy'
import { assetTrend } from '../overview/trend'
import type { AssetCategory } from '../read/daily-assets'

const props = defineProps<{ detail: Detail }>()
const report = computed(() => reportOf(props.detail))
const review = computed(() => props.detail.review)
const dailyCategory = ref<AssetCategory>('net_worth')
const dailyTrend = computed(() => ({
  ...assetTrend('日度资产走势', dailyCategory.value, review.value?.daily_series ?? []),
  appearance: 'period-report' as const,
}))
const scopeNames = { equity: '股票基金', bond: '债券', gold: '黄金基金', cash: '现金' }
const scopes = Object.keys(scopeNames) as Array<keyof typeof scopeNames>
const movementNames: Record<string,string> = { SALARY: '工资到账', INCOME: '其他收入', EXPENSE: '实际支出', INVESTMENT_BUY: '投资买入', INVESTMENT_SELL: '投资卖出', BOND_COUPON: '债券票息', BOND_REDEMPTION: '债券还本' }
const fields = { gross: '总资产', debt: '未偿本金', net: '净资产' } as const
function balances(snapshot: Snapshot | null) {
  const gross = historyMetric(snapshot, 'allocation.personal_total'), net = historyMetric(snapshot, 'finance.net_assets')
  return { gross, debt: reportDifference(gross, net), net }
}
const points = computed(() => months(props.detail).map(row => ({ ...row, ...balances(row.snapshot) })))
// Keep missing dates as breaks in the frozen series.
const pulse = computed(() => {
  const daily = review.value?.daily_series
  const values = daily?.length ? daily.map(row => row.net_worth) : points.value.map(row => row.net)
  const amounts = values.flatMap(v => v == null ? [] : [Number(v)])
  if (privacyMode.value || amounts.length < 2) return ''
  const low = Math.min(...amounts), range = Math.max(...amounts) - low
  return values.map((v, i) => {
    if (v == null) return ''
    const y = range ? 68 - 60 * (Number(v) - low) / range : 38
    return (values[i - 1] == null ? 'M' : 'L') + (300 * i / (values.length - 1)) + ' ' + y
  }).join(' ')
})
const last = computed(() => points.value.at(-1))
const valuationDate = computed(() => review.value ? review.value.closing_date : last.value?.snapshot?.publication?.valuation_date)
const closing = computed(() => {
  if (!review.value) return last.value ?? { gross: null, debt: null, net: null }
  const gross = review.value.totals.gross.closing, net = review.value.totals.net.closing
  return { gross, net, debt: reportDifference(gross, net) }
})
const change = computed(() => {
  const gross = review.value?.totals.gross.change ?? null, net = review.value?.totals.net.change ?? null
  return { gross, net, debt: reportDifference(gross, net) }
})
const assets = computed(() => scopes.map(scope => {
  const row = review.value?.assets.find(row => row.scope === scope)
  return {
    scope, opening: row?.opening ?? null, change: row?.change ?? null,
    closing: review.value ? row?.closing ?? null
      : historyMetric(last.value?.snapshot ?? null, scope === 'cash' ? 'cashflow.balance' : 'allocation.' + scope),
  }
}))
const bridge = computed(() => wealthBridge(review.value))
const layers = computed(() => {
  const { layer1:a, layer2:b, layer3:c } = bridge.value
  return [
    { title:'① 净资产变动 = 总资产变动 + 负债影响', rows:[
      { label:'期初净资产', value:reportDifference(closing.value.net,a.net_change) },
      { label:'总资产变动', value:a.gross_change }, { label:'负债本金变化（减少为正）', value:a.debt_impact },
      { label:'净资产变动', value:a.net_change }, { label:'期末净资产', value:closing.value.net }] },
    { title:'② 总资产变动明细', rows:[
      ...b.assets.map(row => ({ label:scopeNames[row.scope], value:row.change })),
      { label:'真实在途定投', value:b.pending_investment_change }, { label:'现金口径差额', value:b.cash_reconciliation_change },
      { label:'真实变动合计', value:b.real_sum }] },
    { title:'③ 账本现金变动 = F + I + R', rows:[
      { label:'净外部流入', value:c.external_flow_F }, { label:'内部收付 I', value:c.internal_flow_I },
      { label:'待核对差额 R', value:c.residual_R }] },
  ]
})
const cash = computed(() => assets.value.find(row => row.scope === 'cash'))
const hasCashComparison = computed(() => cash.value?.opening != null || review.value?.cash_movements != null)
const reconciliation = computed(() => {
  const data = review.value
  if (!data || !(data.pending_investment || data.simulated_pending_investment || data.cash_reconciliation)) return null
  const total = (key: 'opening' | 'closing' | 'change') => reportSum([
    ...data.assets.map(row => row[key]), data.pending_investment?.[key], data.cash_reconciliation?.[key],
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
  return value != null && direction(value) === 1 && printed !== '****' && printed !== '0.00' ? '+' + printed : printed
}
function delta(value: string | null) {
  const move = direction(value)
  if (move === null) return null
  const presentation = { [-1]: { icon: '↓', tone: 'loss' }, 0: { icon: '→', tone: 'flat' }, 1: { icon: '↑', tone: 'gain' } }
  return { ...presentation[move], amount: signedMoney(value) }
}
const balanceItems = computed(() => [
  { key: 'opening', name: '期初净资产', amount: reportMoney(reportDifference(closing.value.net, change.value.net)) },
  { key: 'net', name: '期末净资产', amount: reportMoney(closing.value.net) },
  { key: 'change', name: '净变动', amount: signedMoney(change.value.net), delta: delta(change.value.net) },
])
const attribution = computed(() => {
  const { layer1, layer2 } = bridge.value
  const investments = layer2.assets.filter(row => row.scope !== 'cash')
  const other = reportDifference(layer1.net_change, reportSum(investments.map(row => row.change)))
  return [
    ...investments.map(row => ({ label: scopeNames[row.scope].replace('基金', ''), value: row.change })),
    { label: '净收支与其它', value: other },
    { label: '合计', value: layer1.net_change },
  ]
})
const assetItems = computed(() => assets.value.map(row => ({
  ...row, name: scopeNames[row.scope], color: 'var(--pam-' + row.scope + ')',
  share: grossShare(row.closing, closing.value.gross), delta: delta(row.change),
})))
const hasAssetDeltas = computed(() => assetItems.value.some(row => row.delta !== null))
const chartBase = computed<PeriodChartData>(() => ({ ...trend(props.detail), appearance: 'period-report' }))
const composition = computed(() => {
  const values = assets.value.map(row => row.closing)
  if (values.some(value => value === null || Number(value) < 0) || !values.some(value => Number(value) > 0)) return null
  const total = reportSum(values)
  return assetItems.value.map(item => ({ color: item.color, name: item.name, share: grossShare(item.closing, total) }))
})
const visual = computed<{ kind: 'line' | 'bar'; chart: PeriodChartData } | null>(() => {
  const historicalTrend = chartBase.value
  if (report.value && points.value.length > 1 && historicalTrend.series.some(series => series.values.some(value => value !== null))) {
    return { kind: 'line', chart: { ...historicalTrend, title: '月末资产走势' } }
  }
  const opening = assets.value.map(row => row.opening), closing = assets.value.map(row => row.closing)
  if (opening.some((value, index) => value !== null && closing[index] !== null)) {
    return { kind: 'bar', chart: { ...historicalTrend, dates: scopes.map(scope => scopeNames[scope]), title: '期末资产比较',
      description: '各资产类别的上期末与本期末余额，缺失值留空。',
      series: [{ name: '上期末', values: opening }, { name: '本期末', values: closing }],
    } }
  }
  return null
})
</script>

<template>
  <div class="period-report">
    <header class="period-header">
      <slot name="title" />
      <dl class="report-meta">
        <div><dt>估值业务日</dt><dd><template v-if="review?.opening_date"><time :datetime="review.opening_date">{{ review.opening_date }}</time> 至 </template><time v-if="valuationDate" :datetime="valuationDate">{{ valuationDate }}</time><template v-else>未提供</template></dd></div>
        <div><dt>口径</dt><dd>{{ detail.mode === 'ORIGINAL' ? '冻结原件' : '已更正视图' }}</dd></div>
        <div v-if="report"><dt>月度原件</dt><dd>{{ report.present_snapshot_count }} / {{ report.expected_snapshot_count }} · {{ report.coverage_status === 'COMPLETE' ? '覆盖完整' : '部分覆盖' }}</dd></div>
      </dl>
    </header>
    <div class="pulse-card">
    <dl class="report-balances">
      <div v-for="item in balanceItems" :key="item.key" :class="{ 'report-net': item.key === 'net' }">
        <dt>{{ item.name }}</dt>
        <dd v-if="item.delta" class="balance-value"><span class="delta-badge" :class="item.delta.tone"><span aria-hidden="true">{{ item.delta.icon }}</span> {{ item.delta.amount }} 元</span></dd>
        <dd v-else class="balance-value">{{ item.amount }} <small v-if="item.amount !== '—'">元</small></dd>
        <dd v-if="item.key === 'net' && !review?.opening_date" class="balance-context"><span class="baseline-badge">首期基线</span></dd>
      </div>
    </dl>
    <figure class="pulse-plot">
      <figcaption>净资产走势 · {{ review?.daily_series?.length ? '日度' : '月末' }}</figcaption>
      <svg v-if="pulse" viewBox="0 0 300 76" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 8H300 M0 38H300 M0 68H300" stroke="var(--pam-border-soft)" />
        <path :d="pulse" fill="none" stroke="var(--pam-accent)" stroke-width="2" vector-effect="non-scaling-stroke" />
      </svg>
      <p v-else>{{ privacyMode ? '****' : '暂无连续净资产记录' }}</p>
    </figure>
    </div>
    <div class="period-analysis">
    <slot name="changes" />
    <section class="report-section report-composition" aria-label="期末资产构成">
      <h3>期末资产构成</h3>
      <div class="composition-layout">
        <div v-if="composition" role="img" class="composition-strip" aria-label="四类资产构成图，按四类资产期末余额占比绘制">
          <span v-for="asset in composition" :key="asset.name" :style="{ width: asset.share ?? '0%', background: asset.color }" />
        </div>
        <p v-else class="composition-empty">四类资产余额不足以绘制构成图。</p>
        <div class="asset-breakdown blotter-tbl" :class="{ 'has-asset-deltas': hasAssetDeltas }">
          <div class="asset-breakdown-head" aria-hidden="true"><span>类别</span><span>占总资产</span><span>期末金额（元）</span><span v-if="hasAssetDeltas">较期初（元）</span></div>
          <ul class="hair-list" aria-label="期末资产明细">
            <li class="ledger-row" v-for="row in assetItems" :key="row.scope">
              <span class="asset-name"><i aria-hidden="true" :style="{ backgroundColor: row.color }" />{{ row.name }}</span>
              <span class="asset-share"><span class="visually-hidden">占总资产 </span>{{ row.share ?? '—' }}</span>
              <span class="asset-amount"><span class="visually-hidden">期末金额（元） </span>{{ reportMoney(row.closing) }}</span>
              <span v-if="row.delta" class="delta-badge" :class="row.delta.tone"><span class="visually-hidden">较期初（元） </span><span aria-hidden="true">{{ row.delta.icon }}</span> {{ row.delta.amount }}</span>
            </li>
          </ul>
        </div>
      </div>
    </section>
    <section v-if="dailyTrend.dates.length" class="report-section" aria-label="日度资产走势">
      <AssetTrendControls v-model="dailyCategory" />
      <ChartPanel class="report-chart report-trend" :chart="dailyTrend" :show-data-table="false" :height="220" />
    </section>
    <section class="report-section attribution">
      <h3>本期净资产变化归因</h3>
      <p v-if="layers.some(layer => layer.rows.some(row => row.value === null))" class="period-meta">部分依据缺失，缺项不按零计算。</p>
      <dl class="bridge-summary"><div v-for="row in attribution" :key="row.label">
        <dt>{{ row.label }}</dt><dd :class="delta(row.value)?.tone">{{ signedMoney(row.value) }}</dd>
      </div></dl>
      <details><summary>核对变动明细 · 单位元</summary>
      <p>股票、债券、黄金按期末与期初余额之差列示，包含买卖变动。净收支与其它为净资产变动扣除上述三项后的差额，包含现金、在途和负债影响。</p>
      <p>期末总资产 {{ reportMoney(closing.gross) }} 元 · 未偿本金 {{ reportMoney(closing.debt) }} 元</p>
      <template v-for="(layer,index) in layers" :key="layer.title">
        <h4>{{ layer.title }}</h4>
        <dl v-if="index === 0"><div v-for="(row,i) in layer.rows" :key="row.label">
          <dt>{{ row.label }}</dt><dd>{{ i===0 || i===4 ? reportMoney(row.value) : signedMoney(row.value) }}</dd>
        </div></dl>
        <ul v-else class="bridge-items"><li v-for="row in layer.rows" :key="row.label">
          <small>{{ row.label }}</small><strong>{{ signedMoney(row.value) }}</strong>
        </li></ul>
        <small v-if="index === 1">模拟在途变动 {{ signedMoney(bridge.layer2.simulated_pending_investment_change) }} 元，仅供核对，不计入合计。</small>
      </template>
      <small>单位为元。F 是工资等收入减支出，I 是投资买卖、票息和还本带来的现金净变动，R 是待核对的差额，不能当作投资收益。</small>
      </details>
    </section>
    <ChartPanel v-if="visual" class="report-chart report-trend" :chart="visual.chart" :kind="visual.kind" :show-data-table="false" :height="220" />
    <section v-if="hasCashComparison" class="report-section">
      <h3>资金变化</h3>
      <div class="table-scroll"><table aria-label="报告期资金变化"><thead><tr><th>项目</th><th>金额（元）</th></tr></thead><tbody>
        <tr><th>{{ report ? '期初现金' : '上月末现金' }}</th><td>{{ reportMoney(cash?.opening) }}</td></tr>
        <tr v-for="(value,key) in bridge.layer3.movements" :key="key"><th>{{ movementNames[key] ?? key }}</th><td>{{ signedMoney(value) }}</td></tr>
        <tr v-if="review?.cash_movements == null"><th>实际收付</th><td>当期缺少冻结流水</td></tr>
        <tr v-if="direction(review?.unexplained_cash_change ?? null) !== 0"><th>待核对差额</th><td>{{ signedMoney(review?.unexplained_cash_change) }}</td></tr>
        <tr><th>{{ report ? '期间现金净变动' : '本月现金净变动' }}</th><td>{{ signedMoney(cash?.change) }}</td></tr><tr><th>{{ report ? '期末现金（账本）' : '本月末现金（账本）' }}</th><td>{{ reportMoney(cash?.closing) }}</td></tr>
      </tbody></table></div>
    </section>
    <p v-else class="report-section period-meta">资金变化暂缺期初现金及冻结流水。</p>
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
  </div>
</template>

<style scoped>
.period-report { min-width:0; font-variant-numeric:tabular-nums; }
.period-report .attribution { margin-bottom:14px; }
.report-meta > div, .report-balances > div, .attribution dl > div, .period-report .report-trend {
  background:var(--pam-glass-inset);
  border:1px solid var(--pam-border-soft);
  box-shadow:var(--pam-glass-rim);
}
.bridge-items { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr)); gap:6px 16px; padding:0; margin:8px 0; }
.bridge-items li { display:flex; align-items:baseline; justify-content:space-between; gap:6px; border-bottom:1px solid var(--pam-border-soft); padding:5px 0; font-size:13px; overflow-wrap:anywhere; }
.attribution h4 { margin:14px 0 0; font-size:13px; }
.attribution dl { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:8px; margin:10px 0; }
.attribution dl > div { display:flex; flex-direction:column; justify-content:space-between; padding:10px; border-radius:var(--pam-control-radius); }
.attribution dl > :is(:first-child,:last-child) { background:var(--pam-accent-soft); }
.attribution dt,.attribution small { color:var(--pam-muted);font-size:12px; }
.attribution dd { margin:4px 0 0;font-weight:600;overflow-wrap:anywhere;font-family:var(--pam-numeric-font);font-variant-numeric:tabular-nums; }
.period-meta { color:var(--pam-muted);font-size:12px;margin:6px 0 12px; }
.period-header { display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;margin-bottom:14px; }
.report-meta { display:flex;flex-wrap:wrap;gap:6px;margin:0; }
.report-meta > div { display:flex;flex-wrap:wrap;gap:0 6px;padding:4px 10px;border-radius:var(--pam-pill-radius);font-size:12px; }
.report-meta dt,.report-balances dt { color:var(--pam-muted); }
.report-meta dd,.report-balances dd { margin:0;font-variant-numeric:tabular-nums; }
.report-balances { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:0 0 18px; }
.report-balances > div { min-width:0;padding:12px clamp(9px,2vw,16px);border-radius:var(--pam-control-radius); }
.report-balances .report-net { border-color:var(--pam-accent-border);background:var(--pam-accent-soft); }
.report-balances dt,.balance-value small { font-size:12px; }
.balance-value { margin-block:3px;color:var(--pam-ink);font-size:clamp(15px,2.4vw,24px);font-weight:600;line-height:1.25;overflow-wrap:anywhere; }
.balance-value small { display:inline;color:var(--pam-muted);font-weight:400; }
.report-net .balance-value { font-weight:750; }
.balance-context { padding-top:5px; }
.delta-badge,.baseline-badge { display:inline-block;border-radius:var(--pam-pill-radius);padding:2px 5px;color:var(--pam-muted);background:var(--pam-paper);font-size:12px;line-height:1.35; }
.delta-badge.gain { color:var(--pam-success);background:var(--pam-success-soft); }
.delta-badge.loss { color:var(--pam-danger);background:var(--pam-danger-soft); }
.period-report .report-composition { margin-top:0; }
.composition-strip { display: flex; gap: 2px; height: 8px; overflow: hidden; border-radius: 6px; margin: 10px 0; }
.composition-empty { text-align:center;color:var(--pam-muted);font-size:12px; }
.period-report .report-chart { min-width:0;margin:0;padding:0; }
.period-report .composition-chart { border:0;background:transparent;box-shadow:none; }
.report-chart :deep(p) { display:none; }
.composition-chart :deep(h2) { display:none; }
.report-chart :deep(.chart-canvas) { height:220px;min-height:0;overflow:clip; }
.asset-breakdown { min-width:0;padding-inline-end:8px;font-variant-numeric:tabular-nums; }
.asset-breakdown ul { list-style:none;padding:0;margin:0; }
.asset-breakdown-head,.asset-breakdown li { display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:6px clamp(6px,1.5vw,14px);text-align:right; }
.has-asset-deltas :is(.asset-breakdown-head,li) { grid-template-columns:minmax(0,1fr) auto minmax(0,1fr) minmax(0,1fr); }
.asset-breakdown-head { padding:0 0 7px;color:var(--pam-muted);font-size:12px; }
.asset-breakdown li { padding:9px 0;border-top:1px solid var(--pam-border-soft);font-size:13px; }
.asset-breakdown-head > :first-child,.asset-name { text-align:left; }
.asset-name { display:flex;align-items:center;gap:6px;font-weight:600; }
.asset-name i { flex:0 0 8px;height:8px;border-radius:50%; }
.asset-share { color:var(--pam-muted); }
.asset-amount { color:var(--pam-ink);font-weight:600;overflow-wrap:anywhere; }
.asset-breakdown .delta-badge { justify-self:end;max-width:100%;overflow-wrap:anywhere; }
.period-report .report-trend { margin-top:16px;padding:10px 12px 5px;border-radius:var(--pam-radius); }
.report-trend :deep(h2) { margin:0 0 5px;font-size:14px;font-weight:650; }
.report-section { background:var(--pam-glass); min-width:0;margin:14px 0 0;padding:12px;border:1px solid var(--pam-border-soft);border-radius:var(--pam-radius); }
.report-section h3,.report-section summary { margin:0;font-weight:650;font-size:14px; }
.basis-date { display:block;color:var(--pam-muted);font-size:12px; }
.period-report table { margin:7px 0 0;min-width:0; }
.period-report th,.period-report td { padding:8px 4px;white-space:normal;overflow-wrap:anywhere; }
.period-report thead th { border-top:0;background:var(--pam-paper); }
.period-report th:not(:first-child),.period-report td { text-align:right; }
@media (max-width:799px) {
  .attribution dl { grid-template-columns:repeat(2,minmax(0,1fr)); gap:5px; }
  .bridge-summary > :last-child { grid-column: 1/-1; }
  .attribution details dl > div:not(:first-child,:last-child) { grid-column:1/-1; display:grid; grid-template-columns:minmax(0,1.3fr) minmax(0,1fr); gap:6px; align-items:center; }
  .attribution details dl > div:not(:first-child,:last-child) dd { text-align:right; margin:0; }
}
@media (max-width:650px) {

  .report-net { grid-column: 1 / -1; }
  .asset-breakdown { padding-inline-end: 0; }
  .asset-breakdown-head { padding-top: 5px; }
  .has-asset-deltas .asset-breakdown-head { display:none; }
  .asset-breakdown.has-asset-deltas li { grid-template-columns:auto minmax(0,1fr); gap:4px 8px; }
  .has-asset-deltas .delta-badge {grid-area:2/2;}
  .has-asset-deltas .asset-share { grid-area:2/1; text-align:left; }
  .has-asset-deltas .asset-amount { grid-area:1/2; }
  .report-section { padding: 10px; }
  .report-balances { grid-template-columns: minmax(0,1fr); }

  .attribution details dl > div, .report-balances > div { display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1.5fr); align-items: baseline; gap: 4px; }
  .report-balances dd, .attribution dd { text-align: end; margin: 0; }
  .report-balances dd + dd, .attribution small { grid-column: 1/-1; }
}

.period-header { border-bottom: 1px solid var(--pam-border-soft); padding-bottom: 10px; }
.period-report .report-section { padding: 10px 0; margin-top: 6px; background: transparent; border: 0; box-shadow: none; }
.period-report .report-section h3 { font: 600 16px/1.5 var(--pam-heading-font); }
.period-report summary { cursor: pointer; font-size: 12px; }
.report-balances > div, .attribution dl > div { border-radius: 7px; background: var(--pam-glass-inset); box-shadow: none; }
.attribution .bridge-summary > :last-child { border-color: var(--pam-accent-border); background: var(--pam-accent-soft); }
.period-report .report-trend { background: var(--pam-glass-inset); }
@media(max-width:650px) {
  .report-meta > div { padding: 0; background: transparent; border: none; }
  .report-balances > div { padding: 8px; }
  .balance-value { font-size: 16px; }
  .bridge-summary > div { padding: 8px; }
  .bridge-summary dd { text-align: start; }
}

.pulse-card { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.25fr); gap:14px; margin-bottom:12px; }
.pulse-card .report-balances { grid-template-columns:minmax(0,1fr); margin:0; gap:0; }
.pulse-card .report-balances > div { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:baseline; padding:6px 0; border:0; border-bottom:1px solid var(--pam-border-soft); border-radius:0; background:none; }
.pulse-card .report-balances .report-net { order:-1; }
.pulse-card .report-net .balance-value { font:500 clamp(26px,2.4vw,38px)/1.2 var(--pam-numeric-font); }
.pulse-plot { margin:0; background:var(--pam-inset); padding:10px 14px; border-radius:10px; font:12px var(--pam-meta-font); color:var(--pam-muted); }
.pulse-plot svg { width:100%; height:96px; display:block; }
.period-analysis { order:2; min-width:0; }
.blotter-tbl .ledger-row { padding:8px 0; font:14px var(--pam-numeric-font); }
@media(max-width:759px) {
  .pulse-card { grid-template-columns:minmax(0,1fr); gap:8px; }
  .pulse-plot svg { height:70px; }
}
</style>
