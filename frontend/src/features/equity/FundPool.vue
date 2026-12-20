<script setup lang="ts">
import { provide, ref } from 'vue'
import { api } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import type { sameRun } from '../read/contracts'
import UsFundPool from './UsFundPool.vue'
import DividendResearch from './DividendResearch.vue'
import type { ReturnKind } from './pool-presentation'
import { createPoolFeeReader } from './fee-sort'

const props = withDefaults(defineProps<{ transport?: ReadTransport; context?: Parameters<typeof sameRun>[0]; active?: boolean }>(), { active: true })
const usBuckets = ['sp500', 'nasdaq100'] as const
type Bucket = typeof usBuckets[number] | 'dividend'
const bucket = ref<Bucket>('sp500')
const visited = ref(new Set<Bucket>(['sp500']))
const kind = ref<ReturnKind>('quarter')
const purchaseStatus = ref('ALL')
const resets = ref({ sp500: 0, nasdaq100: 0, dividend: 0 })
provide('resetFundPool', () => {
  if (bucket.value !== 'dividend') purchaseStatus.value = 'ALL'
  resets.value[bucket.value]++
})
const readFees = createPoolFeeReader(props.transport ?? api)
function select(next: Bucket) {
  visited.value.add(next)
  bucket.value = next
}
</script>
<template>
  <section class="common-card bento-card asset-card unified-fund-pool">
    <div class="read-actions index-choices pam-chips" role="group" aria-label="基金池指数范围"><button class="pam-chip" type="button" :aria-pressed="bucket === 'sp500'" @click="select('sp500')">标普500</button><button class="pam-chip" type="button" :aria-pressed="bucket === 'nasdaq100'" @click="select('nasdaq100')">纳斯达克100</button><button class="pam-chip" type="button" :aria-pressed="bucket === 'dividend'" @click="select('dividend')">A股红利</button></div>
    <small>比较口径为基金收益减去下方基准收益，正值表示跑赢基准，负值表示跑输。</small>
    <template v-for="index in usBuckets" :key="index">
      <UsFundPool :key="resets[index]" v-if="visited.has(index)" v-show="bucket === index" :data-fund-pool="index"
        :bucket="index" v-model:kind="kind" v-model:purchase-status="purchaseStatus"
        :transport="transport" :context="context" :read-fees="readFees" :selected="bucket === index" :active="active && bucket === index" />
    </template>
    <DividendResearch :key="resets.dividend" v-if="visited.has('dividend')" v-show="bucket === 'dividend'" data-fund-pool="dividend"
      v-model:kind="kind" :transport="transport" :selected="bucket === 'dividend'" :active="active && bucket === 'dividend'" />
  </section>
</template>
<style scoped>
.unified-fund-pool :deep(.fund-pool-filters) { display: flex; align-items: end; flex-wrap: wrap; gap: 14px 18px; margin-block: 18px; }
.unified-fund-pool :deep(.fund-pool-filters label) { display: grid; gap: 6px; color: var(--pam-muted); font-size: .875rem; }
.unified-fund-pool :deep(.fund-pool-filters select) { min-width: 150px; max-width: 280px; }
.unified-fund-pool :deep(.fund-pool-filter-summary) { margin-left: auto; text-align: right; font-size: .875rem; }
.unified-fund-pool :deep(.fund-pool-filter-summary small) { display: block; color: var(--pam-muted); }
@media (max-width: 640px) { .unified-fund-pool :deep(.fund-pool-filters label), .unified-fund-pool :deep(.fund-pool-filters select) { width: 100%; max-width: 100%; } .unified-fund-pool :deep(.fund-pool-filter-summary) { margin-left: 0; text-align: left; } }
</style>
