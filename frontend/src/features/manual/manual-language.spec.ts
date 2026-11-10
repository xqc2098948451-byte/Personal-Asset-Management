import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ManualFactFields from './ManualFactFields.vue'
import ChangePreview from './ChangePreview.vue'
import { fundUnits, money } from './types'

describe('manual form vocabulary and relevant preview facts', () => {
  it('uses fund category and A-share dividend terms in equity entry', () => {
    const w = mount(ManualFactFields, { props: { module: 'equity', change: { operation: 'CREATE', holding_id: 'synthetic',
      fund_code: 'TEST', bucket: 'china_low_vol_dividend', units: fundUnits('1'), total_cost: money('1'), in_transit: { kind: 'NONE' } } } })
    expect(w.get('select[aria-label="基金类别"]').text()).toContain('A股红利')
    expect(w.text()).not.toContain('权益桶'); w.unmount()
  })
  it('does not present gold bucket or internal projection state as economic changes', () => {
    const w = mount(ChangePreview, { props: { summary: { holdings: [{ holding_id: 'synthetic', operation: 'CREATE', old: null,
      new: { module: 'gold', archived: false, bucket: null, conflict_status: 'CLEAR', internal_state: 'SYNTHETIC', units: fundUnits('2'), total_cost: money('3') } }] } } })
    expect(w.text()).toContain('已持有份额'); expect(w.text()).toContain('总成本')
    expect(w.text()).not.toMatch(/权益桶|基金类别|模块|归档状态|资料明确程度|internal_state|SYNTHETIC/)
    w.unmount()
  })
  it('explains WORKDAY consistently as subscription open days', () => {
    const w = mount(ChangePreview, { props: { summary: { dca_plans: [{ plan_id: 'synthetic', operation: 'CREATE', old: null,
      new: { amount: money('10'), frequency: { schema_version: 1, kind: 'WORKDAY' }, active: true, effective_date: '2026-11-09' } }] } } })
    expect(w.text()).toContain('每个申购开放日'); expect(w.text()).not.toContain('每个工作日'); w.unmount()
  })
  it('retains real settlement dates and costs of bond purchase lots in the filtered preview', () => {
    const w = mount(ChangePreview, { props: { summary: { holdings: [{ holding_id: 'synthetic', operation: 'CREATE', old: null,
      new: { module: 'bond', purchase_lots: [{ settlement_date: '2026-11-09', face_amount: money('1000'), total_cost: money('999.98') }] } }] } } })
    expect(w.text()).toContain('买入批次1 · 真实结算日')
    expect(w.text()).toContain('2026-11-09'); expect(w.text()).toContain('999.98 元'); w.unmount()
  })
})
