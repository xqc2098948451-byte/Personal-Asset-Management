import type { ChartData } from '../api/types'
import { maskMoney } from '../features/theme/privacy'
import { fixedDecimal } from '../features/read/format'
import type { Theme } from '../features/theme/seasonal-theme'
import { reportMoney } from '../features/history/presentation'

const palettes = {
  light: {
    series: ['#4F46E5', '#0F766E', '#B7791F', '#8B5CF6', '#656B8A'],
    label: '#656B8A', axis: '#868CA8', grid: '#DADDED', tooltip: '#FDFDFF', tooltipText: '#17192E',
    tooltipBorder: '#DADDED', axisPointer: '#4E46B4',
  },
  dark: {
    series: ['#818CF8', '#2DD4BF', '#FBBF24', '#C084FC', '#90A0BA'],
    label: '#90A0BA', axis: '#647590', grid: '#344058', tooltip: '#171E2E', tooltipText: '#F8FAFC',
    tooltipBorder: '#647590', axisPointer: '#818CF8',
  },
}

export type ChartKind = 'line' | 'bar' | 'donut' | 'step'
export type PeriodChartData = ChartData & { appearance: 'period-report' }
export type AssetTrendChartData = ChartData & { assetTrend: { deltas: (string | null)[]; overview: boolean } }
type StyledChart = ChartData & Partial<Pick<PeriodChartData, 'appearance'> & Pick<AssetTrendChartData, 'assetTrend'>>

export const periodChartColors = {
  light: ['#4F46E5', '#0F766E', '#B7791F', '#8B5CF6'],
  dark: ['#818CF8', '#2DD4BF', '#FBBF24', '#C084FC'],
} as const

const compactNumber = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 })

function chartPalette(chart: StyledChart, theme: Theme) {
  const base = palettes[theme]
  if (!chart.assetTrend?.overview || typeof document === 'undefined') return base
  const style = getComputedStyle(document.documentElement)
  const token = (name: string, fallback: string) => style.getPropertyValue('--pam-' + name).trim() || fallback
  const accent = token('accent', base.axisPointer)
  return { ...base, series: [accent, ...base.series.slice(1)], axisPointer: accent,
    label: token('muted', base.label), axis: token('border', base.axis), grid: token('border-soft', base.grid),
    tooltip: token('surface', base.tooltip), tooltipText: token('ink', base.tooltipText),
    tooltipBorder: token('border-soft', base.tooltipBorder) }
}

function sharedOptions(chart: StyledChart, theme: Theme) {
  const palette = chartPalette(chart, theme)
  const isPeriodReport = chart.appearance === 'period-report'
  return { animation: false, aria: { enabled: true, description: `${chart.title}：${chart.description}；单位 ${chart.unit}`, decal: { show: !isPeriodReport } },
    color: [...(isPeriodReport ? periodChartColors[theme] : palette.series)],
    textStyle: { color: palette.label, fontFamily: 'Georgia, "STKaiti", "KaiTi", serif' },
    tooltip: { renderMode: 'richText' as const,
      valueFormatter: (value: string | number) => fixedDecimal(String(value), 2),
      backgroundColor: palette.tooltip, borderColor: palette.tooltipBorder, textStyle: { color: palette.tooltipText } },
  }
}

function cartesianOptions(chart: StyledChart, theme: Theme) {
  const palette = chartPalette(chart, theme), shared = sharedOptions(chart, theme)
  const isPeriodReport = chart.appearance === 'period-report'
  return { ...shared,
    tooltip: { ...shared.tooltip, trigger: 'axis' as const, axisPointer: { lineStyle: { color: palette.axisPointer } } },
    legend: { data: chart.series.map(series => series.name), bottom: 0, textStyle: { color: palette.label } },
    grid: isPeriodReport ? { left: 52, right: 18, top: 26, bottom: 48 } : { left: 60, right: 28, top: 24, bottom: 64 },
    xAxis: { type: 'category' as const, data: [...chart.dates],
      axisLine: { lineStyle: { color: palette.axis } }, axisLabel: { color: palette.label, hideOverlap: isPeriodReport } },
    yAxis: { type: 'value' as const, name: chart.unit, nameTextStyle: { color: palette.label },
      axisLabel: { color: palette.label, formatter: (value: number) => isPeriodReport ? compactNumber.format(value) : fixedDecimal(String(value), 2) },
      splitLine: { lineStyle: { color: palette.grid } } },
  }
}

