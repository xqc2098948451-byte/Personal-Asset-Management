<script setup lang="ts">
import { init } from '../charts/echarts'
import type { AssetTrendChartData } from '../charts/options'
import ChartPanel from './ChartPanel.vue'

defineProps<{ chart: AssetTrendChartData }>()

const createChart: NonNullable<InstanceType<typeof ChartPanel>['$props']['createChart']> = element => {
  const chart = init(element, undefined, { renderer: 'svg' })
  return {
    setOption(options, notMerge) {
      const [color = '#2f6fed'] = options.color
      chart.setOption({
        ...options,
        tooltip: {
          ...options.tooltip,
          backgroundColor: '#0b132b',
          borderWidth: 0,
          padding: [10, 12],
          textStyle: { color: '#f5f7ff', fontSize: 12, lineHeight: 19 },
        },
        series: options.series.map(series => series.type === 'line' ? {
          ...series,
          smooth: 0.28,
          smoothMonotone: 'x',
          areaStyle: {
            color: {
              type: 'linear',
              x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [{ offset: 0, color: color + '36' }, { offset: 1, color: color + '00' }],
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
  <ChartPanel :chart="chart" :show-data-table="false" :create-chart="createChart" />
</template>
