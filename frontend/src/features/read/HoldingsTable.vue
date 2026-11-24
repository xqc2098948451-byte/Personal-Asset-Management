<script setup lang="ts">
import type { Holding } from './assets'
import MetricCell from './MetricCell.vue'
import { amount, isExactZero, label } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import { missingPurchaseEvidence } from './fund-evidence'
const goldIdentity = useGoldIdentity()
import type { ReadTransport } from './resource'
defineProps<{ rows: readonly Holding[]; compact?: boolean; hideClassification?: boolean; hideArchive?: boolean;
  editable?: boolean; transport?: ReadTransport; purchaseGaps?: ReadonlySet<string> }>()
defineEmits<{ archive: [id: string]; closePosition: [id: string]; reducePosition: [id: string]; edit: [id: string] }>()
</script>
<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <div v-else class="table-scroll" tabindex="0" aria-label="基金持仓明细">
    <table class="holdings-table fund-holdings-table">
      <colgroup><col style="width:23%"><col style="width:12%"><col style="width:15%"><col style="width:15%"><col style="width:15%"><col style="width:13%"><col v-if="editable || !hideArchive" style="width:7%"></colgroup>
      <thead><tr><th>基金代码 / 名称</th><th class="numeric">份额</th>
      <th class="numeric holding-cost-column">总成本</th>
      <th class="numeric holding-market-column">当前市值</th><th class="numeric">浮动盈亏</th><th class="numeric">浮动收益率</th>
      <th v-if="editable || !hideArchive" class="action-column">操作</th></tr></thead>
      <tbody><tr v-for="row in rows" :key="row.holding_id"><th scope="row">{{ row.asset_code ?? '代码未提供' }}<small>{{ goldIdentity(row.asset_code)?.name ?? holdingFundName(row.asset_code) }}</small><small v-if="row.module === 'gold' && goldIdentity(row.asset_code)">{{ goldIdentity(row.asset_code)?.category }}</small><small v-if="!hideClassification">{{ label(row.classification) }}</small>
        <small v-if="missingPurchaseEvidence(purchaseGaps, row.holding_id)">申购状态缺少依据 · 本次估值未能核实申购公告或限额。</small>
        <details v-if="row.pending_fields.amount !== null || row.pending_fields.units !== null" class="holding-pending"><summary>在途明细</summary>
          <small v-if="row.pending_fields.amount !== null">在途金额 {{ amount(row.pending_fields.amount, 'CNY', 2) }}</small>
          <small v-if="row.pending_fields.units !== null">在途份额 {{ amount(row.pending_fields.units, 'fund_units') }}</small>
          <small>在途归属 {{ label(row.pending_fields.attribution) }}</small>
        </details></th>
        <td class="numeric">{{ amount(row.units, 'fund_units') }}</td>
        <td class="numeric holding-cost-column">{{ amount(row.total_cost, 'CNY', 2) }}</td>
        <td class="numeric holding-market-column"><MetricCell :compact="compact" :metric="row.market_value" /></td>
        <td class="numeric"><MetricCell :compact="compact" :metric="row.unrealized_pl" /></td>
        <td class="numeric"><MetricCell :compact="compact" :metric="row.unrealized_return" :decimals="2" /></td>
        <td v-if="editable || !hideArchive" class="action-column"><div v-if="!row.archived" class="table-row-actions">
          <button v-if="editable" type="button" @click="$emit('edit', row.holding_id)">校对</button>
          <button v-if="!hideArchive && isExactZero(row.units) && isExactZero(row.total_cost) && row.pending_fields.amount === null && row.pending_fields.units === null" type="button" @click="$emit('archive', row.holding_id)">归档</button>
          <template v-else-if="editable && row.units !== null && !isExactZero(row.units)">
            <button type="button" @click="$emit('reducePosition', row.holding_id)">减仓</button>
            <button type="button" @click="$emit('closePosition', row.holding_id)">清仓并删除</button>
          </template>
        </div><span v-else>已归档</span></td>
      </tr></tbody>
    </table>
  </div>
</template>
