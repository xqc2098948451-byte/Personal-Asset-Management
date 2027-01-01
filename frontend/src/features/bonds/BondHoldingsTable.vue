<script setup lang="ts">
import { privacyMode } from '../theme/privacy'
import LineIcon from '../../components/LineIcon.vue'
import { ref } from 'vue'
import { bondBanks, defaultBondBank, type BondBankCode } from '../../api/bond-banks'
import type { Holding } from '../read/assets'
import MetricCell from '../read/MetricCell.vue'
import { amount, fixedDecimal, reason } from '../read/format'
import { useCompactAssetLayout } from '../read/compact-asset-layout'
import '../read/holdings.css'

defineProps<{ rows: readonly (Holding & { bank_code?: BondBankCode })[]; names?: ReadonlyMap<string, string> }>()
defineEmits<{ manage: [row: Holding] }>()
const expanded = ref(new Set<string>())
const compactLayout = useCompactAssetLayout()
function money(value: string | null | undefined) {
  if (privacyMode.value && value != null) return '****'
  return value == null ? '未提供' : fixedDecimal(value, 2).replace(/\B(?=(\d{3})+\.)/g, ',')
}
function toggle(id: string) {
  if (expanded.value.has(id)) expanded.value.delete(id)
  else expanded.value.add(id)
}
</script>

<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <div v-if="rows.length && !compactLayout" class="blotter-head" aria-hidden="true">
    <span>债券 / 银行</span><span>市值（元）</span>
    <div><span>浮动盈亏</span><span>收益率</span><span>成本年化 XIRR</span></div>
    <span>操作</span>
  </div>
  <ul v-if="rows.length" class="holding-list" :class="compactLayout ? 'hair-list' : 'blotter-tbl'" role="list" aria-label="债券持仓明细">
    <li v-for="row in rows" :key="row.holding_id" class="holding-row bond-holding-row ledger-row">
      <div class="holding-identity bond-identity">
        <span v-if="compactLayout" class="category-badge tone-bond" aria-hidden="true">
          <LineIcon name="bond" />
        </span>
        <strong>{{ (row.asset_code && names?.get(row.asset_code)) || row.asset_code || '代码未提供' }}</strong>
        <small v-if="row.asset_code && names?.has(row.asset_code)">{{ row.asset_code }}</small>
        <small>开户行 {{ bondBanks[row.bank_code ?? defaultBondBank] }}</small>
      </div>
      <dl class="holding-metrics holding-market">
        <div><dt>市值（元）</dt><dd class="holding-market-value" :data-empty="row.market_value?.value == null || undefined">{{ money(row.market_value?.value) }}</dd></div>
      </dl>
      <dl v-show="!compactLayout || expanded.has(row.holding_id)" class="holding-metrics holding-facts">
        <div><dt>浮动盈亏</dt><dd><MetricCell :metric="row.unrealized_pl" signed /></dd></div>
        <div><dt>浮动收益率</dt><dd><MetricCell :metric="row.unrealized_return" signed /></dd></div>
        <div><dt>成本年化回报 XIRR</dt><dd>
          <MetricCell v-if="row.cost_xirr?.value != null" :metric="row.cost_xirr" signed />
          <template v-else>未知<small>{{ row.cost_xirr ? reason(row.cost_xirr.not_evaluated_reason) : '未提供买入成本回报指标' }}</small></template>
        </dd></div>
      </dl>
      <div class="holding-actions">
        <span v-if="row.archived">已归档</span>
        <button v-else type="button" :aria-label="'管理持仓，' + (row.asset_code ?? '代码未提供')"
          @click="$emit('manage', row)">管理持仓</button>
      </div>
      <div class="holding-footer">
        <button type="button" class="holding-details-toggle" :aria-expanded="expanded.has(row.holding_id)"
          :aria-label="'持仓详情，' + (row.asset_code ?? '代码未提供')" @click="toggle(row.holding_id)">
          <span aria-hidden="true">{{ expanded.has(row.holding_id) ? '▾' : '▸' }}</span> 持仓详情
        </button>
      </div>
      <dl v-if="expanded.has(row.holding_id)" class="holding-metrics holding-details kv-2split">
        <div><dt>买入成本（元）</dt><dd>{{ money(row.total_cost) }}</dd></div>
        <div><dt>面额</dt><dd>{{ amount(row.face_amount, 'CNY', 2) }}</dd></div>
        <div><dt>修正久期</dt><dd>{{ amount(row.modified_duration?.value ?? null, 'years', 2) }}</dd></div>
        <div><dt>到期日期</dt><dd>{{ row.maturity_date ?? (row.maturity_reason === 'MATURITY_SOURCE_CONFLICT' ? '资料日期冲突' : '未提供') }}</dd></div>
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
</template>
