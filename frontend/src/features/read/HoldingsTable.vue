<script setup lang="ts">
import type { Holding } from './assets'
import MetricCell from './MetricCell.vue'
import { amount, fixedDecimal, label, reason } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
const goldIdentity = useGoldIdentity()
import type { ReadTransport } from './resource'
defineProps<{ rows: readonly Holding[]; bond?: boolean; equity?: boolean; compact?: boolean; hideClassification?: boolean; hideArchive?: boolean;
  editable?: boolean; transport?: ReadTransport }>()
defineEmits<{ archive: [id: string]; edit: [id: string] }>()
</script>
<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <div v-else class="table-scroll" tabindex="0" :aria-label="bond ? '债券持仓明细' : '基金持仓明细'">
    <table class="holdings-table" :class="{ 'bond-holdings-table': bond }">
      <colgroup v-if="bond"><col style="width:18%"><col style="width:10%"><col style="width:11%"><col style="width:11%"><col style="width:10%"><col style="width:8%"><col style="width:11%"><col style="width:8%"><col style="width:7%"><col v-if="editable || !hideArchive" style="width:6%"></colgroup>
      <colgroup v-else-if="equity"><col style="width:25%"><col style="width:14%"><col style="width:20%"><col style="width:27%"><col v-if="editable || !hideArchive" style="width:14%"></colgroup>
      <colgroup v-else><col style="width:27%"><col style="width:13%"><col style="width:18%"><col style="width:18%"><col style="width:14%"><col v-if="editable || !hideArchive" style="width:10%"></colgroup>
      <thead><tr><th>{{ bond ? '债券代码' : '基金代码 / 名称' }}</th><th class="numeric">{{ bond ? '面额' : '份额' }}</th>
      <th v-if="equity" class="numeric" title="本次估值采用的人民币单位净值">单位净值</th><th v-else class="numeric holding-cost-column">总成本</th>
      <th class="numeric holding-market-column">当前市值</th><th v-if="!equity" class="numeric">浮动盈亏</th><th v-if="bond" class="numeric">浮动收益率</th>
      <template v-if="bond"><th class="numeric">成本年化回报 XIRR</th><th class="numeric">修正久期</th><th class="numeric">DV01</th></template><th v-if="editable || !hideArchive" class="action-column">操作</th></tr></thead>
      <tbody><tr v-for="row in rows" :key="row.holding_id"><th scope="row">{{ row.asset_code ?? '代码未提供' }}<small v-if="!bond">{{ goldIdentity(row.asset_code)?.name ?? holdingFundName(row.asset_code) }}</small><small v-if="row.module === 'gold' && goldIdentity(row.asset_code)">{{ goldIdentity(row.asset_code)?.category }}</small><small v-if="!hideClassification">{{ label(row.classification) }}</small>
        <details v-if="!bond" class="holding-returns"><summary>收益明细</summary>
          <template v-if="equity">总成本 {{ amount(row.total_cost, 'CNY', 2) }}<br>浮动盈亏 <MetricCell :metric="row.unrealized_pl" /><br></template>
          浮动收益率 <MetricCell :metric="row.unrealized_return" :decimals="2" />
        </details></th>
        <td class="numeric">{{ amount(bond ? row.face_amount : row.units, bond ? 'CNY' : 'fund_units') }}</td>
        <td v-if="equity" class="numeric holding-nav">
          <template v-if="row.nav?.valuation_binding === 'IN_CURRENT_RUN' && row.nav.unit === 'NAV_PER_FUND_UNIT' && row.nav.value !== null">
            {{ fixedDecimal(row.nav.value, 4) }}
          </template><template v-else>未提供</template>
        </td><td v-else class="numeric holding-cost-column">{{ amount(row.total_cost, 'CNY', 2) }}</td>
        <td class="numeric holding-market-column"><MetricCell :compact="compact" :metric="row.market_value" /></td><td v-if="!equity" class="numeric"><MetricCell :compact="compact" :metric="row.unrealized_pl" /></td><td v-if="bond" class="numeric"><MetricCell :compact="compact" :metric="row.unrealized_return" :decimals="2" /></td>
        <template v-if="bond"><td class="numeric"><MetricCell v-if="row.cost_xirr?.value != null" :compact="compact" :metric="row.cost_xirr" /><span v-else>未知<small>{{ row.cost_xirr ? reason(row.cost_xirr.not_evaluated_reason) : '未提供买入成本回报指标' }}</small></span></td><td class="numeric"><MetricCell :compact="compact" :metric="row.modified_duration" /></td><td class="numeric"><MetricCell :compact="compact" :metric="row.dv01" /></td></template>
        <td v-if="editable || !hideArchive" class="action-column"><div v-if="!row.archived" class="table-row-actions">
          <button v-if="editable" type="button" @click="$emit('edit', row.holding_id)">{{ bond ? '修改' : '校对' }}</button>
          <button v-if="!hideArchive" type="button" @click="$emit('archive', row.holding_id)">归档</button>
        </div><span v-else>已归档</span></td>
      </tr></tbody>
    </table>
  </div>
  <p v-if="bond" class="read-note">成本年化回报 XIRR 按真实结算日、实付成本及持有至到期的合同现金流测算（ACT/365），不表示票息已经到账。当前市值、盈亏、修正久期及 DV01 使用当前市场卖出侧估值。</p>
</template>
