<script setup lang="ts">
import { ref } from 'vue'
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
const readFees = createPoolFeeReader(props.transport ?? api)
function select(next: Bucket) {
  visited.value.add(next)
  bucket.value = next
}
</script>
<template>
  <section class="common-card unified-fund-pool">
    <div class="read-actions index-choices" role="group" aria-label="基金池指数范围"><button type="button" :aria-pressed="bucket === 'sp500'" @click="select('sp500')">标普500</button><button type="button" :aria-pressed="bucket === 'nasdaq100'" @click="select('nasdaq100')">纳斯达克100</button><button type="button" :aria-pressed="bucket === 'dividend'" @click="select('dividend')">A股红利</button></div>
    <template v-for="index in usBuckets" :key="index">
      <UsFundPool v-if="visited.has(index)" v-show="bucket === index" :data-fund-pool="index"
        :bucket="index" v-model:kind="kind" v-model:purchase-status="purchaseStatus"
        :transport="transport" :context="context" :read-fees="readFees" :selected="bucket === index" :active="active && bucket === index" />
    </template>
    <DividendResearch v-if="visited.has('dividend')" v-show="bucket === 'dividend'" data-fund-pool="dividend"
      v-model:kind="kind" :transport="transport" :selected="bucket === 'dividend'" :active="active && bucket === 'dividend'" />
  </section>
</template>
<style scoped>
.unified-fund-pool :deep(.fund-pool-filters) { display: flex; align-items: end; flex-wrap: wrap; gap: 14px 18px; margin-block: 18px; }
.unified-fund-pool :deep(.fund-pool-filters label) { display: grid; gap: 6px; color: var(--pam-muted); font-size: .875rem; }
.unified-fund-pool :deep(.fund-pool-filters select) { min-width: 150px; max-width: 280px; }
.unified-fund-pool :deep(.fund-pool-filter-summary) { margin-left: auto; text-align: right; font-size: .875rem; }
.unified-fund-pool :deep(.fund-pool-filter-summary small) { display: block; color: var(--pam-muted); }
.unified-fund-pool :deep(.unified-pool-table) { width: 100%; min-width: 780px; table-layout: fixed; }
.unified-fund-pool :deep(.unified-pool-table th), .unified-fund-pool :deep(.unified-pool-table td) { padding: 16px; vertical-align: middle; overflow-wrap: anywhere; }
.unified-fund-pool :deep(.unified-pool-table small) { display: block; font-size: .8rem; font-weight: 400; color: var(--pam-muted); margin-top: 5px; }
.unified-fund-pool :deep(.unified-pool-table .numeric) { text-align: right; font-variant-numeric: tabular-nums; }
.unified-fund-pool :deep(.unified-pool-table .positive) { color: var(--pam-success); }
.unified-fund-pool :deep(.unified-pool-table .negative) { color: var(--pam-danger); }
.unified-fund-pool :deep(.unified-pool-table .purchase-column) { padding-left: 28px; }
.unified-fund-pool :deep(.pool-fee-sort) { display: inline-flex; align-items: center; gap: 7px; max-width: 100%; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; text-align: inherit; cursor: pointer; }
.unified-fund-pool :deep(.pool-fee-sort:hover) { color: var(--pam-accent); }
@media (max-width: 640px) { .unified-fund-pool :deep(.fund-pool-filters label), .unified-fund-pool :deep(.fund-pool-filters select) { width: 100%; max-width: 100%; } .unified-fund-pool :deep(.fund-pool-filter-summary) { margin-left: 0; text-align: left; } }
</style>
