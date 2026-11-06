import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { expect, it, vi } from 'vitest'
import DcaPurchaseFields from './DcaPurchaseFields.vue'
import ChangePreview from './ChangePreview.vue'
import type { DcaChange } from './types'
import { summaryFixture } from '../fund-fees/summary-fixtures'
const plan = (): DcaChange => reactive({ operation: 'CREATE', plan_id: '11111111-1111-4111-8111-111111111111',
  fund_code: '017641', amount: { value: '100', unit: 'CNY', scale: 2 }, frequency: { schema_version: 1, kind: 'MONTHLY' },
  active: true, effective_date: '2026-11-06', purchase_terms: { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0' } })
const envelope = (code = '017641') => ({ schema_version: 'fund-product-summary-v1', data: { code, summary: { ...summaryFixture(), code }, issue: null } })

it('freezes the complete official document and uses the channel discount in the displayed quote', async () => {
  const draft = plan(), request = vi.fn(async () => ({ ...envelope(), data: { ...envelope().data, issue: 'EID_PRODUCT_SUMMARY_SEED_ONLY' } }))
  const view = mount(DcaPurchaseFields, { props: { plan: draft, code: '017641', transport: { async request<T>(): Promise<T> { return await request() as T } } } })
  expect(request).not.toHaveBeenCalled()
  await view.get('select').setValue('OTHER'); await flushPromises()
  await view.get('input[aria-label="渠道名称"]').setValue('支付宝')
  await view.get('input[aria-label="渠道折扣（折）"]').setValue('1')
  expect(draft.purchase_terms).toMatchObject({ channel: 'OTHER', discount: '1', channel_name: '支付宝', official_summary: summaryFixture() })
  expect(view.text()).toContain('0.12 元')
  expect(view.text()).toContain('99.88 元')
  view.unmount()
  const preview = mount(ChangePreview, { props: { summary: { dca_plans: [{ operation: 'CREATE', plan_id: draft.plan_id, old: null, new: { ...draft } }] } } })
  expect(preview.text()).toContain('支付宝')
  expect(preview.text()).toContain('99.88 元')
  expect(preview.text()).not.toContain('body_sha256')
  expect(preview.text()).not.toContain('subscription')
  preview.unmount()
})

it('does not reread a saved official snapshot when editing its amount or discount', async () => {
  const draft = plan(), request = vi.fn(async () => envelope())
  draft.purchase_terms = { schema_version: 1, channel: 'OTHER', channel_name: '银行', discount: '1', official_summary: summaryFixture() }
  const view = mount(DcaPurchaseFields, { props: { plan: draft, code: '017641', transport: { async request<T>(): Promise<T> { return await request() as T } } } })
  await flushPromises()
  await view.get('input[aria-label="渠道折扣（折）"]').setValue('2')
  draft.amount.value = '200'
  await flushPromises()
  expect(request).not.toHaveBeenCalled()
  expect(draft.purchase_terms.official_summary).toEqual(summaryFixture())
  view.unmount()
})

it('discards a response for a previous fund and preserves the current channel draft', async () => {
  const draft = plan(), pending: Record<string, (value: unknown) => void> = {}
  const view = mount(DcaPurchaseFields, { props: { plan: draft, code: '017641', transport: { request<T>(path: string): Promise<T> { return new Promise(resolve => { pending[path] = resolve as (value: unknown) => void }) } } } })
  await view.get('select').setValue('OTHER')
  await view.get('input[aria-label="渠道名称"]').setValue('银行')
  await view.setProps({ code: '019172' })
  pending['/api/v1/fund-product-summary/?code=019172']!(envelope('019172')); await flushPromises()
  pending['/api/v1/fund-product-summary/?code=017641']!(envelope()); await flushPromises()
  expect(draft.purchase_terms).toMatchObject({ channel: 'OTHER', channel_name: '银行', official_summary: { code: '019172' } })
  view.unmount()
})

it('keeps unavailable official fees unknown and retains channel inputs', async () => {
  const draft = plan()
  const view = mount(DcaPurchaseFields, { props: { plan: draft, code: '017641', transport: { async request<T>(): Promise<T> { return { schema_version: 'fund-product-summary-v1', data: { code: '017641', summary: null, issue: 'NOT_VERIFIED' } } as T } } } })
  await view.get('select').setValue('OTHER'); await flushPromises()
  await view.get('input[aria-label="渠道名称"]').setValue('支付宝')
  expect(view.text()).toContain('官方申购费资料尚未核实')
  expect(view.text()).not.toContain('实际申购费 0.00')
  expect(draft.purchase_terms).toMatchObject({ channel: 'OTHER', channel_name: '支付宝' })
  view.unmount()
})
