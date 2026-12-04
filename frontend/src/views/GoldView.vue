<script setup lang="ts">
import { computed, defineAsyncComponent, provide, ref, shallowRef } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import MarketReferenceCards from '../components/MarketReferenceCards.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import FundChecks from '../features/settings/FundChecks.vue'
import { useFundEvidence } from '../features/read/fund-evidence'
import type ManualControlsComponent from '../features/read/ManualControls.vue'
const ManualControls = defineAsyncComponent(() => import('../features/read/ManualControls.vue'))
import AssetTabs from '../components/AssetTabs.vue'
import InvestmentDate from '../components/InvestmentDate.vue'
import { goldData } from '../features/gold/contracts'
import { readEnvelope } from '../features/read/contracts'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import GoldFundPool from '../features/gold/GoldFundPool.vue'
import { goldMetadata } from '../features/gold/names'
import type { GoldPool } from '../features/gold/pool'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const tab = ref('holdings'), tabs = [{value:'holdings',name:'持仓'}, {value:'dca',name:'定投计划'}, {value:'pool',name:'基金池'}]
const manual = ref<InstanceType<typeof ManualControlsComponent>>()
const pool = ref<InstanceType<typeof GoldFundPool>>()
const metadata = shallowRef<GoldPool | null>(null)
provide(goldMetadata, metadata)
const page = useResource(async () => readEnvelope(await client.request('/api/v1/gold/'), 'asset-read-v1', goldData), { key: 'gold:overview', transport: client })
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
const { checkView, riskError, riskBusy, purchaseGaps, refreshChecks, refresh: refreshEvidence } = useFundEvidence(client, value)
async function refresh() { await Promise.all([page.refresh(), refreshEvidence(), pool.value?.refresh()]) }
const refreshAfterSave = usePostSaveRefresh(refresh, () => value.value?.data_generation, client)
useAutoRefresh(refresh, () => page.busy.value)
</script>

<template><div class="read-page asset-page investment-page">
  <InvestmentDate :date="value?.valuation_date" />
  <MarketReferenceCards group="gold" :transport="client" />
  <AssetTabs v-model="tab" :items="tabs" />
  <div v-show="tab === 'pool'" data-panel="pool" role="tabpanel">
    <GoldFundPool ref="pool" :transport="client" :active="tab === 'pool'" @metadata="metadata = $event" />
  </div>
  <ManualControls ref="manual" contextual module="gold" :transport="client" :assessment="value" @saved="(_, generation) => refreshAfterSave(undefined, generation)" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <div v-show="tab === 'holdings'" data-panel="holdings" role="tabpanel" class="asset-panel">
    <section v-if="!data" class="common-card">
      <div class="entry-toolbar"><button type="button" class="add-entry" aria-label="添加持仓" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
      <p class="read-note">持仓列表和指标在取得可用估值后展示。可先录入持仓事实。</p>
    </section>
    <template v-else>
    <section v-if="data.funds.length > 0" class="common-card" aria-label="黄金持仓摘要">
      <div class="metric-grid four">
        <MetricValue compact label="黄金市值" :metric="data.market_value"
          :delta="data.previous_day_delta?.gold" :delta-date="data.previous_day_delta?.business_date" />
        <MetricValue compact label="总成本" :metric="data.total_cost" />
        <MetricValue compact signed label="浮动盈亏" :metric="data.unrealized_pl" />
        <MetricValue compact signed label="浮动收益率" :metric="data.unrealized_return" :decimals="2" />
      </div>
    </section>
    <section class="common-card"><div class="entry-toolbar"><button type="button" class="add-entry" aria-label="添加持仓" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
      <HoldingsTable compact hide-classification :rows="data.funds" :purchase-gaps="purchaseGaps" @manage="manual?.manageHolding($event)" />
    </section>
    </template>
    <div v-if="riskError && data?.funds.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
  </div>
  <div v-show="tab === 'dca'" data-panel="dca" role="tabpanel" class="asset-panel">
    <section class="common-card">
      <template v-if="!data">
        <div class="entry-toolbar"><button type="button" class="add-entry" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></div>
        <p class="read-note">可先录入定投计划，列表在取得可用估值后展示。</p>
      </template>
      <DcaTable v-else editable :purchase-gaps="purchaseGaps" empty-title="定投计划" :rows="data.dca_plans" :holdings="data.funds" @edit="manual?.editDca($event)" @remove="manual?.removeDca($event)" ><template #actions><button type="button" class="add-entry" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></template></DcaTable>
    </section>
    <div v-if="riskError && data?.dca_plans.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
    <FundChecks module="gold" section="dca" :view="checkView" @retry="refreshChecks" />
  </div>
</div></template>
<style scoped>
:deep(.market-reference-price > small:not(.reference-date)) { margin-inline-start: .25em; }
</style>
