<script setup lang="ts">
import { theme } from '../features/theme/seasonal-theme'
import type { AssetTrendChartData } from '../charts/options'
import ChartPanel from './ChartPanel.vue'

defineProps<{ chart: AssetTrendChartData }>()

const createChart: NonNullable<InstanceType<typeof ChartPanel>['$props']['createAsyncChart']> = async (element, signal) => {
  const { init } = await import('../charts/echarts')
  if (signal.aborted) return
  const chart = init(element, undefined, { renderer: 'canvas' })
  return {
    setOption(options, notMerge) {
      const dark = theme.value === 'dark'
      const [color = dark ? '#2f6fed' : '#2863A3'] = options.color
      chart.setOption({
        ...options,
        tooltip: {
          ...options.tooltip,
          ...(dark ? { backgroundColor: '#0b132b', borderWidth: 0 } : { borderWidth: 1 }),
          padding: [10, 12],
          textStyle: { color: dark ? '#f5f7ff' : options.tooltip.textStyle.color, fontSize: 12, lineHeight: 19 },
        },
        series: options.series.map(series => series.type === 'line' ? {
          ...series,
          smooth: 0.28,
          smoothMonotone: 'x',
          areaStyle: {
            ...(!dark && { opacity: 0.12 }),
            color: {
              type: 'linear',
              x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [{ offset: 0, color: dark ? color + '36' : color }, { offset: 1, color: color + '00' }],
            },
          },
        } : series),
      }, notMerge)
    },
    resize: () => chart.resize(),
    dispose: () => chart.dispose(),
  }
}
</script>

<template>
  <ChartPanel :chart="chart" :show-data-table="false" :create-async-chart="createChart" />
</template>
