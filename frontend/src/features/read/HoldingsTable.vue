<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Holding } from './assets'
import MetricCell from './MetricCell.vue'
import NavReading from './NavReading.vue'
import { amount, label } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import { missingPurchaseEvidence } from './fund-evidence'
import { useCompactAssetLayout } from './compact-asset-layout'
import './holdings.css'

const goldIdentity = useGoldIdentity()
const props = defineProps<{ rows: readonly Holding[]; compact?: boolean; hideClassification?: boolean; purchaseGaps?: ReadonlySet<string> }>()
defineEmits<{ manage: [row: Holding] }>()
const navDates = computed(() => [...new Set(props.rows.map(row => row.nav?.as_of_date).filter(Boolean))].sort())
const compactLayout = useCompactAssetLayout()
const expanded = ref(new Set<string>())
function toggle(id: string) {
  if (expanded.value.has(id)) expanded.value.delete(id)
  else expanded.value.add(id)
}
</script>
<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <p v-if="navDates.length > 1" class="read-note holding-nav-range">
    持仓净值日期范围：{{ navDates[0] }} 至 {{ navDates.at(-1) }}
  </p>
  <ul v-if="rows.length" class="holding-list" role="list" aria-label="基金持仓明细">
    <li v-for="row in rows" :key="row.holding_id" class="holding-row fund-holding-row">
      <div class="holding-identity">
        <span v-if="compactLayout" class="category-badge" :class="row.module === 'gold' ? 'tone-gold' : 'tone-equity'" aria-hidden="true">
          <svg viewBox="0 0 24 24" focusable="false">
            <path v-if="row.module === 'gold'" d="m3 17 3-8h12l3 8H3Zm4-8 1-3h8l1 3" />
            <path v-else d="M4 5v14h16M7 15l4-4 3 2 6-6m-4 0h4v4" />
          </svg>
        </span>
        <strong>{{ row.asset_code ?? '代码未提供' }}</strong>
        <span>{{ goldIdentity(row.asset_code)?.name ?? holdingFundName(row.asset_code) }}</span>
        <small v-if="row.module === 'gold' && goldIdentity(row.asset_code)">{{ goldIdentity(row.asset_code)?.category }}</small>
        <small v-if="!hideClassification">{{ label(row.classification) }}</small>
      </div>
      <dl class="holding-metrics holding-market">
        <div><dt>当前市值</dt><dd class="holding-market-value" :data-empty="row.market_value?.value == null || undefined"><MetricCell :compact="compact" :metric="row.market_value" /></dd></div>
        <div v-show="!compactLayout || expanded.has(row.holding_id)" class="holding-nav"><dt>最新净值</dt><dd><NavReading :value="row.nav?.value" :date="row.nav?.as_of_date" /></dd></div>
      </dl>
      <div v-if="compactLayout" class="holding-footer holding-mobile-toggle">
        <button type="button" class="holding-details-toggle" :aria-expanded="expanded.has(row.holding_id)"
          :aria-label="'持仓详情，' + (row.asset_code ?? '代码未提供')" @click="toggle(row.holding_id)">
          <span aria-hidden="true">{{ expanded.has(row.holding_id) ? '▾' : '▸' }}</span> 持仓详情
        </button>
      </div>
      <dl v-show="!compactLayout || expanded.has(row.holding_id)" class="holding-metrics holding-facts">
        <div><dt>份额</dt><dd>{{ amount(row.units, 'fund_units') }}</dd></div>
        <div><dt>总成本</dt><dd>{{ amount(row.total_cost, 'CNY', 2) }}</dd></div>
        <div><dt>浮动盈亏</dt><dd><MetricCell :compact="compact" :metric="row.unrealized_pl" signed /></dd></div>
        <div><dt>浮动收益率</dt><dd><MetricCell :compact="compact" :metric="row.unrealized_return" :decimals="2" signed /></dd></div>
      </dl>
      <p v-if="missingPurchaseEvidence(purchaseGaps, row.holding_id)"
        v-show="!compactLayout || expanded.has(row.holding_id)" class="holding-note">
        申购状态缺少依据 · 本次估值未能核实申购公告或限额。
      </p>
      <div v-if="row.pending_fields.amount !== null || row.pending_fields.units !== null"
        v-show="!compactLayout || expanded.has(row.holding_id)" class="holding-footer">
        <details class="holding-pending">
          <summary>在途明细</summary>
          <small v-if="row.pending_fields.amount !== null">在途金额 {{ amount(row.pending_fields.amount, 'CNY', 2) }}</small>
          <small v-if="row.pending_fields.units !== null">在途份额 {{ amount(row.pending_fields.units, 'fund_units') }}</small>
          <small>在途归属 {{ label(row.pending_fields.attribution) }}</small>
        </details>
      </div>
      <div class="holding-actions">
        <span v-if="row.archived">已归档</span>
        <button v-else type="button" :aria-label="'管理持仓，' + (row.asset_code ?? '代码未提供')"
          @click="$emit('manage', row)">管理持仓</button>
      </div>
    </li>
  </ul>
</template>
