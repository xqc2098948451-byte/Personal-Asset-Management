import type { ChartData } from '../api/types'
import { fixedDecimal } from '../features/read/format'

/** Visual mapping only: keep original values in series and null gaps. */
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
      valueFormatter: (value: string | number) => fixedDecimal(String(value), 2),
      backgroundColor: '#fbfaf7', borderColor: '#d8d6cf', textStyle: { color: '#363b42' } },
    legend: { data: chart.series.map(series => series.name), bottom: 0, textStyle: { color: '#626770' } },
    grid: { left: 60, right: 28, top: 24, bottom: 64 },
    xAxis: { type: 'category' as const, data: [...chart.dates],
      axisLine: { lineStyle: { color: '#d8d6cf' } }, axisLabel: { color: '#626770' } },
    yAxis: { type: 'value' as const, name: chart.unit, axisLabel: { formatter: (value: number) => fixedDecimal(String(value), 2) }, splitLine: { lineStyle: { color: '#e5e2dc' } } },
    series: chart.series.map(series => ({ name: series.name, type: 'line' as const,
      data: [...series.values], connectNulls: false, showSymbol: true })),
  }
}
