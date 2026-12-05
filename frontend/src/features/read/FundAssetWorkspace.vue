<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import type { MetricDTO } from '../../api/types'
import AssetTabs from '../../components/AssetTabs.vue'
import InvestmentDate from '../../components/InvestmentDate.vue'
import MarketReferenceCards from '../../components/MarketReferenceCards.vue'
import MetricValue from '../../components/MetricValue.vue'
import FundChecks from '../settings/FundChecks.vue'
import DcaTable from './DcaTable.vue'
import HoldingsTable from './HoldingsTable.vue'
import ResourceFeedback from './ResourceFeedback.vue'
import type { Dca, Holding } from './assets'
import { fundTabs, type useFundWorkspace } from './fund-workspace'
import type { ReadTransport } from './resource'

type FundMetrics = { market_value: MetricDTO; total_cost: MetricDTO; unrealized_pl: MetricDTO; unrealized_return: MetricDTO;
  previous_day_delta: { equity?: string | null; gold?: string | null; business_date: string } | null }
const props = defineProps<{ module: 'equity' | 'gold'; client: ReadTransport; workspace: ReturnType<typeof useFundWorkspace<FundMetrics>>;
  name: string; holdings: readonly Holding[]; plans?: readonly Dca[]; hideSummary?: boolean; emptyDcaTitle?: string }>()
const { tab, page, value, data, checkView, riskError, riskBusy, purchaseGaps, refreshChecks, refresh, refreshAfterSave } = props.workspace
const ManualControls = defineAsyncComponent(() => import('./ManualControls.vue'))
const manual = ref<InstanceType<typeof ManualControls>>()
</script>

<template>
  <div class="read-page asset-page investment-page">
    <InvestmentDate :date="value?.valuation_date" />
    <MarketReferenceCards :group="module" :transport="client" />
    <slot name="overview" />
    <AssetTabs v-model="tab" :items="fundTabs" />
    <slot v-if="module === 'gold'" name="pool" />
    <ManualControls ref="manual" contextual :module="module" :transport="client" :assessment="value" @saved="(_, generation) => refreshAfterSave(undefined, generation)" />
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <div v-show="tab === 'holdings'" data-panel="holdings" role="tabpanel" class="asset-panel">
      <section v-if="data && !hideSummary" class="common-card" :aria-label="name + '持仓摘要'">
        <div class="metric-grid four">
          <MetricValue compact :label="name + '市值'" :metric="data.market_value" :delta="data.previous_day_delta?.[module]" :delta-date="data.previous_day_delta?.business_date" />
          <MetricValue compact label="总成本" :metric="data.total_cost" />
          <MetricValue compact signed label="浮动盈亏" :metric="data.unrealized_pl" />
          <MetricValue compact signed label="浮动收益率" :metric="data.unrealized_return" :decimals="2" />
        </div>
      </section>
      <section class="common-card">
        <div class="entry-toolbar"><slot v-if="data" name="holding-filters" /><button type="button" class="add-entry" :aria-label="!data || module === 'gold' ? '添加持仓' : undefined" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button></div>
        <p v-if="!data" class="read-note">持仓列表和指标在取得可用估值后展示。可先录入持仓事实。</p>
        <slot v-else name="holding-rows" :purchase-gaps="purchaseGaps" :manage="(row: Holding) => manual?.manageHolding(row)">
          <HoldingsTable compact hide-classification :rows="holdings" :purchase-gaps="purchaseGaps" @manage="manual?.manageHolding($event)" />
        </slot>
      </section>
      <div v-if="riskError && holdings.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
    </div>
    <div v-show="tab === 'dca'" data-panel="dca" role="tabpanel" class="asset-panel">
      <section class="common-card">
        <DcaTable v-if="plans" editable :purchase-gaps="purchaseGaps" :empty-title="emptyDcaTitle" :rows="plans" :holdings="holdings" @edit="manual?.editDca($event)" @remove="manual?.removeDca($event)">
          <template #actions><button type="button" class="add-entry" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></template>
        </DcaTable>
        <template v-else>
          <div class="entry-toolbar"><button type="button" class="add-entry" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></div>
          <p class="read-note">可先录入定投计划，列表在取得可用估值后展示。</p>
        </template>
      </section>
      <div v-if="riskError && plans?.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
      <FundChecks :module="module" section="dca" :view="checkView" @retry="refreshChecks" />
    </div>
    <slot v-if="module === 'equity'" name="pool" />
  </div>
</template>
