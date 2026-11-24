<script setup lang="ts">
import type { Holding } from './assets'
import MetricCell from './MetricCell.vue'
import { amount, isExactZero, label } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import { missingPurchaseEvidence } from './fund-evidence'
import type { ReadTransport } from './resource'
import './holdings.css'

const goldIdentity = useGoldIdentity()
defineProps<{ rows: readonly Holding[]; compact?: boolean; hideClassification?: boolean; hideArchive?: boolean;
  editable?: boolean; transport?: ReadTransport; purchaseGaps?: ReadonlySet<string> }>()
defineEmits<{ archive: [id: string]; closePosition: [id: string]; reducePosition: [id: string]; edit: [id: string] }>()
</script>
<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <ul v-else class="holding-list" role="list" aria-label="基金持仓明细">
    <li v-for="row in rows" :key="row.holding_id" class="holding-row">
      <div class="holding-identity">
        <strong>{{ row.asset_code ?? '代码未提供' }}</strong>
        <span>{{ goldIdentity(row.asset_code)?.name ?? holdingFundName(row.asset_code) }}</span>
        <small v-if="row.module === 'gold' && goldIdentity(row.asset_code)">{{ goldIdentity(row.asset_code)?.category }}</small>
        <small v-if="!hideClassification">{{ label(row.classification) }}</small>
      </div>
      <dl class="holding-metrics holding-market">
        <div><dt>当前市值</dt><dd><MetricCell :compact="compact" :metric="row.market_value" /></dd></div>
      </dl>
      <dl class="holding-metrics holding-facts">
        <div><dt>份额</dt><dd>{{ amount(row.units, 'fund_units') }}</dd></div>
        <div><dt>总成本</dt><dd>{{ amount(row.total_cost, 'CNY', 2) }}</dd></div>
        <div><dt>浮动盈亏</dt><dd><MetricCell :compact="compact" :metric="row.unrealized_pl" /></dd></div>
        <div><dt>浮动收益率</dt><dd><MetricCell :compact="compact" :metric="row.unrealized_return" :decimals="2" /></dd></div>
      </dl>
      <p v-if="missingPurchaseEvidence(purchaseGaps, row.holding_id)" class="holding-note">
        申购状态缺少依据 · 本次估值未能核实申购公告或限额。
      </p>
      <div class="holding-footer">
        <details v-if="row.pending_fields.amount !== null || row.pending_fields.units !== null" class="holding-pending">
          <summary>在途明细</summary>
          <small v-if="row.pending_fields.amount !== null">在途金额 {{ amount(row.pending_fields.amount, 'CNY', 2) }}</small>
          <small v-if="row.pending_fields.units !== null">在途份额 {{ amount(row.pending_fields.units, 'fund_units') }}</small>
          <small>在途归属 {{ label(row.pending_fields.attribution) }}</small>
        </details>
        <div v-if="editable || !hideArchive" class="holding-actions">
          <span v-if="row.archived">已归档</span>
          <template v-else>
            <button v-if="editable" type="button" :aria-label="'校对，' + (row.asset_code ?? '代码未提供')"
              @click="$emit('edit', row.holding_id)">校对</button>
            <button v-if="!hideArchive && isExactZero(row.units) && isExactZero(row.total_cost) && row.pending_fields.amount === null && row.pending_fields.units === null"
              type="button" :aria-label="'归档，' + (row.asset_code ?? '代码未提供')" @click="$emit('archive', row.holding_id)">归档</button>
            <template v-else-if="editable && row.units !== null && !isExactZero(row.units)">
              <button type="button" :aria-label="'减仓，' + (row.asset_code ?? '代码未提供')"
                @click="$emit('reducePosition', row.holding_id)">减仓</button>
              <button type="button" class="holding-action-danger" :aria-label="'清仓并删除，' + (row.asset_code ?? '代码未提供')"
                @click="$emit('closePosition', row.holding_id)">清仓并删除</button>
            </template>
          </template>
        </div>
      </div>
    </li>
  </ul>
</template>
