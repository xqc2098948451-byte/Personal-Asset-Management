<script setup lang="ts">
import { computed } from 'vue'
import type { Timeline } from './contracts'
import { bucketLabel } from './monitor-series'

const props = defineProps<{ timeline: Timeline }>()
const windows = computed(() => {
  const { buckets, segments, end, requests } = props.timeline
  const faults = new Set(segments.filter(row => row.had_failure).map(row => row.index))
  const boundary = (i: number) => Math.floor(i * buckets.length / 12)
  return Array.from({ length: 12 }, (_, i) => {
    const start = boundary(i)
    const stop = boundary(i + 1)
    let success = false, failed = false, uncertain = false
    for (let j = start; j < stop; j++) {
      failed ||= faults.has(j)
      for (const row of [buckets[j], requests?.[j]]) {
        if (!row) continue
        success ||= row.succeeded > 0
        failed ||= row.failed > 0
        uncertain ||= row.skipped > 0 || row.n > row.succeeded + row.failed
      }
    }
    const state = failed ? '失败' : uncertain ? '需核对' : success ? '成功' : '无记录'
    const label = bucketLabel(buckets[start].at) + ' – ' + bucketLabel(buckets[stop]?.at ?? end) + ' · ' + state
    return { label, state }
  })
})
</script>

<template>
  <section class="mtx-card inspection-windows" aria-label="巡检时间线矩阵">
    <strong>巡检时间线矩阵 · 12 窗口</strong>
    <span>{{ timeline.window }} · 任务与来源</span>
    <div class="tl-cells">
      <span v-for="cell in windows" :key="cell.label" class="tl-cell" role="img"
        :aria-label="cell.label" :title="cell.label" :data-state="cell.state" />
    </div>
  </section>
</template>

<style scoped>
.inspection-windows > span { float: right; font: 12px/1.6 var(--admin-mono); color: var(--pam-muted); }
.tl-cells { display: grid; grid-template-columns: repeat(12,minmax(0,1fr)); gap: 3px; margin-top: 6px; clear: both; }
.tl-cell { height: 18px; border: 1px solid var(--pam-border); border-radius: 2px; background: var(--bg-muted); }
.tl-cell[data-state="成功"] { border-color: var(--pam-success); background: var(--pam-success-soft); }
.tl-cell[data-state="需核对"] { border-color: var(--pam-warning); background: var(--pam-warning-soft); }
.tl-cell[data-state="失败"] { border-color: var(--pam-danger); background: var(--pam-danger-soft); }
@media (max-width: 640px) {
  .ops-console:not([data-panel=inspection]) > .inspection-windows { display: none; }
}
</style>
