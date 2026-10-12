<script setup lang="ts">
import { money, fundUnits } from './types'
import type { CashKind, ManualChange, ManualModule } from './types'
const props = defineProps<{ change: ManualChange; module: ManualModule; cashKind?: CashKind }>()
const emit = defineEmits<{ edited: [] }>()
function transit(event: Event) {
  if (!('in_transit' in props.change)) return
  const kind = (event.target as HTMLSelectElement).value as 'NONE' | 'AMOUNT' | 'UNITS'
  props.change.in_transit = kind === 'NONE' ? { kind } : { kind, value: kind === 'AMOUNT' ? money() : fundUnits(),
    included_in_total_cost: 'UNKNOWN', included_in_cash: 'UNKNOWN', attribution: 'UNKNOWN' }
  emit('edited')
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
</script>

<template>
  <div class="manual-fields">
    <template v-if="'units' in change">
      <label v-if="change.operation === 'CREATE'">基金代码<input v-model="change.fund_code" aria-label="基金代码" required maxlength="32" @input="emit('edited')"></label>
      <label v-if="change.operation === 'CREATE' && module === 'equity'">权益桶<select v-model="change.bucket" aria-label="权益桶" required @change="emit('edited')">
        <option :value="null" disabled>请选择</option><option value="sp500">标普 500</option><option value="nasdaq100">纳斯达克 100</option><option value="china_low_vol_dividend">中国低波红利</option></select></label>
      <label>已持有份额（份）<input v-model="change.units.value" aria-label="已持有份额（份）" inputmode="decimal" required @input="emit('edited')"></label>
      <label>总成本（元）<input v-model="change.total_cost.value" aria-label="总成本（元）" inputmode="decimal" required @input="emit('edited')"></label>
      <label>在途资料<select :value="change.in_transit.kind" aria-label="在途资料" @change="transit"><option value="NONE">无</option><option value="AMOUNT">在途金额</option><option value="UNITS">已确认在途份额</option></select></label>
      <template v-if="change.in_transit.kind !== 'NONE'">
        <label>在途值<input v-model="change.in_transit.value.value" aria-label="在途值" inputmode="decimal" required @input="emit('edited')"></label>
        <label>在途是否已含总成本<select v-model="change.in_transit.included_in_total_cost" aria-label="在途是否已含总成本" @change="emit('edited')"><option value="UNKNOWN">未知</option><option value="YES">是</option><option value="NO">否</option></select></label>
        <label>在途是否已含现金<select v-model="change.in_transit.included_in_cash" aria-label="在途是否已含现金" @change="emit('edited')"><option value="UNKNOWN">未知</option><option value="YES">是</option><option value="NO">否</option></select></label>
        <label>在途计价归属<select v-model="change.in_transit.attribution" aria-label="在途计价归属" @change="emit('edited')"><option value="UNKNOWN">未知</option><option value="HOLDING">持仓</option><option value="CASH">现金</option><option value="CONFLICT">冲突</option></select></label>
        <p class="manual-note">在途归属须依据已确认事实；预计份额不能冒充已持有份额。</p>
      </template>
    </template>
    <template v-else-if="'quantity' in change">
      <label v-if="change.operation === 'CREATE'">债券代码<input v-model="change.bond_code" aria-label="债券代码" required maxlength="32" @input="emit('edited')"></label>
      <label>债券余额计量方式<select :value="change.quantity.basis" aria-label="债券余额计量方式" @change="quantity"><option value="DIRECT_FACE_AMOUNT">直接输入面额</option><option value="UNITS_CONVERSION">手工份数换算</option></select></label>
      <label>债券面额（元）<input v-model="change.quantity.face_amount.value" aria-label="债券面额（元）" inputmode="decimal" required @input="emit('edited')"></label>
      <template v-if="change.quantity.basis === 'UNITS_CONVERSION'">
        <label>债券原始份数（份）<input v-model="change.quantity.original_units.value" aria-label="债券原始份数（份）" inputmode="decimal" required @input="emit('edited')"></label>
        <label>每份面值（元）<input v-model="change.quantity.face_value_per_unit.value" aria-label="每份面值（元）" inputmode="decimal" required @input="emit('edited')"></label>
        <p class="manual-note">单位来源：用户手工确认。面额、原始份数与每份面值须一致；不会推定每份为 100 元。</p>
      </template>
      <label>总成本（元）<input v-model="change.total_cost.value" aria-label="总成本（元）" inputmode="decimal" required @input="emit('edited')"></label>
    </template>
    <template v-else-if="'amount' in change">
      <label>现金金额（元）<input v-model="change.amount.value" aria-label="现金金额（元）" inputmode="decimal" required @input="emit('edited')"></label>
      <p>币种：人民币（CNY）</p>
      <template v-if="(change.cash_kind ?? cashKind) === 'PENDING_ALLOCATION'">
        <label>计划用途<select :value="change.intended_asset?.asset_class ?? ''" aria-label="计划用途" @change="intended"><option value="">尚未明确</option><option value="equity">股票</option><option value="bond">债券</option><option value="gold">黄金</option></select></label>
        <label v-if="change.intended_asset?.asset_class === 'equity'">用途权益桶<select v-model="change.intended_asset.equity_bucket" aria-label="用途权益桶" required @change="emit('edited')"><option :value="null" disabled>请选择</option><option value="sp500">标普 500</option><option value="nasdaq100">纳斯达克 100</option><option value="china_low_vol_dividend">中国低波红利</option></select></label>
        <p class="manual-note">待配置资金仍计入现金。计划用途不形成持仓或资金划转。</p>
      </template>
    </template>
  </div>
</template>
