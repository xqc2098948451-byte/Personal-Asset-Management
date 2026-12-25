<script setup lang="ts">
import { cloneVNode, computed, h, useSlots, defineAsyncComponent, ref, watch } from 'vue'
import type { ApiClient } from '../../api/client'
import type { MetricDTO } from '../../api/types'
import AssetTabs from '../../components/AssetTabs.vue'
import InvestmentDate from '../../components/InvestmentDate.vue'
import MetricValue from '../../components/MetricValue.vue'
import MetricGrid from '../../components/MetricGrid.vue'
import FundChecks from '../settings/FundChecks.vue'
import DcaTable from './DcaTable.vue'
import HoldingsTable from './HoldingsTable.vue'
import ResourceFeedback from './ResourceFeedback.vue'
import type { Dca, Holding } from './assets'
import { fundTabs, type useFundWorkspace } from './fund-workspace'
import type { ReadTransport } from './resource'
import './asset-bento.css'

type FundMetrics = { market_value: MetricDTO; total_cost: MetricDTO; unrealized_pl: MetricDTO; unrealized_return: MetricDTO;
  previous_day_delta: { equity?: string | null; gold?: string | null; business_date: string } | null }
type PreviewClient = Pick<ApiClient, 'uploadPdf' | 'state'>
const props = defineProps<{ module: 'equity' | 'gold'; client: ReadTransport & Partial<PreviewClient>; workspace: ReturnType<typeof useFundWorkspace<FundMetrics>>;
  name: string; holdings: readonly Holding[]; plans?: readonly Dca[]; hideSummary?: boolean; emptyDcaTitle?: string }>()
const { tab, page, value, data, checkView, riskError, riskBusy, purchaseGaps, refreshChecks, refresh, refreshAfterSave } = props.workspace
const ManualControls = defineAsyncComponent(() => import('./ManualControls.vue'))
const manual = ref<InstanceType<typeof ManualControls>>()
const StatementDrawer = defineAsyncComponent(() => import('../manual/statements/StatementReconciliationDrawer.vue'))
const statementOpen = ref(false)
function supportsPreview(client: Partial<PreviewClient>): client is PreviewClient {
  return typeof client.uploadPdf === 'function' && !!client.state
}
const poolVisited = ref(false)
watch(tab, selected => { if (selected === 'pool') poolVisited.value = true }, { immediate: true })
const slots = useSlots()
function PoolPanel() {
  const panel = poolVisited.value && slots.pool?.().find(node => node.props?.role === 'tabpanel')
  const attrs = { id: props.module + '-panel-pool', 'aria-labelledby': props.module + '-tab-pool' }
  return panel ? cloneVNode(panel, attrs) : h('div', { ...attrs, hidden: true, role: 'tabpanel' })
}
const metrics = computed(() => {
  const current = data.value
  if (!current) return []
  return [
    { label: '\u603b\u6210\u672c', metric: current.total_cost },
    { label: '\u6d6e\u52a8\u76c8\u4e8f', metric: current.unrealized_pl, signed: true },
    { label: '\u6d6e\u52a8\u6536\u76ca\u7387', metric: current.unrealized_return, signed: true, decimals: 2 },
  ]
})
</script>

<template>
  <div class="read-page asset-page investment-page asset-bento-page">
    <section v-if="data && !hideSummary" class="fund-metrics bento-card asset-card" :aria-label="name + '持仓摘要'">
      <header class="fund-header">
        <MetricValue compact :label="name + '市值'" :metric="data.market_value" :delta="data.previous_day_delta?.[module]"
          :delta-date="data.previous_day_delta?.business_date" />
        <InvestmentDate :date="value?.valuation_date" />
      </header>
      <MetricGrid :items="metrics" />
    </section>
    <InvestmentDate v-else :date="value?.valuation_date" />
    <slot name="overview" />
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <AssetTabs :id-prefix="module" v-model="tab" :items="fundTabs" />
    <ManualControls ref="manual" contextual :module="module" :transport="client" :assessment="value" @saved="(_, generation) => refreshAfterSave(undefined, generation)" />
    <StatementDrawer v-if="statementOpen && supportsPreview(client)" :module="module" :client="client"
      :holdings="holdings" :on-manage-holding="row => manual?.manageHolding(row)" @close="statementOpen = false" />
    <div v-show="tab === 'holdings'" data-panel="holdings" :id="module + '-panel-holdings'" :aria-labelledby="module + '-tab-holdings'" role="tabpanel" class="asset-panel">
      <section class="common-card bento-card asset-card">
        <div v-if="holdings.length || supportsPreview(client)" class="entry-toolbar">
          <slot v-if="holdings.length && data" name="holding-filters" />
          <button v-if="supportsPreview(client)" type="button" class="statement-entry" aria-haspopup="dialog"
            :disabled="!manual" @click="statementOpen = true">官方对账单</button>
          <button v-if="holdings.length" type="button" class="add-entry" :aria-label="!data || module === 'gold' ? '添加持仓' : undefined" :disabled="!manual" @click="manual?.addHolding()"><span aria-hidden="true">＋</span> 添加持仓</button>
        </div>
        <div v-if="!holdings.length" class="read-empty fund-empty">
          <span role="status">{{ data ? '暂无当前持仓。' : '持仓列表和指标在取得可用估值后展示。可先录入持仓事实。' }}</span>
          <button type="button" class="add-entry" aria-label="添加持仓" :disabled="!manual" @click="manual?.addHolding()">＋ 添加持仓</button>
        </div>
        <slot v-else name="holding-rows" :purchase-gaps="purchaseGaps" :manage-disabled="!manual" :manage="(row: Holding) => manual?.manageHolding(row)">
          <HoldingsTable compact hide-classification :rows="holdings" :manage-disabled="!manual" :purchase-gaps="purchaseGaps" @manage="manual?.manageHolding($event)" />
        </slot>
      </section>
      <div v-if="riskError && holdings.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
    </div>
    <div v-show="tab === 'dca'" data-panel="dca" :id="module + '-panel-dca'" :aria-labelledby="module + '-tab-dca'" role="tabpanel" class="asset-panel">
      <section class="common-card bento-card asset-card">
        <DcaTable v-if="plans?.length" editable :purchase-gaps="purchaseGaps" :empty-title="emptyDcaTitle" :rows="plans" :holdings="holdings" @edit="manual?.editDca($event)" @remove="manual?.removeDca($event)">
          <template #actions><button type="button" class="add-entry" :disabled="!manual" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button></template>
        </DcaTable>
        <div v-else class="read-empty fund-empty">
          <h2 v-if="emptyDcaTitle">{{ emptyDcaTitle }}</h2>
          <span role="status">{{ plans ? '暂无定投计划。' : '可先录入定投计划，列表在取得可用估值后展示。' }}</span>
          <button type="button" class="add-entry" :disabled="!manual" @click="manual?.addDca()"><span aria-hidden="true">＋</span> 添加定投</button>
        </div>
      </section>
      <div v-if="riskError && plans?.length" role="alert" class="error-message">{{ riskError }} <button type="button" :disabled="riskBusy || page.busy.value" @click="refresh">重试读取</button></div>
      <FundChecks :module="module" section="dca" :view="checkView" @retry="refreshChecks" />
    </div>
    <PoolPanel />
  </div>
</template>

<style scoped>
.statement-entry { font-size: 13px; min-height: 34px; padding: 5px 10px; color: var(--pam-link); background: transparent; }
</style>