function validate(chart: ChartData) {
  if (chart.dates.length > 10000 || chart.series.length > 64 || chart.series.some(series =>
    series.values.length !== chart.dates.length || series.values.some(value => value !== null &&
      (!/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value) || value.replace(/^-/, '').split('.')[0].length > 308)))) {
    throw new TypeError('Bounded aligned decimal/null chart data required.')
  }
}

/** Visual mapping only: preserve the input and the null gaps. */
export function chartOptions(chart: StyledChart, theme: Theme = 'light') {
  validate(chart)
  const base = cartesianOptions(chart, theme), trend = chart.assetTrend
  return { ...base,
    ...(trend && {
      legend: { show: false },
      grid: { left: 52, right: 14, top: 15, bottom: 30 },
      tooltip: { ...base.tooltip, formatter: (params: { dataIndex: number } | { dataIndex: number }[]) => {
        const index = (Array.isArray(params) ? params[0] : params)?.dataIndex
        if (index === undefined) return ''
        const series = chart.series[0], value = series?.values[index], delta = trend.deltas[index]
        const comparison = delta == null ? '' : '\n较上一估值日 ' + (!delta.startsWith('-') && /[1-9]/.test(delta) ? '+' : '') + reportMoney(delta) + ' 元'
        return chart.dates[index] + '\n' + series?.name + ' ' + reportMoney(value) + (value == null ? '' : ' 元') + comparison
      } },
      xAxis: { ...base.xAxis, boundaryGap: false, axisTick: { show: false },
        axisLabel: { ...base.xAxis.axisLabel, hideOverlap: true, formatter: (value: string) =>
          value.length === 7 || chart.dates[0]?.slice(0, 4) !== chart.dates.at(-1)?.slice(0, 4) ? value.slice(2) : value.slice(5) } },
      yAxis: { ...base.yAxis, scale: true, name: '', splitNumber: 4,
        axisLabel: { ...base.yAxis.axisLabel, formatter: (value: number) => compactNumber.format(value) } },
    }),
    series: chart.series.map(series => ({ name: series.name, type: 'line' as const,
      data: [...series.values], connectNulls: false, showSymbol: !trend || chart.dates.length < 40,
      ...(trend && { lineStyle: { width: 2 }, symbol: 'circle', symbolSize: 5 }),
      ...(trend?.overview && { areaStyle: { opacity: theme === 'dark' ? 0.10 : 0.12 } }),
    })),
  }
}

export function chartOptionsForKind(chart: StyledChart, theme: Theme, kind: ChartKind) {
  if (kind === 'line') return chartOptions(chart, theme)
  validate(chart)
  if (kind === 'step') {
    const base = cartesianOptions(chart, theme)
    return { ...base,
      tooltip: { ...base.tooltip, confine: true, formatter: (params: { dataIndex: number }[]) => {
        const index = params[0]?.dataIndex
        if (index === undefined) return ''
        return [chart.dates[index], ...chart.series.map(s => s.name + ' ' + maskMoney(s.values[index] ?? '—') + ' 元')].join('\n')
      } },
      yAxis: { ...base.yAxis, axisLabel: { ...base.yAxis.axisLabel, formatter: (value: number) => maskMoney(compactNumber.format(value)) } },
      xAxis: { ...base.xAxis, axisLabel: { ...base.xAxis.axisLabel, hideOverlap: true } },
      series: chart.series.map(s => ({ name: s.name, type: 'line' as const, step: 'end' as const,
        smooth: false, connectNulls: false, data: [...s.values] })),
    }
  }
  if (kind === 'bar') return { ...cartesianOptions(chart, theme),
    series: chart.series.map(series => ({ name: series.name, type: 'bar' as const,
      data: [...series.values], barMaxWidth: 40 })),
  }
  const shared = sharedOptions(chart, theme), values = chart.series[0]?.values
  const isPeriodReport = chart.appearance === 'period-report'
  return { ...shared,
    tooltip: { ...shared.tooltip, trigger: 'item' as const },
    legend: { show: !isPeriodReport, data: [...chart.dates], bottom: 0, textStyle: { color: palettes[theme].label } },
    series: [{
      type: 'pie' as const, radius: isPeriodReport ? ['66%', '88%'] : ['46%', '72%'],
      center: ['50%', isPeriodReport ? '50%' : '45%'], label: { show: false },
      stillShowZeroSum: false,
      data: chart.dates.map((name, index) => ({
        name, value: values?.[index] ?? undefined,
      })),
    }],
  }
}
