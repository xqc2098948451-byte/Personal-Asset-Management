import type { ChartData } from '../api/types'

/** Visual mapping only: keep original values in the accessible table and null gaps. */
export function chartOptions(chart: ChartData) {
  if (chart.dates.length > 10000 || chart.series.length > 64 || chart.series.some(series =>
    series.values.length !== chart.dates.length || series.values.some(value => value !== null &&
      (!/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value) || !Number.isFinite(Number(value)))))) {
    throw new TypeError('Bounded aligned decimal/null chart data required.')
  }
  return { animation: false, aria: { enabled: true, description: `${chart.title}：${chart.description}；单位 ${chart.unit}`, decal: { show: true } },
    color: ['#2559ff', '#1f9d72', '#d68d17', '#7f63dc', '#626770'],
    textStyle: { color: '#626770', fontFamily: 'Inter, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif' },
    tooltip: { trigger: 'axis' as const, renderMode: 'richText' as const,
      backgroundColor: '#fbfaf7', borderColor: '#d8d6cf', textStyle: { color: '#363b42' } },
    legend: { data: chart.series.map(series => series.name), bottom: 0, textStyle: { color: '#626770' } },
    grid: { left: 60, right: 28, top: 24, bottom: 64 },
    xAxis: { type: 'category' as const, data: [...chart.dates],
      axisLine: { lineStyle: { color: '#d8d6cf' } }, axisLabel: { color: '#626770' } },
    yAxis: { type: 'value' as const, name: chart.unit, splitLine: { lineStyle: { color: '#e5e2dc' } } },
    series: chart.series.map(series => ({ name: series.name, type: 'line' as const,
      data: [...series.values], connectNulls: false, showSymbol: true })),
  }
}
