<script setup lang="ts">
import { computed, provide, ref, shallowRef } from 'vue'
import { api } from '../api/client'
import FundAssetWorkspace from '../features/read/FundAssetWorkspace.vue'
import { useFundWorkspace } from '../features/read/fund-workspace'
import { goldData } from '../features/gold/contracts'
import type { ReadTransport } from '../features/read/resource'
import GoldFundPool, { useGoldPool } from '../features/gold/GoldFundPool.vue'
import { goldMetadata } from '../features/gold/names'
import type { GoldPool } from '../features/gold/pool'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const pool = ref<InstanceType<typeof GoldFundPool>>()
const quarter = useGoldPool(client, () => 'quarter')
const metadata = shallowRef<GoldPool | null>(null)
provide(goldMetadata, computed(() => metadata.value ?? quarter.value.value))
const workspace = useFundWorkspace(client, 'gold', goldData, () => pool.value?.refresh() ?? quarter.refresh())
const { tab, data } = workspace
</script>

<template>
  <FundAssetWorkspace module="gold" :client="client" :workspace="workspace" name="黄金" :holdings="data?.funds ?? []"
    :plans="data?.dca_plans" :hide-summary="!data?.funds.length" empty-dca-title="定投计划">
    <template #pool>
      <div v-show="tab === 'pool'" data-panel="pool" role="tabpanel">
        <GoldFundPool ref="pool" :transport="client" :active="tab === 'pool'" @metadata="metadata = $event" />
      </div>
    </template>
  </FundAssetWorkspace>
</template>
