<script setup lang="ts">
import { ref } from 'vue'
import type { Holding } from '../read/assets'
import MetricCell from '../read/MetricCell.vue'
import { amount, fixedDecimal, isExactZero, reason } from '../read/format'
import '../read/holdings.css'

defineProps<{ rows: readonly Holding[] }>()
defineEmits<{ edit: [id: string]; archive: [id: string]; closePosition: [id: string]; reducePosition: [id: string] }>()
const expanded = ref(new Set<string>())
function money(value: string | null | undefined) {
  return value == null ? '未提供' : fixedDecimal(value, 2).replace(/\B(?=(\d{3})+\.)/g, ',')
}
function toggle(id: string) {
  if (expanded.value.has(id)) expanded.value.delete(id)
  else expanded.value.add(id)
}
</script>

<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <ul v-else class="holding-list" role="list" aria-label="债券持仓明细">
    <li v-for="row in rows" :key="row.holding_id" class="holding-row">
      <div class="holding-identity"><strong>{{ row.asset_code ?? '代码未提供' }}</strong></div>
      <dl class="holding-metrics holding-market">
        <div><dt>市值（元）</dt><dd>{{ money(row.market_value?.value) }}</dd></div>
      </dl>
      <dl class="holding-metrics holding-facts">
        <div><dt>到期日期</dt><dd>{{ row.maturity_date ?? (row.maturity_reason === 'MATURITY_SOURCE_CONFLICT' ? '资料日期冲突' : '未提供') }}</dd></div>
        <div><dt>买入成本（元）</dt><dd>{{ money(row.total_cost) }}</dd></div>
        <div><dt>修正久期</dt><dd>{{ amount(row.modified_duration?.value ?? null, 'years', 2) }}</dd></div>
      </dl>
      <div class="holding-footer">
        <button type="button" class="holding-details-toggle" :aria-expanded="expanded.has(row.holding_id)"
          :aria-label="'持仓详情，' + (row.asset_code ?? '代码未提供')" @click="toggle(row.holding_id)">
          <span aria-hidden="true">{{ expanded.has(row.holding_id) ? '▾' : '▸' }}</span> 持仓详情
        </button>
        <div class="holding-actions">
          <span v-if="row.archived">已归档</span>
          <template v-else>
            <button type="button" :aria-label="'修改，' + (row.asset_code ?? '代码未提供')"
              @click="$emit('edit', row.holding_id)">修改</button>
            <button v-if="isExactZero(row.face_amount) && isExactZero(row.total_cost)" type="button"
              :aria-label="'归档，' + (row.asset_code ?? '代码未提供')" @click="$emit('archive', row.holding_id)">归档</button>
            <template v-else-if="row.face_amount !== null && !isExactZero(row.face_amount)">
              <button type="button" :aria-label="'减仓，' + (row.asset_code ?? '代码未提供')"
                @click="$emit('reducePosition', row.holding_id)">减仓</button>
              <button type="button" class="holding-action-danger" :aria-label="'清仓并删除，' + (row.asset_code ?? '代码未提供')"
                @click="$emit('closePosition', row.holding_id)">清仓并删除</button>
            </template>
          </template>
        </div>
      </div>
      <dl v-if="expanded.has(row.holding_id)" class="holding-metrics holding-details">
        <div><dt>面额</dt><dd>{{ amount(row.face_amount, 'CNY', 2) }}</dd></div>
        <div><dt>浮动盈亏</dt><dd><MetricCell :metric="row.unrealized_pl" /></dd></div>
        <div><dt>浮动收益率</dt><dd><MetricCell :metric="row.unrealized_return" /></dd></div>
        <div><dt>成本年化回报 XIRR</dt><dd>
          <MetricCell v-if="row.cost_xirr?.value != null" :metric="row.cost_xirr" />
          <template v-else>未知<small>{{ row.cost_xirr ? reason(row.cost_xirr.not_evaluated_reason) : '未提供买入成本回报指标' }}</small></template>
        </dd></div>
        <div><dt>DV01</dt><dd><MetricCell :metric="row.dv01" /></dd></div>
        <div v-if="row.market_value?.value == null && row.market_value?.not_evaluated_reason">
          <dt>市值未提供原因</dt><dd>{{ reason(row.market_value.not_evaluated_reason) }}</dd>
        </div>
        <div v-if="row.modified_duration?.value == null && row.modified_duration?.not_evaluated_reason">
          <dt>久期未提供原因</dt><dd>{{ reason(row.modified_duration.not_evaluated_reason) }}</dd>
        </div>
      </dl>
    </li>
  </ul>
  <p class="read-note">成本年化回报 XIRR 按真实结算日、实付成本及持有至到期的合同现金流测算（ACT/365）。当前市值、盈亏、修正久期及 DV01 使用当前市场卖出侧估值。</p>
</template>
