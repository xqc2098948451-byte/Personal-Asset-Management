<script setup lang="ts">
import { privacyMode } from '../features/theme/privacy'
import { computed, onActivated, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import type { ChartData } from '../api/types'
import { chartOptionsForKind, type AssetTrendChartData, type ChartKind } from '../charts/options'
import { fixedDecimal } from '../features/read/format'
import { theme } from '../features/theme/seasonal-theme'
type ChartInstance = { setOption(options: ReturnType<typeof chartOptionsForKind>, notMerge?: boolean): void;
  resize: () => void; dispose: () => void }
const props = withDefaults(defineProps<{ chart: ChartData & Partial<Pick<AssetTrendChartData, 'assetTrend'>>; kind?: ChartKind; showDataTable?: boolean; collapsedTable?: boolean;
  compact?: boolean; height?: number | 'auto'; createChart?: (element: HTMLElement) => ChartInstance;
  createAsyncChart?: (element: HTMLElement, signal: AbortSignal) => Promise<ChartInstance | undefined> }>(),
  { compact: false, kind: 'line', showDataTable: true })
const lifecycle = new AbortController()
const tableOpen = ref(!props.collapsedTable)
function onToggle(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) tableOpen.value = true
}
const canvas = ref<HTMLElement>()
let instance: ChartInstance | undefined
let observer: ResizeObserver | undefined
const resize = () => instance?.resize()
const masked = computed(() => privacyMode.value && /元|CNY|¥/.test(props.chart.unit))
function applyOptions() {
  if (!instance) return
  const options = chartOptionsForKind(props.chart, theme.value, props.kind)
  if (props.chart.unit === '%') {
    if (props.compact && 'data' in options.legend) {
      options.legend.data = options.legend.data.filter(name => !['回撤峰值', '回撤谷底'].includes(name))
    }
    for (const series of options.series) {
      if (series.type === 'line' && ['回撤峰值', '回撤谷底'].includes(series.name)) {
        Object.assign(series, { symbol: 'diamond', symbolSize: 12, showAllSymbol: true, z: 5 })
      }
    }
  }
  if (masked.value) {
    Object.assign(options.tooltip, { show: false, formatter: () => '****' })
    if ('yAxis' in options) Object.assign(options.yAxis.axisLabel, { formatter: () => '****' })
  }
  instance?.setOption(options, true)
}
onActivated(resize)
async function createDefault(element: HTMLElement, signal: AbortSignal) {
  const { init } = await import('../charts/echarts')
  if (signal.aborted) return
  return init(element, undefined,
    { renderer: 'svg', height: props.height ?? (props.compact || props.chart.assetTrend ? 'auto' : 280) })
}
onMounted(async () => {
  const element = canvas.value!
  const chart = props.createChart ? props.createChart(element)
    : await (props.createAsyncChart ?? createDefault)(element, lifecycle.signal)
  if (!chart) return
  if (lifecycle.signal.aborted) { chart.dispose(); return }
  instance = chart
  applyOptions()
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(resize); observer.observe(element) }
  else window.addEventListener('resize', resize)
})
watch([() => props.chart, () => props.kind, theme, masked], applyOptions, { deep: true })
onBeforeUnmount(() => { lifecycle.abort(); observer?.disconnect(); window.removeEventListener('resize', resize); instance?.dispose() })
</script>

<template>
  <section class="common-card chart-panel">
    <template v-if="!compact">
      <h2>{{ chart.title }}</h2><p>{{ chart.description }}</p>
      <p class="read-note">口径：{{ chart.basis }}</p>
    </template>
    <div ref="canvas" :style="compact && typeof height === 'number' ? { height: height + 'px' } : undefined" class="chart-canvas" role="img" :aria-label="`${chart.title}：${chart.description}；单位 ${chart.unit}`"></div>
    <details v-if="showDataTable !== false" :open="!collapsedTable" @toggle="onToggle"><summary @click="tableOpen = true">查看数据表</summary>
      <div class="table-scroll"><table><caption>{{ chart.title }} · {{ chart.unit }}</caption>
        <thead><tr><th scope="col">日期</th><th v-for="series in chart.series" :key="series.name" scope="col">{{ series.name }}</th></tr></thead>
        <tbody v-if="tableOpen || !collapsedTable"><tr v-for="(day, index) in chart.dates" :key="`${day}-${index}`"><th scope="row">{{ day }}</th>
          <td v-for="series in chart.series" :key="series.name">{{ series.values[index] === null ? '缺失' : masked ? '****' : fixedDecimal(series.values[index]!, 2) }}</td></tr></tbody>
      </table></div>
    </details>
  </section>
</template>
