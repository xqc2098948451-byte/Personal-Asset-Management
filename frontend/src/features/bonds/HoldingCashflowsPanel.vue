<script setup lang="ts">
import { repaymentLink } from '../finance/coverage'
import { inject } from 'vue'
import { RouterLink, routerKey } from 'vue-router'
import { privacyMode } from '../theme/privacy'
import { computed, ref } from 'vue'
import { bondBanks, type BondBankCode } from '../../api/bond-banks'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { scaled } from '../strategy/allocation'
import { fixedDecimal } from '../read/format'
import type { bondPortfolioData, cashflowsData } from './contracts'

type Cashflows = ReturnType<typeof cashflowsData>
type RolloverDraft = { bank_code?: BondBankCode; holding_id?: string; code: string; name: string; amount: string; maturityDate: string }
const props = defineProps<{
  flows: Cashflows | null
  flowBusy: boolean
  flowError: string
  flowReceivedAt: string | null
  holdings: ReturnType<typeof bondPortfolioData>['holdings']
  bondNames: ReadonlyMap<string, string>
  valuationDate: string | undefined
}>()
const emit = defineEmits<{ retry: []; rollover: [draft: RolloverDraft] }>()

const router = inject(routerKey, null)
const multipleBanks = computed(() => new Set(props.holdings.map(h => h.bank_code)).size > 1)
const rows = computed(() => [...(props.flows?.cashflows ?? [])]
  .sort((a, b) => a.date.localeCompare(b.date) || a.instrument_code.localeCompare(b.instrument_code))
  .map(row => {
    const matches = props.holdings.filter(h => h.asset_code === row.instrument_code &&
      (!row.holding_id || h.holding_id === row.holding_id) && (!row.bank_code || h.bank_code === row.bank_code) &&
      (!row.revision_id || h.revision_id === row.revision_id))
    const holding = matches.length === 1 ? matches[0] : undefined
    const bank = row.bank_code ?? holding?.bank_code
    const isMaturity = row.date === holding?.maturity_date
    const includesCoupon = holding?.face_amount && row.amount.value && scaled(row.amount.value) > scaled(holding.face_amount)
    const label = isMaturity ? (includesCoupon ? '到期还本付息' : '到期还本') : holding?.maturity_date ? '期间付息' : '未提供'
    return { ...row, holding_id: holding?.holding_id ?? row.holding_id, bank, isMaturity, label, name: props.bondNames.get(row.instrument_code) ?? row.instrument_code }
  }))
type Row = (typeof rows.value)[number]

function money(value: string | null) {
  if (privacyMode.value && value != null) return '****'
  if (value === null) return '未提供'
  const [whole, cents] = fixedDecimal(value, 2).split('.')
  return `${whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${cents}`
}

function total(payments: Row[]) {
  const values = payments.map(row => row.amount.value)
  if (values.some(value => value === null)) return '未提供'
  const scale = values.reduce((max, value) => Math.max(max, (value!.split('.')[1] ?? '').length), 0)
  const sum = values.reduce((sum, value) => {
    const [whole, fraction = ''] = value!.replace('-', '').split('.')
    return sum + BigInt(whole + fraction.padEnd(scale, '0')) * (value!.startsWith('-') ? -1n : 1n)
  }, 0n)
  const digits = (sum < 0n ? -sum : sum).toString().padStart(scale + 1, '0')
  const decimal = scale ? `${digits.slice(0, -scale)}.${digits.slice(-scale)}` : digits
  return `${money(`${sum < 0n ? '-' : ''}${decimal}`)} 元`
}

function daysBetween(start: string, end: string) {
  return (Date.parse(end) - Date.parse(start)) / 86_400_000
}

const summary = computed(() => {
  const start = props.valuationDate ?? rows.value[0]?.date
  const upcoming = start ? rows.value.filter(row => row.date >= start && daysBetween(start, row.date) <= 365) : []
  return {
    upcoming: total(upcoming),
    maturity: total(upcoming.filter(row => row.isMaturity)),
    coupons: total(upcoming.filter(row => row.label === '期间付息')),
    nearest: rows.value.find(row => row.isMaturity && (!start || row.date >= start)),
    full: total(rows.value),
  }
})

const maturityOnly = ref(false)
const selectedDate = ref('')
const groups = computed(() => {
  const byDate = new Map<string, Row[]>()
  for (const row of rows.value) {
    if (maturityOnly.value && !row.isMaturity) continue
    const group = byDate.get(row.date)
    if (group) group.push(row)
    else byDate.set(row.date, [row])
  }
  return Array.from(byDate, ([date, payments]) => ({
    date, payments, total: total(payments), isMaturity: payments.some(row => row.isMaturity),
  }))
})
const selectedGroup = computed(() => groups.value.find(group => group.date === selectedDate.value) ?? groups.value[0])

