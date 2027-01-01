<script setup lang="ts">
import { computed, provide, ref, shallowRef } from 'vue'
import { api } from '../api/client'
import FundSummary from '../features/read/FundSummary.vue'
import FundAssetWorkspace from '../features/read/FundAssetWorkspace.vue'
import { useFundWorkspace } from '../features/read/fund-workspace'
import { goldData } from '../features/gold/contracts'
import type { ReadTransport } from '../features/read/resource'
import GoldFundPool, { useGoldPool } from '../features/gold/GoldFundPool.vue'
import { amount, fixedDecimal, percent } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { reportSum } from '../features/history/presentation'
import { maskMoney } from '../features/theme/privacy'
import { goldLabels, goldMetadata } from '../features/gold/names'
import type { GoldPool } from '../features/gold/pool'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const pool = ref<InstanceType<typeof GoldFundPool>>()
const quarter = useGoldPool(client, () => 'quarter')
const metadata = shallowRef<GoldPool | null>(null)
const catalog = computed(() => metadata.value ?? quarter.value.value)
provide(goldMetadata, catalog)
function identity(code: string | null) {
  return catalog.value?.rows.find(row => row.code === code) ?? goldLabels[code ?? '']
}
const workspace = useFundWorkspace(client, 'gold', goldData, () => pool.value?.refresh() ?? quarter.refresh())
const { tab, data } = workspace
const position = computed(() => intervalPosition(data.value?.current_weight.value, data.value?.target_range))
const groups = computed(() => {
  const rows = (data.value?.funds ?? []).map(row => ({
    group: identity(row.asset_code)?.group,
    value: row.market_value?.value,
  }))
  return ['domestic_gold', 'shanghai_gold'].map((key, index) => {
    const sum = rows.some(row => !row.group) ? null : reportSum(rows.filter(row => row.group === key).map(row => row.value))
    return { name: index ? '上海金' : '国内黄金', value: sum === null ? '待核验' : maskMoney(fixedDecimal(sum)) + ' 元' }
  })
})
</script>

<template>
  <FundAssetWorkspace hide-summary class="gold-page" module="gold" :client="client" :workspace="workspace" name="黄金" :holdings="data?.funds ?? []"
    :plans="data?.dca_plans" empty-dca-title="定投计划">
    <template #overview>
      <FundSummary v-if="data?.funds.length" :data="data" module="gold" name="黄金">
        <template #diagnostics>
          <div class="gold-band">
            <span>{{ position ? { LOW: '黄金低配', HIGH: '黄金高配', WITHIN: '目标区间内' }[position.direction] : '区间待核验' }}
              <template v-if="position && position.direction !== 'WITHIN'"> · 偏离 {{ percent(position.distance, 2) }} 个百分点</template>
            </span>
            <div class="range-track" aria-hidden="true">
              <i v-if="data.target_range.lower != null && data.target_range.upper != null"
                :style="{ left: percent(data.target_range.lower) + '%', right: (100 - Number(percent(data.target_range.upper))) + '%' }" />
              <b v-if="data.current_weight.value != null" :style="{ left: percent(data.current_weight.value) + '%' }" />
            </div>
          </div>
          <div class="gold-well">份额<strong>{{ amount(data.units.value, data.units.unit) }}</strong></div>
          <div v-for="group in groups" :key="group.name" class="gold-well">{{ group.name }}<strong data-metric-value>{{ group.value }}</strong></div>
          <div class="gold-index">
            <div v-for="row in data.funds.slice(0, 3)" :key="row.holding_id">
              <span>{{ row.asset_code ?? '代码未提供' }} · {{ identity(row.asset_code)?.name ?? '名称待核验' }}</span>
              <strong>{{ amount(row.market_value?.value ?? null, 'CNY', 2) }}</strong>
            </div>
          </div>
        </template>
      </FundSummary>
    </template>
    <template #pool>
      <div v-show="tab === 'pool'" data-panel="pool" role="tabpanel">
        <GoldFundPool ref="pool" :transport="client" :active="tab === 'pool'" @metadata="metadata = $event" />
      </div>
    </template>
  </FundAssetWorkspace>
</template>
