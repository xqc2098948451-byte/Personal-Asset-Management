import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MetricValue from '../../components/MetricValue.vue'
import { wire } from '../../../tests/fixtures/read'

describe('integrated MetricDTO display boundary', () => {
  it('accepts direct reference provenance and honest unavailable field status', () => {
    const metric = wire.assets.overview.data.equity
    const w = mount(MetricValue, { props: { metric: metric as never } })
    expect(w.get('[data-metric-value]').text()).toBe('1000.00')
    expect(w.text()).not.toContain('2026-10-12')
    expect(w.text()).not.toContain('字段状态未提供')
    expect(w.text()).not.toContain('数据有效')
    w.unmount()
  })
})
