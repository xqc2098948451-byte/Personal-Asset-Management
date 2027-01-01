<script setup lang="ts">
import PrivateAmountInput from '../overview/PrivateAmountInput.vue'
import { maskMoney } from '../theme/privacy'
import { computed } from 'vue'
import { bondBankOptions, defaultBondBank, isBondBankCode } from '../../api/bond-banks'
import { money, fundUnits } from './types'
import type { CashKind, ManualChange, ManualModule } from './types'
import { calculateEntry } from './entry'
import { lotErrors, settlementError, unknownRemainder } from './bond-lots'
import type { EntryInput } from './entry'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import GoldNameSource from '../gold/GoldNameSource.vue'
const goldIdentity = useGoldIdentity()
const props = withDefaults(defineProps<{ change: ManualChange; module: ManualModule; cashKind?: CashKind; cashEntry?: boolean; entry?: EntryInput; showErrors?: boolean; showTransit?: boolean; asOf?: string }>(), { showTransit: true })
const emit = defineEmits<{ edited: [] }>()
const equityFundName = computed(() => props.module === 'equity' && 'fund_code' in props.change
  ? holdingFundName(props.change.fund_code?.trim().toUpperCase()) : '名称未提供')
function displayAmount(value: string | null | undefined, fallback = '') {
  return value == null ? fallback : maskMoney(value)
}
const calculation = computed(() => props.entry ? calculateEntry(props.change, props.entry) : null)
const entryStarted = computed(() => props.entry?.kind === 'FUND_REPORTED_VALUE'
  ? !!(props.entry.reportedValue || props.entry.reportedProfit)
  : props.entry?.kind === 'BOND_TOPUP' ? !!(props.entry.addedUnits || props.entry.tradeTotal || props.entry.unitPrice)
  : props.entry?.kind === 'BOND_TRADE' && (!!props.entry.unitPrice || 'quantity' in props.change && props.change.quantity.basis === 'UNITS_CONVERSION' && !!props.change.quantity.original_units.value))
const errors = computed(() => {
  if (!props.showErrors && !entryStarted.value) return {}
  const result = { ...calculation.value?.errors }
  if ('quantity' in props.change) {
    Object.assign(result, lotErrors(props.change, props.asOf))
    if (props.entry?.kind === 'BOND_TRADE' || props.entry?.kind === 'BOND_TOPUP') {
      const error = settlementError(props.entry.settlementDate, props.asOf)
      if (error) result.settlementDate = error
    }
  }
  return result
})
function addLot(remainder = false) {
  if (!('quantity' in props.change)) return
  const lots = props.change.purchase_lots ??= []
  if (lots.length >= 128) return
  const next = remainder ? unknownRemainder(props.change) : { settlement_date: null, face_amount: money(), total_cost: money() }
  if (next) { lots.push(next); emit('edited') }
}
function editFundCode(event: Event) {
  if (!('units' in props.change)) return
  const input = event.target as HTMLInputElement
  if (props.module === 'equity') input.value = input.value.trim().toUpperCase()
  props.change.fund_code = input.value
  emit('edited')
}
function editBondCode(event: Event) {
  if (!('quantity' in props.change)) return
  const input = event.target as HTMLInputElement
  input.value = input.value.trim().toUpperCase()
  props.change.bond_code = input.value
  emit('edited')
}
function editBondBank(event: Event) {
  if (!('quantity' in props.change) || props.change.operation !== 'CREATE') return
  const bank = (event.target as HTMLSelectElement).value
  if (!isBondBankCode(bank)) return
  props.change.bank_code = bank
  emit('edited')
}
function transit(event: Event) {
  if (!('in_transit' in props.change)) return
  const kind = (event.target as HTMLSelectElement).value as 'NONE' | 'AMOUNT' | 'UNITS'
  props.change.in_transit = kind === 'NONE' ? { kind } : { kind, value: kind === 'AMOUNT' ? money() : fundUnits(),
    included_in_total_cost: 'UNKNOWN', included_in_cash: 'UNKNOWN', attribution: 'UNKNOWN' }
  emit('edited')
}
function openInvalidTransit(event: Event) {
  (event.currentTarget as HTMLDetailsElement).open = true
}
function quantity(event: Event) {
  if (!('quantity' in props.change)) return
  const face = props.change.quantity.face_amount
  props.change.quantity = (event.target as HTMLSelectElement).value === 'DIRECT_FACE_AMOUNT'
    ? { basis: 'DIRECT_FACE_AMOUNT', face_amount: face } : { basis: 'UNITS_CONVERSION', face_amount: face,
      original_units: { value: '', unit: 'bond_units', scale: 6 }, face_value_per_unit: money(), unit_source: { kind: 'USER_MANUAL' } }
  emit('edited')
}
function intended(event: Event) {
  if (!('intended_asset' in props.change)) return
  const value = (event.target as HTMLSelectElement).value as 'equity' | 'bond' | 'gold' | ''
  props.change.intended_asset = value ? { asset_class: value, equity_bucket: null } : null
  emit('edited')
}
function cashCategory(event: Event) {
  if (!('amount' in props.change)) return
  const previousKind = props.change.cash_kind ?? props.cashKind
  const previousIntent = props.change.intended_asset?.asset_class
  props.change.cash_kind = (event.target as HTMLSelectElement).value as CashKind
  if (previousKind === 'PENDING_ALLOCATION' && props.change.cash_kind === 'INVESTMENT' && previousIntent && !props.change.planned_use) {
    props.change.planned_use = { equity: '股票', bond: '债券', gold: '黄金' }[previousIntent]
  }
  if (props.change.cash_kind !== 'PENDING_ALLOCATION') props.change.intended_asset = null
  emit('edited')
}
</script>

