<script setup lang="ts">
import { ref } from 'vue'
import type { Holding } from '../read/assets'
import MetricCell from '../read/MetricCell.vue'
import { amount, fixedDecimal, isExactZero, reason } from '../read/format'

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
  <div v-else class="table-scroll" tabindex="0" aria-label="债券持仓明细">
    <table class="holdings-table bond-holdings-table">
      <thead><tr><th scope="col">债券</th><th scope="col">到期日期</th><th scope="col" class="numeric">买入成本（元）</th><th scope="col" class="numeric">市值（元）</th><th scope="col" class="numeric">修正久期</th></tr></thead>
      <tbody>
        <template v-for="row in rows" :key="row.holding_id">
          <tr>
            <th scope="row"><button type="button" class="bond-holding-toggle" :aria-expanded="expanded.has(row.holding_id)"
              :aria-label="(row.asset_code ?? '债券') + '持仓详情'" @click="toggle(row.holding_id)">
              <span aria-hidden="true">{{ expanded.has(row.holding_id) ? '▾' : '▸' }}</span> {{ row.asset_code ?? '代码未提供' }}
            </button></th>
            <td>{{ row.maturity_date ?? (row.maturity_reason === 'MATURITY_SOURCE_CONFLICT' ? '资料日期冲突' : '未提供') }}</td>
            <td class="numeric">{{ money(row.total_cost) }}</td>
            <td class="numeric">{{ money(row.market_value?.value) }}</td>
            <td class="numeric">{{ amount(row.modified_duration?.value ?? null, 'years', 2) }}</td>
          </tr>
          <tr v-if="expanded.has(row.holding_id)" class="bond-holding-details"><td colspan="5">
            <dl>
              <div><dt>面额</dt><dd>{{ amount(row.face_amount, 'CNY', 2) }}</dd></div>
              <div><dt>浮动盈亏</dt><dd><MetricCell :metric="row.unrealized_pl" /></dd></div>
              <div><dt>浮动收益率</dt><dd><MetricCell :metric="row.unrealized_return" /></dd></div>
              <div><dt>成本年化回报 XIRR</dt><dd><MetricCell v-if="row.cost_xirr?.value != null" :metric="row.cost_xirr" /><template v-else>未知<small>{{ row.cost_xirr ? reason(row.cost_xirr.not_evaluated_reason) : '未提供买入成本回报指标' }}</small></template></dd></div>
              <div><dt>DV01</dt><dd><MetricCell :metric="row.dv01" /></dd></div>
              <div v-if="row.market_value?.value == null && row.market_value?.not_evaluated_reason"><dt>市值未提供原因</dt><dd>{{ reason(row.market_value.not_evaluated_reason) }}</dd></div>
              <div v-if="row.modified_duration?.value == null && row.modified_duration?.not_evaluated_reason"><dt>久期未提供原因</dt><dd>{{ reason(row.modified_duration.not_evaluated_reason) }}</dd></div>
            </dl>
            <div class="table-row-actions"><button v-if="!row.archived" type="button" @click="$emit('edit', row.holding_id)">修改</button><span v-else>已归档</span>
              <button v-if="!row.archived && isExactZero(row.face_amount) && isExactZero(row.total_cost)" type="button" @click="$emit('archive', row.holding_id)">归档</button>
              <template v-else-if="!row.archived && row.face_amount !== null && !isExactZero(row.face_amount)">
                <button type="button" @click="$emit('reducePosition', row.holding_id)">减仓</button>
                <button type="button" @click="$emit('closePosition', row.holding_id)">清仓并删除</button>
              </template>
            </div>
          </td></tr>
        </template>
      </tbody>
    </table>
  </div>
  <p class="read-note">成本年化回报 XIRR 按真实结算日、实付成本及持有至到期的合同现金流测算（ACT/365）。当前市值、盈亏、修正久期及 DV01 使用当前市场卖出侧估值。</p>
</template>

<style scoped>
.investment-page.asset-page .bond-holdings-table { table-layout: auto; }
.bond-holding-toggle { background: none; color: var(--pam-text); border: 0; padding: 3px 0; text-align: left; font: inherit; cursor: pointer; }
.bond-holding-toggle span { color: var(--pam-muted); }
.bond-holding-details dl { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px 16px; }
.bond-holding-details dt { color: var(--pam-muted); font-size: 12px; }
.bond-holding-details dd { margin: 3px 0 0; }
.bond-holding-details .table-row-actions { margin-top: 6px; }
</style>