function rollover(row: Row) {
  if (row.amount.value === null) return
  emit('rollover', { bank_code: row.bank, holding_id: row.holding_id ?? undefined, code: row.instrument_code, name: row.name, amount: row.amount.value, maturityDate: row.date })
}
</script>

<template>
  <section class="common-card" aria-labelledby="future-bond-cashflows">
    <h2 id="future-bond-cashflows">未来现金流</h2>
    <ResourceFeedback :busy="flowBusy" :error="flowError" :has-value="!!flows" :received-at="flowReceivedAt" @retry="emit('retry')" />
    <p v-if="!flowBusy && flows?.coverage !== 'FULL'" class="read-error">部分持仓合同资料不足，以下计划不代表完整组合。</p>
    <template v-if="rows.length">
      <dl class="flow-summary">
        <div>
          <dt>近 12 个月预计回款</dt>
          <dd><strong>{{ summary.upcoming }}</strong><small title="到期回款包含同日付息">到期还本 {{ summary.maturity }} · 期间付息 {{ summary.coupons }}</small></dd>
        </div>
        <div>
          <dt>最近一笔本金到期</dt>
          <dd v-if="summary.nearest">
            <strong>{{ summary.nearest.name }}</strong>
            <small><time :datetime="summary.nearest.date">{{ summary.nearest.date }}</time> · {{ summary.nearest.amount.value === null ? '未提供' : `${money(summary.nearest.amount.value)} 元` }}<template v-if="valuationDate"> · {{ daysBetween(valuationDate, summary.nearest.date) }} 天后</template></small>
          </dd>
          <dd v-else>暂无本金到期</dd>
        </div>
        <div><dt>全周期累计预计回款</dt><dd><strong>{{ summary.full }}</strong></dd></div>
      </dl>
      <div class="flow-filters pam-chips" role="group" aria-label="回款筛选">
        <button class="pam-chip" type="button" :aria-pressed="!maturityOnly" @click="maturityOnly = false">全部回款</button>
        <button class="pam-chip" type="button" :aria-pressed="maturityOnly" @click="maturityOnly = true">仅看本金到期</button>
      </div>
      <div v-if="selectedGroup" class="flow-timeline" role="group" aria-label="未来合同现金流时间轴">
        <header><strong role="status"><span class="visually-hidden">预计回款 </span>{{ selectedGroup.total }}</strong><time :datetime="selectedGroup.date">{{ selectedGroup.date }}</time></header>
        <div class="flow-dates" role="group" aria-label="合同回款日期">
          <button v-for="group in groups" :key="group.date" type="button" :aria-pressed="group.date === selectedGroup.date"
            :data-maturity="group.isMaturity ? 'true' : undefined" @click="selectedDate = group.date">
            <time :datetime="group.date">{{ group.date }}</time><small>{{ group.total }}</small>
            <span v-if="group.isMaturity" class="visually-hidden">本金到期</span>
          </button>
        </div>
        <div class="table-scroll flow-payments" tabindex="0" aria-label="所选日期回款明细">
          <table class="flow-payment-table">
            <thead><tr><th scope="col">债券</th><th scope="col">回款类型</th><th scope="col" class="numeric">预计金额（元）</th><th scope="col">操作</th></tr></thead>
            <tbody>
              <tr v-for="(row, index) in selectedGroup.payments" :key="row.holding_id ?? index">
                <th scope="row"><span class="holding-identity bond-identity"><strong>{{ row.name }}</strong><small v-if="multipleBanks && row.bank">{{ bondBanks[row.bank] }}</small><small v-if="row.name !== row.instrument_code">{{ row.instrument_code }}</small></span></th>
                <td>{{ row.label }}</td><td class="numeric">{{ money(row.amount.value) }}</td>
                <td><button v-if="row.isMaturity" class="bond-trial-action" type="button" :disabled="row.amount.value === null" @click="rollover(row)">去组合试算续作</button>
                  <RouterLink v-if="router" :to="repaymentLink(row.date, row.instrument_code)">查看偿债覆盖</RouterLink>
                  <span v-else-if="!row.isMaturity">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p v-else class="read-empty">暂无本金到期</p>
    </template>
    <p v-else-if="flows && !flowBusy && !flowError" class="read-empty">当前批次没有未来现金流计划。</p>
  </section>
</template>

<style scoped>
.flow-payment-table a { display: block; color: var(--pam-link); white-space: nowrap; }
.flow-payments { min-width: 0; max-width: 100%; overflow-x: auto; overscroll-behavior-inline: contain; }
.flow-timeline .flow-payments .flow-payment-table { min-width: 560px; width: 100%; table-layout: auto; }
.flow-payment-table :is(.bond-identity, .bond-trial-action) { white-space: nowrap; }
</style>
