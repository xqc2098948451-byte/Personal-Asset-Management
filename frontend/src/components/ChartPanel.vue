<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { init } from '../charts/echarts'
import type { ChartData } from '../api/types'
import { chartOptionsForKind, type AssetTrendChartData, type ChartKind } from '../charts/options'
import { fixedDecimal } from '../features/read/format'
import { theme } from '../features/theme/seasonal-theme'
type ChartInstance = { setOption(options: ReturnType<typeof chartOptionsForKind>, notMerge?: boolean): void;
  resize: () => void; dispose: () => void }
const props = withDefaults(defineProps<{ chart: ChartData & Partial<Pick<AssetTrendChartData, 'assetTrend'>>; kind?: ChartKind; showDataTable?: boolean;
  height?: number | 'auto'; createChart?: (element: HTMLElement) => ChartInstance }>(),
  { kind: 'line', showDataTable: true })
const canvas = ref<HTMLElement>()
let instance: ChartInstance | undefined
let observer: ResizeObserver | undefined
const resize = () => instance?.resize()
const applyOptions = () => instance?.setOption(chartOptionsForKind(props.chart, theme.value, props.kind), true)
onMounted(() => {
  instance = props.createChart ? props.createChart(canvas.value!) : init(canvas.value!, undefined,
    { renderer: 'svg', height: props.height ?? (props.chart.assetTrend ? 'auto' : 280) })
  applyOptions()
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(resize); observer.observe(canvas.value!) }
  else window.addEventListener('resize', resize)
})
watch([() => props.chart, () => props.kind, theme], applyOptions, { deep: true })
onBeforeUnmount(() => { observer?.disconnect(); window.removeEventListener('resize', resize); instance?.dispose() })
</script>

<template>
  <section class="common-card chart-panel">
    <h2>{{ chart.title }}</h2><p>{{ chart.description }}</p>
    <p class="read-note">口径：{{ chart.basis }}</p>
    <div ref="canvas" class="chart-canvas" role="img" :aria-label="`${chart.title}：${chart.description}；单位 ${chart.unit}`"></div>
    <details v-if="showDataTable !== false" open><summary>查看数据表</summary>
      <div class="table-scroll"><table><caption>{{ chart.title }} · {{ chart.unit }}</caption>
        <thead><tr><th scope="col">日期</th><th v-for="series in chart.series" :key="series.name" scope="col">{{ series.name }}</th></tr></thead>
        <tbody><tr v-for="(day, index) in chart.dates" :key="`${day}-${index}`"><th scope="row">{{ day }}</th>
          <td v-for="series in chart.series" :key="series.name">{{ series.values[index] === null ? '缺失' : fixedDecimal(series.values[index]!, 2) }}</td></tr></tbody>
      </table></div>
    </details>
  </section>
</template>
