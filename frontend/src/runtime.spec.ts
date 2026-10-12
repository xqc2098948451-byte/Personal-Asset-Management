import { mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { init } from 'echarts'
import { describe, expect, it } from 'vitest'
import App from './App.vue'
import { createRouter, createMemoryHistory } from 'vue-router'

describe('WU-001 runtime smoke', () => {
  it('mounts the router host with an empty runtime fixture without business controls', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes: [
      { path: '/', component: { template: '<main></main>' } },
    ] })
    await router.push('/')
    const wrapper = mount(App, { global: { plugins: [ElementPlus, router] } })
    try {
      expect(wrapper.find('main').exists()).toBe(true)
      expect(wrapper.text()).toBe('')
      expect(wrapper.findAll('nav, a, button, input, form')).toHaveLength(0)
    } finally {
      wrapper.unmount()
    }
  })

  it('initializes and disposes the locked ECharts SVG runtime', () => {
    const container = document.createElement('div')
    const chart = init(container, undefined, { renderer: 'svg', width: 200, height: 100 })
    try {
      chart.setOption({ animation: false, series: [] })
      expect(container.querySelector('svg')).not.toBeNull()
    } finally {
      chart.dispose()
    }
    expect(chart.isDisposed()).toBe(true)
  })
})
