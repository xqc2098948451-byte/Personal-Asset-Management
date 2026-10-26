import type { ChartData } from '../api/types'

/** Visual mapping only: keep original values in the accessible table and null gaps. */
export function chartOptions(chart: ChartData) {
  if (chart.dates.length > 10000 || chart.series.length > 64 || chart.series.some(series =>
    series.values.length !== chart.dates.length || series.values.some(value => value !== null &&
      (!/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value) || !Number.isFinite(Number(value)))))) {
    throw new TypeError('Bounded aligned decimal/null chart data required.')
  }
  return { animation: false, aria: { enabled: true, description: `${chart.title}：${chart.description}；单位 ${chart.unit}`, decal: { show: true } },
    tooltip: { trigger: 'axis' as const, renderMode: 'richText' as const },
    legend: { data: chart.series.map(series => series.name), bottom: 0 },
    grid: { left: 60, right: 28, top: 24, bottom: 64 },
    xAxis: { type: 'category' as const, data: [...chart.dates] },
    yAxis: { type: 'value' as const, name: chart.unit },
    series: chart.series.map(series => ({ name: series.name, type: 'line' as const,
      data: [...series.values], connectNulls: false, showSymbol: true })),
  }
}
