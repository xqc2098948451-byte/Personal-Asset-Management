<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { init } from 'echarts'
import type { ChartData } from '../api/types'
import { chartOptions } from '../charts/options'
type ChartInstance = { setOption: (options: ReturnType<typeof chartOptions>, notMerge?: boolean) => void;
  resize: () => void; dispose: () => void }
const props = defineProps<{ chart: ChartData; createChart?: (element: HTMLElement) => ChartInstance }>()
const canvas = ref<HTMLElement>()
let instance: ChartInstance | undefined
let observer: ResizeObserver | undefined
const resize = () => instance?.resize()
onMounted(() => {
  instance = props.createChart ? props.createChart(canvas.value!) : init(canvas.value!, undefined,
    { renderer: 'svg', height: 280 })
  instance.setOption(chartOptions(props.chart), true)
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(resize); observer.observe(canvas.value!) }
  else window.addEventListener('resize', resize)
})
watch(() => props.chart, chart => instance?.setOption(chartOptions(chart), true), { deep: true })
onBeforeUnmount(() => { observer?.disconnect(); window.removeEventListener('resize', resize); instance?.dispose() })
</script>

<template>
  <section class="common-card chart-panel">
    <h2>{{ chart.title }}</h2><p>{{ chart.description }}</p>
    <p class="data-date">口径：{{ chart.basis }} · 策略版本：{{ chart.strategy_version_ref ? `${chart.strategy_version_ref.id} / ${chart.strategy_version_ref.version ?? '未提供'}` : '未提供' }}</p>
    <div ref="canvas" class="chart-canvas" role="img" :aria-label="`${chart.title}：${chart.description}；单位 ${chart.unit}`"></div>
    <details open><summary>查看数据表</summary>
      <div class="table-scroll"><table><caption>{{ chart.title }} · {{ chart.unit }}</caption>
        <thead><tr><th scope="col">日期</th><th v-for="series in chart.series" :key="series.name" scope="col">{{ series.name }}</th></tr></thead>
        <tbody><tr v-for="(day, index) in chart.dates" :key="`${day}-${index}`"><th scope="row">{{ day }}</th>
          <td v-for="series in chart.series" :key="series.name">{{ series.values[index] === null ? '缺失' : series.values[index] }}</td></tr></tbody>
      </table></div>
    </details>
    <ul v-if="chart.provenance.length" class="data-date" aria-label="图表数据依据"><li v-for="source in chart.provenance" :key="`${source.reference.entity_type}:${source.reference.id}:${source.reference.version}`">{{ source.source_kind }} · {{ source.reference.entity_type }} · {{ source.reference.id }} · 版本 {{ source.reference.version ?? '未提供' }}</li></ul>
    <p v-else class="data-date">暂无来源记录</p>
  </section>
</template>
