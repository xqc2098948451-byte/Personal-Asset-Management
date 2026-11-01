<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import DataStatusBadge from '../components/DataStatusBadge.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { goldData } from '../features/gold/contracts'
import { readEnvelope } from '../features/read/contracts'
import { explain } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/gold/'), 'asset-read-v1', goldData))
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
async function refresh() { await page.refresh() }
useAutoRefresh(refresh, () => page.busy.value)
</script>

<template><div class="read-page">
  <ManualControls ref="manual" contextual module="gold" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>持仓与估值</h2><DataStatusBadge hide-unavailable :status="data.data_status" :as-of-date="value.valuation_date" />
      <div class="metric-grid"><MetricValue compact label="黄金市值" :metric="data.market_value" /><MetricValue compact label="总份额" :metric="data.units" /><MetricValue compact label="总成本" :metric="data.total_cost" /></div>
      <div class="metric-grid"><MetricValue compact label="浮动盈亏" :metric="data.unrealized_pl" /><MetricValue compact label="浮动收益率" :metric="data.unrealized_return" :decimals="2" /><MetricValue compact label="占投资资产比例" :metric="data.current_weight" /></div>
      <h3>黄金目标区间</h3><p>{{ explain(data.target_range, 'fraction') }}</p>
      <p class="read-note">当前比例由服务端按战略投资资产分母计算；个人总资产占比未提供，不以战略比例替代。目标区间随估值批次的策略版本保留。</p>
      <p class="read-note">汇总指标未保存或净值缺失时保持不可评估；逐只持仓事实可独立查看，不在页面补算。</p>
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>持仓黄金</h2><button type="button" @click="manual?.addHolding()">添加</button></div>
      <p class="read-note">仅跟踪当前投资基金。最新净值及净值日期来自本次估值捕获的官方单位净值；黄金参考行情不替代基金净值。</p>
      <p class="read-note">黄金参考行情暂不可用：当前估值接口未提供独立参考行情，不影响按已捕获的基金净值展示估值。</p>
      <HoldingsTable compact editable :rows="data.funds" @edit="manual?.editHolding($event)" @archive="manual?.archive($event)" />
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>定投计划</h2><button type="button" @click="manual?.addDca()">添加</button></div>
      <DcaTable editable :rows="data.dca_plans" :holdings="data.funds" @edit="manual?.editDca($event)" /></section>
    <section class="common-card"><h2>人工确认与数据日期</h2><p class="read-note">按月确认基金代码、份额、总成本和在途事实。沿用与编辑先生成草稿，保存后才更新本模块确认日期；高影响修改需额外确认。</p>
      <p v-if="!data.last_confirmation.length" class="read-empty">尚无人工确认记录。</p>
      <ul v-else><li v-for="confirmation in data.last_confirmation" :key="confirmation.id">事实截至 {{ confirmation.as_of_date }}；实际确认时间 {{ confirmation.confirmed_at }}</li></ul>
      <p class="read-note">在途资金归属、现金是否已包含及成本是否已包含按已确认事实展示；未知归属不推定为已到账或已投资。</p>
    </section>
  </template>
</div></template>