<template>
  <div class="manual-fields kv-2split" :class="{ 'manual-cash-fields': module === 'cash' }">
    <template v-if="'units' in change">
      <label v-if="change.operation === 'CREATE'">基金代码<input :value="change.fund_code" aria-label="基金代码" placeholder="如 050025" required maxlength="32" @input="editFundCode"></label>
      <p v-if="equityFundName !== '名称未提供'" class="manual-note">{{ equityFundName }}</p>
      <p v-if="module === 'gold' && 'fund_code' in change" class="manual-note">{{ goldIdentity(change.fund_code)?.name ?? '名称未提供' }} · {{ goldIdentity(change.fund_code)?.category ?? '分类待核验' }}</p>
      <GoldNameSource v-if="module === 'gold' && 'fund_code' in change" :code="change.fund_code" />
      <label v-if="change.operation === 'CREATE' && module === 'equity'">基金类别<select v-model="change.bucket" aria-label="基金类别" required @change="emit('edited')">
        <option :value="null" disabled>请选择</option><option value="sp500">标普 500</option><option value="nasdaq100">纳斯达克 100</option><option value="china_low_vol_dividend">A股红利</option></select></label>
      <label>已持有份额（份）<PrivateAmountInput v-model="change.units.value" aria-label="已持有份额（份）" placeholder="如 1000.00" :aria-invalid="!!errors.units" required @input="emit('edited')" /></label>
      <template v-if="entry?.kind === 'FUND_REPORTED_VALUE'">
        <label>当前市值（元）<PrivateAmountInput v-model="entry.reportedValue" aria-label="当前市值（元）" placeholder="如 12500.00" :aria-invalid="!!errors.reportedValue" required @input="emit('edited')" /></label>
        <label>浮动盈亏（元，可为负）<PrivateAmountInput v-model="entry.reportedProfit" aria-label="浮动盈亏（元，可为负）" placeholder="盈利填正数，亏损填负数" :aria-invalid="!!errors.reportedProfit" required @input="emit('edited')" /></label>
        <label>净值日期（对账选填）<input v-model="entry.navDate" type="date" aria-label="净值日期（对账选填）" @input="emit('edited')"></label>
        <p data-derived-cost>系统计算总成本：<strong>{{ displayAmount(calculation?.totalCost, '待输入完整市值和盈亏') }}</strong><span v-if="calculation?.totalCost !== null"> 元</span>（当前市值 − 浮动盈亏）。</p>
        <p class="manual-note">请填写同一笔持仓、同一净值日期的市值和盈亏。原值留作月度核验，保存后的市值和盈亏随净值更新。</p>
      </template>
      <label v-else>总成本（元）<PrivateAmountInput v-model="change.total_cost.value" aria-label="总成本（元）" placeholder="如 10000.00" required @input="emit('edited')" /></label>
      <details v-if="showTransit" class="manual-transit" :open="change.in_transit.kind !== 'NONE'" @invalid.capture="openInvalidTransit">
        <summary>在途资料（选填）</summary>
        <div class="manual-fields">
          <label>在途类型<select :value="change.in_transit.kind" aria-label="在途资料" @change="transit"><option value="NONE">无</option><option value="AMOUNT">在途金额</option><option value="UNITS">已确认在途份额</option></select></label>
          <template v-if="change.in_transit.kind !== 'NONE'">
            <label>在途值<PrivateAmountInput v-model="change.in_transit.value.value" aria-label="在途值" required @input="emit('edited')" /></label>
            <label>在途是否已含总成本<select v-model="change.in_transit.included_in_total_cost" aria-label="在途是否已含总成本" @change="emit('edited')"><option value="UNKNOWN">未知</option><option value="YES">是</option><option value="NO">否</option></select></label>
            <label>在途是否已含现金<select v-model="change.in_transit.included_in_cash" aria-label="在途是否已含现金" @change="emit('edited')"><option value="UNKNOWN">未知</option><option value="YES">是</option><option value="NO">否</option></select></label>
            <label>在途计价归属<select v-model="change.in_transit.attribution" aria-label="在途计价归属" @change="emit('edited')"><option value="UNKNOWN">未知</option><option value="HOLDING">持仓</option><option value="CASH">现金</option><option value="CONFLICT">冲突</option></select></label>
            <p class="manual-note">在途归属须依据已确认事实；预计份额不能冒充已持有份额。</p>
          </template>
        </div>
      </details>
    </template>
    <template v-else-if="'quantity' in change">
      <label v-if="change.operation === 'CREATE'">债券代码<input :value="change.bond_code" aria-label="债券代码" placeholder="如 019749" required maxlength="32" @input="editBondCode"></label>
      <label :class="{ 'bond-topup-bank': entry?.kind === 'BOND_TOPUP' }">开户行<select :value="change.bank_code ?? defaultBondBank" aria-label="开户行" :disabled="change.operation === 'REVISE'" @change="editBondBank">
        <option v-for="bank in bondBankOptions" :key="bank.value" :value="bank.value">{{ bank.name }}</option>
      </select></label>
      <label v-if="entry?.kind === 'BOND_TRADE' || entry?.kind === 'BOND_TOPUP'">本次买入结算日<input v-model="entry.settlementDate" type="date" aria-label="本次买入结算日" :max="asOf" :aria-invalid="!!errors.settlementDate" required @input="emit('edited')"></label>
      <template v-if="entry?.kind === 'BOND_TOPUP'">
        <label>本次加仓份额（份，每份面值100元）<PrivateAmountInput v-model="entry.addedUnits" aria-label="本次加仓份额（份，每份面值100元）" placeholder="如 100.00" :aria-invalid="!!errors.addedUnits" required @input="emit('edited')" /></label>
        <label>交易总价（元）<PrivateAmountInput v-model="entry.tradeTotal" aria-label="交易总价（元）" placeholder="如 10125.00" :aria-invalid="!!errors.tradeTotal" required @input="emit('edited')" /></label>
        <label>交易单价（元/每百元面额）<PrivateAmountInput v-model="entry.unitPrice" aria-label="交易单价（元/每百元面额）" placeholder="如 101.25" :aria-invalid="!!errors.unitPrice" required @input="emit('edited')" /></label>
        <p data-derived-cost>加仓后持仓面额：<strong>{{ displayAmount(calculation?.faceAmount, '待输入加仓份额') }}</strong><span v-if="calculation?.faceAmount !== null"> 元</span>；累计总成本：<strong>{{ displayAmount(calculation?.totalCost, '待输入交易总价') }}</strong><span v-if="calculation?.totalCost !== null"> 元</span>。</p>
        <p v-if="calculation && calculation.referenceTotal !== null" data-trade-reference>份额 × 单价参考金额：<strong>{{ displayAmount(calculation.referenceTotal) }}</strong> 元；与交易总价差额：<strong>{{ displayAmount(calculation.difference, '待输入交易总价') }}</strong> 元。累计成本按交易总价计算。</p>
        <p class="manual-note">当前市值、浮动盈亏、收益率与 YTM 在行情估值更新后计算；缺少可靠行情时显示未知。</p>
      </template>
      <template v-else-if="entry?.kind === 'BOND_TRADE' && change.quantity.basis === 'UNITS_CONVERSION'">
        <label>成交份额（份，每份面值100元）<PrivateAmountInput v-model="change.quantity.original_units.value" aria-label="成交份额（份，每份面值100元）" placeholder="如 100.00" :aria-invalid="!!errors.units" required @input="emit('edited')" /></label>
        <label>交易单价（元/每百元面额）<PrivateAmountInput v-model="entry.unitPrice" aria-label="交易单价（元/每百元面额）" placeholder="如 101.25" :aria-invalid="!!errors.unitPrice" required @input="emit('edited')" /></label>
        <label>交易总价（元）<PrivateAmountInput v-model="change.total_cost.value" aria-label="交易总价（元）" placeholder="如 10125.00" :aria-invalid="!!errors.totalPrice" required @input="emit('edited')" /></label>
        <p data-derived-cost>确认总成本：<strong>{{ displayAmount(calculation?.totalCost, '待输入交易总价') }}</strong><span v-if="calculation?.totalCost !== null"> 元</span>；持仓面额：<strong>{{ displayAmount(calculation?.faceAmount, '待输入成交份额') }}</strong><span v-if="calculation?.faceAmount !== null"> 元</span>。</p>
        <p v-if="calculation?.referenceTotal !== null" data-trade-reference>份额 × 单价参考金额：<strong>{{ displayAmount(calculation?.referenceTotal) }}</strong> 元；差额（交易总价 − 参考金额）：<strong>{{ displayAmount(calculation?.difference, '待输入交易总价') }}</strong> 元。允许存在差额，成本始终按交易总价计算。</p>
        <p class="manual-note">面额按每份 100 元换算。交易单价仅供核对。</p>
      </template>
      <template v-else>
      <label>债券余额计量方式<select :value="change.quantity.basis" aria-label="债券余额计量方式" @change="quantity"><option value="DIRECT_FACE_AMOUNT">直接输入面额</option><option value="UNITS_CONVERSION">手工份数换算</option></select></label>
      <label>债券面额（元）<PrivateAmountInput v-model="change.quantity.face_amount.value" aria-label="债券面额（元）" placeholder="如 10000.00" required @input="emit('edited')" /></label>
      <template v-if="change.quantity.basis === 'UNITS_CONVERSION'">
        <label>债券原始份数（份）<PrivateAmountInput v-model="change.quantity.original_units.value" aria-label="债券原始份数（份）" placeholder="如 100.00" required @input="emit('edited')" /></label>
        <label>每份面值（元）<PrivateAmountInput v-model="change.quantity.face_value_per_unit.value" aria-label="每份面值（元）" required @input="emit('edited')" /></label>
        <p class="manual-note">单位来源：用户手工确认。面额、原始份数与每份面值须一致；不会推定每份为 100 元。</p>
      </template>
      <label>总成本（元）<PrivateAmountInput v-model="change.total_cost.value" aria-label="总成本（元）" placeholder="如 10000.00" required @input="emit('edited')" /></label>
      <div class="manual-bond-lots" aria-label="历史买入批次">
        <h3>历史买入批次</h3>
        <p class="manual-note">实付成本含费用与应计利息，各批次合计须与上方余额一致。结算日不详可留空，补齐前成本年化回报 XIRR 显示为未知。</p>
        <div v-for="(lot, index) in change.purchase_lots" :key="index" class="manual-fields manual-lot-row">
          <label>批次{{ index + 1 }}结算日（未知可留空）<input :value="lot.settlement_date ?? ''" type="date" :aria-label="`批次${index + 1}结算日`" :max="asOf" @input="lot.settlement_date = ($event.target as HTMLInputElement).value || null; emit('edited')"></label>
          <label>面额（元）<PrivateAmountInput v-model="lot.face_amount.value" :aria-label="`批次${index + 1}面额（元）`" required @input="emit('edited')" /></label>
          <label>实付成本（元）<PrivateAmountInput v-model="lot.total_cost.value" :aria-label="`批次${index + 1}实付成本（元）`" required @input="emit('edited')" /></label>
          <button type="button" :aria-label="`删除批次${index + 1}`" @click="change.purchase_lots!.splice(index, 1); emit('edited')">删除此批次</button>
        </div>
        <div class="manual-actions"><button type="button" :disabled="(change.purchase_lots?.length ?? 0) >= 128" @click="addLot()">新增历史批次</button><button type="button" data-lot-remainder :disabled="(change.purchase_lots?.length ?? 0) >= 128 || !unknownRemainder(change)" @click="addLot(true)">补齐未知日期余额</button></div>
      </div>
      </template>
    </template>
    <template v-else-if="'amount' in change">
      <template v-if="cashEntry">
        <label>账户名称<input v-model.trim="change.storage_label" maxlength="160" placeholder="例如：招商银行活期" required @input="emit('edited')"></label>
        <label>账户余额（元）<PrivateAmountInput v-model="change.amount.value" placeholder="如 12500.00" required @input="emit('edited')" /></label>
        <details><summary>添加备注</summary><label>计划用途（选填）<input v-model="change.planned_use" placeholder="如 日常备用" maxlength="160" @input="emit('edited')"></label></details>
      </template>
      <template v-else>
      <label>业务类型<select :value="change.cash_kind ?? cashKind" aria-label="业务类型" required @change="cashCategory">
        <option v-if="change.operation === 'REVISE' && (change.cash_kind ?? cashKind) === 'EMERGENCY'" value="EMERGENCY">现金余额（旧记录）</option><option value="INVESTMENT">现金余额</option><option value="FIXED_EXPENSE">固定支出</option>
        <option v-if="change.operation === 'REVISE' && (change.cash_kind ?? cashKind) === 'PENDING_ALLOCATION'" value="PENDING_ALLOCATION">待分配现金（旧记录）</option>
      </select></label>
      <label>账户 / 存放<input v-model="change.storage_label" aria-label="账户 / 存放" maxlength="160" placeholder="例如：招商银行活期" @input="emit('edited')"></label>
      <label>{{ (change.cash_kind ?? cashKind) === 'FIXED_EXPENSE' ? '每月固定支出（元）' : '现金金额（元）' }}<PrivateAmountInput v-model="change.amount.value" :aria-label="(change.cash_kind ?? cashKind) === 'FIXED_EXPENSE' ? '每月固定支出（元）' : '现金金额（元）'" required @input="emit('edited')" />
        <small class="manual-note">币种：人民币（CNY）</small>
      </label>
      <template v-if="(change.cash_kind ?? cashKind) !== 'PENDING_ALLOCATION'">
        <label>计划用途<input v-model="change.planned_use" aria-label="计划用途" maxlength="160" :placeholder="(change.cash_kind ?? cashKind) === 'FIXED_EXPENSE' ? '例如：房租、水电' : '例如：债券投资'" @input="emit('edited')"></label>
      </template>
      <template v-if="(change.cash_kind ?? cashKind) === 'FIXED_EXPENSE'">
        <p class="manual-note">这是每月固定支出明细，不计入现金余额和总资产；覆盖月数使用全部可用现金除以该类明细合计。已记入支出的费用不再次扣减。</p>
      </template>
      <template v-if="(change.cash_kind ?? cashKind) === 'PENDING_ALLOCATION'">
        <label>计划用途<select :value="change.intended_asset?.asset_class ?? ''" aria-label="计划用途" @change="intended"><option value="">尚未明确</option><option value="equity">股票</option><option value="bond">债券</option><option value="gold">黄金</option></select></label>
        <label v-if="change.intended_asset?.asset_class === 'equity'">用途基金类别<select v-model="change.intended_asset.equity_bucket" aria-label="用途基金类别" required @change="emit('edited')"><option :value="null" disabled>请选择</option><option value="sp500">标普 500</option><option value="nasdaq100">纳斯达克 100</option><option value="china_low_vol_dividend">A股红利</option></select></label>
        <p class="manual-note">待配置资金仍计入现金。计划用途不形成持仓或资金划转。</p>
      </template>
      </template>
    </template>
    <p v-for="(message, key) in errors" :key="key" class="manual-entry-error" role="alert">{{ message }}</p>
  </div>
</template>
<style scoped>
.manual-transit { grid-column: 1 / -1; border: 1px solid var(--pam-border); padding: 8px 12px; background: var(--pam-inset); }
.manual-transit summary { cursor: pointer; color: var(--pam-ink); font-size: 13px; }
.manual-transit > .manual-fields { margin-top: 10px; }
</style>
