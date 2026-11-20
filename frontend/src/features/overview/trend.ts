import { init } from 'echarts'
import type { chartOptions } from '../../charts/options'

/** Keep the shared chart's bound dates, exact tooltip data and null gaps. */
export function createOverviewTrend(element: HTMLElement) {
  const chart = init(element, undefined, { renderer: 'svg' })
  return {
    setOption(base: ReturnType<typeof chartOptions>) {
      chart.setOption({
        ...base,
        aria: { ...base.aria, decal: { show: false } },
        color: ['#596e61'],
        legend: { show: false },
        grid: { left: 4, right: 12, top: 20, bottom: 4, outerBoundsMode: 'same' },
        xAxis: { ...base.xAxis, boundaryGap: false, axisTick: { show: false },
          axisLabel: { ...base.xAxis.axisLabel, hideOverlap: true,
            formatter: (value: string) => base.xAxis.data.length > 12 ? value.slice(2).replace('-', '.') : Number(value.slice(5)) + ' 月' } },
        yAxis: { ...base.yAxis, scale: true, name: '', splitNumber: 4,
          axisLabel: { color: '#515e57', formatter: (value: number) => Math.abs(value) >= 10000 ? (value / 10000) + ' 万' : String(value) } },
        series: base.series.map(series => ({ ...series, symbol: 'circle', symbolSize: 6,
          lineStyle: { width: 2.5 }, areaStyle: { color: '#eef0eb', opacity: 1 } })),
      }, true)
    },
    resize: () => chart.resize(),
    dispose: () => chart.dispose(),
  }
}
