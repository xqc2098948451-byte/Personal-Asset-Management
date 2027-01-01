<script setup lang="ts">
import LineIcon from '../../components/LineIcon.vue'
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

const seals = [...'壹贰叁肆伍陆柒捌玖拾']
const goldIdentity = useGoldIdentity()
const props = defineProps<{ rows: readonly Holding[]; compact?: boolean; hideClassification?: boolean; manageDisabled?: boolean; purchaseGaps?: ReadonlySet<string> }>()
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
  <p v-if="!rows.length" role="status" class="read-empty">暂无当前持仓。</p>
  <p v-if="navDates.length > 1" class="read-note holding-nav-range">
    持仓净值日期范围：{{ navDates[0] }} 至 {{ navDates.at(-1) }}
  </p>
  <div v-if="!compactLayout && rows[0]?.module === 'gold'" class="blotter-head" aria-hidden="true">
    <span>基金 / 代码</span><span>市值 / 净值</span>
    <div><span>份额</span><span>总成本</span><span>浮动盈亏</span><span>收益率</span></div>
    <span>操作</span>
  </div>
  <ul v-if="rows.length" class="holding-list" :class="compactLayout ? 'hair-list' : 'blotter-tbl'" role="list" aria-label="基金持仓明细">
    <li v-for="(row, index) in rows" :key="row.holding_id" class="holding-row fund-holding-row ledger-row">
      <div class="holding-identity">
        <button v-if="row.module === 'equity'" type="button" class="ledger-seal" :aria-expanded="expanded.has(row.holding_id)"
          :aria-label="'持仓详情，' + row.asset_code" @click="toggle(row.holding_id)">{{ seals[index] ?? index + 1 }}</button>
        <span v-else-if="compactLayout" class="category-badge" :class="row.module === 'gold' ? 'tone-gold' : 'tone-equity'" aria-hidden="true">
          <LineIcon name="gold" />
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
      <div v-if="compactLayout && row.module !== 'equity'" class="holding-footer holding-mobile-toggle">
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
      <dl v-if="row.module === 'equity' && expanded.has(row.holding_id)" class="kv-2split ledger-detail">
        <div class="kv-row"><dt>基金类别</dt><dd>{{ label(row.classification) }}</dd></div>
        <div class="kv-row"><dt>净值日期</dt><dd>{{ row.nav?.as_of_date ?? '未提供' }}</dd></div>
      </dl>
      <div class="holding-actions">
        <span v-if="row.archived">已归档</span>
        <button v-else type="button" :disabled="manageDisabled" :aria-label="'管理持仓，' + (row.asset_code ?? '代码未提供')"
          @click="$emit('manage', row)">管理持仓</button>
      </div>
    </li>
  </ul>
</template>
