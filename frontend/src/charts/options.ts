import type { ChartData } from '../api/types'
import { fixedDecimal } from '../features/read/format'
import type { Theme } from '../features/theme/seasonal-theme'

const palettes = {
  light: {
    series: ['#2559ff', '#1f9d72', '#d68d17', '#7f63dc', '#626770'],
    label: '#626770', axis: '#d8d6cf', grid: '#e5e2dc', tooltip: '#fbfaf7', tooltipText: '#363b42',
  },
  dark: {
    series: ['#9dbcf5', '#87cdb6', '#efbc77', '#c7afea', '#a7b3c1'],
    label: '#b0bac5', axis: '#647285', grid: '#354150', tooltip: '#1a222e', tooltipText: '#f0eee7',
  },
}

/** Visual mapping only: keep original values in series and null gaps. */
export function chartOptions(chart: ChartData, theme: Theme = 'light') {
  if (chart.dates.length > 10000 || chart.series.length > 64 || chart.series.some(series =>
    series.values.length !== chart.dates.length || series.values.some(value => value !== null &&
      (!/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value) || !Number.isFinite(Number(value)))))) {
    throw new TypeError('Bounded aligned decimal/null chart data required.')
  }
  const palette = palettes[theme]
  return { animation: false, aria: { enabled: true, description: `${chart.title}：${chart.description}；单位 ${chart.unit}`, decal: { show: true } },
    color: [...palette.series],
    textStyle: { color: palette.label, fontFamily: 'Inter, "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif' },
    tooltip: { trigger: 'axis' as const, renderMode: 'richText' as const,
      valueFormatter: (value: string | number) => fixedDecimal(String(value), 2),
      backgroundColor: palette.tooltip, borderColor: palette.axis, textStyle: { color: palette.tooltipText },
      axisPointer: { lineStyle: { color: palette.axis } } },
    legend: { data: chart.series.map(series => series.name), bottom: 0, textStyle: { color: palette.label } },
    grid: { left: 60, right: 28, top: 24, bottom: 64 },
    xAxis: { type: 'category' as const, data: [...chart.dates],
      axisLine: { lineStyle: { color: palette.axis } }, axisLabel: { color: palette.label } },
    yAxis: { type: 'value' as const, name: chart.unit, nameTextStyle: { color: palette.label },
      axisLabel: { color: palette.label, formatter: (value: number) => fixedDecimal(String(value), 2) },
      splitLine: { lineStyle: { color: palette.grid } } },
    series: chart.series.map(series => ({ name: series.name, type: 'line' as const,
      data: [...series.values], connectNulls: false, showSymbol: true })),
  }
}
