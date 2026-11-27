<script setup lang="ts">
import { ref } from 'vue'
import type { ReadTransport } from '../read/resource'
import type { sameRun } from '../read/contracts'
import UsFundPool from './UsFundPool.vue'
import DividendResearch from './DividendResearch.vue'
import type { ReturnKind } from './pool-presentation'

withDefaults(defineProps<{ transport?: ReadTransport; context?: Parameters<typeof sameRun>[0]; active?: boolean }>(), { active: true })
const bucket = ref<'sp500' | 'nasdaq100' | 'dividend'>('sp500')
const kind = ref<ReturnKind>('quarter')
</script>
<template>
  <section class="common-card unified-fund-pool">
    <div class="read-actions index-choices" role="group" aria-label="基金池指数范围"><button type="button" :aria-pressed="bucket === 'sp500'" @click="bucket = 'sp500'">标普500</button><button type="button" :aria-pressed="bucket === 'nasdaq100'" @click="bucket = 'nasdaq100'">纳斯达克100</button><button type="button" :aria-pressed="bucket === 'dividend'" @click="bucket = 'dividend'">A股红利</button></div>
    <UsFundPool v-if="bucket !== 'dividend'" :bucket="bucket" v-model:kind="kind" :transport="transport" :context="context" />
    <DividendResearch v-else v-model:kind="kind" :transport="transport" :active="active" />
  </section>
</template>
<style scoped>
.unified-fund-pool :deep(.fund-pool-benchmark) { display: grid; gap: 3px; padding: 8px 12px; margin-block: 8px 12px; background: var(--pam-inset); border: 1px solid var(--pam-border); color: var(--pam-muted); font-size: .75rem; }
.unified-fund-pool :deep(.fund-pool-benchmark p) { margin: 0; }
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
