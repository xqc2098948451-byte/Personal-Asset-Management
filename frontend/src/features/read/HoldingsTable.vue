<script setup lang="ts">
import type { Holding } from './assets'
import MetricCell from './MetricCell.vue'
import { amount, label, reason } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import GoldNameSource from '../gold/GoldNameSource.vue'
const goldIdentity = useGoldIdentity()
import type { ReadTransport } from './resource'
defineProps<{ rows: readonly Holding[]; bond?: boolean; compact?: boolean; hideClassification?: boolean; hideArchive?: boolean;
  editable?: boolean; transport?: ReadTransport }>()
defineEmits<{ archive: [id: string]; edit: [id: string] }>()
</script>
<template>
  <p v-if="!rows.length" class="read-empty">暂无当前持仓。</p>
  <div v-else class="table-scroll" tabindex="0" :aria-label="bond ? '债券持仓明细' : '基金持仓明细'">
    <table class="holdings-table" :class="{ 'bond-holdings-table': bond }"><thead><tr><th>{{ bond ? '债券代码' : hideClassification ? '基金代码 / 名称' : '基金代码 / 名称 / 战略桶' }}</th><th class="numeric">{{ bond ? '面额' : '份额' }}</th><th class="numeric holding-cost-column">总成本</th><th class="numeric holding-market-column">当前市值</th><th>浮动盈亏</th><th>浮动收益率</th>
      <template v-if="bond"><th>成本年化回报 XIRR</th><th>修正久期</th><th>DV01</th></template><template v-else><th>最新净值</th><th>在途事实 / 归属</th></template><th v-if="editable || !hideArchive" class="action-column">操作</th></tr></thead>
      <tbody><tr v-for="row in rows" :key="row.holding_id"><th scope="row">{{ row.asset_code ?? '代码未提供' }}<small v-if="!bond">{{ goldIdentity(row.asset_code)?.name ?? holdingFundName(row.asset_code) }}</small><small v-if="row.module === 'gold' && goldIdentity(row.asset_code)">{{ goldIdentity(row.asset_code)?.category }}</small><GoldNameSource v-if="row.module === 'gold'" :code="row.asset_code" /><small v-if="!hideClassification">{{ label(row.classification) }}</small></th>
        <td class="numeric">{{ amount(bond ? row.face_amount : row.units, bond ? 'CNY' : 'fund_units') }}</td><td class="numeric holding-cost-column">{{ amount(row.total_cost, 'CNY', 2) }}</td>
        <td class="numeric holding-market-column"><MetricCell :compact="compact" :metric="row.market_value" /></td><td><MetricCell :compact="compact" :metric="row.unrealized_pl" /></td><td><MetricCell :compact="compact" :metric="row.unrealized_return" :decimals="2" /></td>
        <template v-if="bond"><td><MetricCell v-if="row.cost_xirr?.value != null" :compact="compact" :metric="row.cost_xirr" /><span v-else>未知<small>{{ row.cost_xirr ? reason(row.cost_xirr.not_evaluated_reason) : '未提供买入成本回报指标' }}</small></span></td><td><MetricCell :compact="compact" :metric="row.modified_duration" /></td><td><MetricCell :compact="compact" :metric="row.dv01" /></td></template>
        <template v-else><td>{{ row.nav ? amount(row.nav.value, row.nav.unit) : '未提供' }}<small v-if="row.nav?.value === null">{{ reason(row.nav.reason) }}</small></td>
          <td>{{ row.pending_fields.kind === 'NONE' ? '无在途' : row.pending_fields.kind === 'AMOUNT' ? amount(row.pending_fields.amount) : row.pending_fields.kind === 'UNITS' ? amount(row.pending_fields.units, 'fund_units') : '在途类型未提供' }}
            <small>归属：{{ label(row.pending_fields.attribution) }}</small><small>现金已包含：{{ label(row.pending_fields.included_in_cash) }}；成本已包含：{{ label(row.pending_fields.included_in_total_cost) }}</small></td></template>
        <td v-if="editable || !hideArchive" class="action-column"><div v-if="!row.archived" class="table-row-actions">
          <button v-if="editable" type="button" @click="$emit('edit', row.holding_id)">修改</button>
          <button v-if="!hideArchive" type="button" @click="$emit('archive', row.holding_id)">归档</button>
        </div><span v-else>已归档</span></td>
      </tr></tbody>
    </table>
  </div>
  <p class="read-note">仅展示估值批次捕获的账户事实。{{ hideArchive ? '持仓数据可通过添加或修改更新；未取得的数据保留未知。' : '归档需要预览和确认，不代表已卖出；未取得的数据保留未知。' }}</p>
  <p v-if="bond" class="read-note">成本年化回报 XIRR 按真实结算日、实付成本及持有至到期的合同现金流测算（ACT/365），不表示票息已经到账。当前市值、盈亏、修正久期及 DV01 使用当前市场卖出侧估值。</p>
</template>
