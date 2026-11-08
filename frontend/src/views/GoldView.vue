<script setup lang="ts">
import { computed, provide, ref, shallowRef } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import MarketReferenceCards from '../components/MarketReferenceCards.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import InvestmentSettlementForm from '../features/finance/InvestmentSettlementForm.vue'
import { goldData } from '../features/gold/contracts'
import { readEnvelope } from '../features/read/contracts'
import { explain } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import GoldFundPool from '../features/gold/GoldFundPool.vue'
import { goldMetadata } from '../features/gold/names'
import type { GoldPool } from '../features/gold/pool'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const pool = ref<InstanceType<typeof GoldFundPool>>()
const metadata = shallowRef<GoldPool | null>(null)
provide(goldMetadata, metadata)
const page = useResource(async () => readEnvelope(await client.request('/api/v1/gold/'), 'asset-read-v1', goldData))
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
async function refresh() { await Promise.all([page.refresh(), pool.value?.refresh()]) }
useAutoRefresh(refresh, () => page.busy.value)
</script>

<template><div class="read-page">
  <MarketReferenceCards group="gold" :transport="client" />
  <GoldFundPool ref="pool" :transport="client" @metadata="metadata = $event" />
  <ManualControls ref="manual" contextual module="gold" :transport="client" @saved="refresh" />
  <InvestmentSettlementForm module="gold" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>持仓与估值</h2>
      <div class="metric-grid"><MetricValue compact label="黄金市值" :metric="data.market_value" /><MetricValue compact label="总份额" :metric="data.units" /><MetricValue compact label="总成本" :metric="data.total_cost" /></div>
      <div class="metric-grid"><MetricValue compact label="浮动盈亏" :metric="data.unrealized_pl" /><MetricValue compact label="浮动收益率" :metric="data.unrealized_return" :decimals="2" /><MetricValue compact label="占投资资产比例" :metric="data.current_weight" /></div>
      <h3>黄金目标区间</h3><p>{{ explain(data.target_range, 'fraction') }}</p>
      <p class="read-note">当前比例由服务端按战略投资资产分母计算；个人总资产占比未提供，不以战略比例替代。目标区间随估值批次的策略版本保留。</p>
      <p class="read-note">汇总指标未保存或净值缺失时保持不可评估；逐只持仓事实可独立查看，不在页面补算。</p>
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>持仓黄金</h2><button type="button" @click="manual?.addHolding()">添加</button></div>
      <p class="read-note">仅跟踪当前投资基金。最新净值来自本次估值捕获的官方单位净值；黄金参考行情不替代基金净值。</p>
      <HoldingsTable compact editable hide-classification hide-archive :transport="client" :rows="data.funds" @edit="manual?.editHolding($event)" />
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>定投计划</h2><button type="button" @click="manual?.addDca()">添加</button></div>
      <DcaTable editable :rows="data.dca_plans" :holdings="data.funds" @edit="manual?.editDca($event)" /></section>
  </template>
</div></template>
