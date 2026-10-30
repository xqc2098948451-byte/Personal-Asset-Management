import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BondsView from '../../views/BondsView.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { ApiError } from '../../api/client'

export const marketFixture = () => ({ schema_version: 'bond-market-read-v1', observed_at: '2026-10-30T11:10:00Z', data: {
  quote_count: 0,
  sources: [{ source_id: 'SOURCE05', enabled: true, status: 'FAILED', job_status: 'SKIPPED', attempted_at: '2026-10-30T11:00:00Z',
    finished_at: '2026-10-30T11:00:18Z', last_success_at: null, error_category: 'SOURCE_CAPTURE_FAILED' },
  { source_id: 'SOURCE06', enabled: true, status: 'SKIPPED', job_status: 'SKIPPED', attempted_at: '2026-10-30T11:00:00Z',
    finished_at: '2026-10-30T11:00:01Z', last_success_at: '2026-10-30T09:01:00Z', error_category: null }],
  contracts: [{ instrument_code: '250220', name: '测试国开债', issuer: '测试发行人', category: 'CDB',
    document_date: '2026-03-04', fetched_at: '2026-10-30T09:01:00Z', source_id: 'SOURCE06',
    source_url: 'https://www.chinamoney.com.cn/chinese/zqpmd/cdb.html', revision_id: 'fixture-only',
    status: 'PARTIAL_DATED_FACT_REVISION', reason: 'CURRENT_LEGAL_EFFECTIVITY_UNKNOWN',
    effectivity: 'DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN',
    fields: { '票面利率/浮动债首次票面利率(%)': '2.50', '兑付日': '2029-01-02', '付息频率': '按年付息' } }],
} })

describe('public bond data independent of valuation', () => {
  it('shows collected disclosures and failed quotes even without an assessment', async () => {
    const transport = fixtureTransport({ '/api/v1/bonds/': new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE'),
      '/api/v1/bonds/market-data/': marketFixture() })
    const w = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const section = w.get('[data-bond-market]')
    for (const text of ['已采集债券资料', '250220', '2.50', '2029-01-02', '2026-03-04', '报价采集失败', '已接受报价 0 只', '本次跳过', '资料仍保留']) expect(section.text()).toContain(text)
    expect(section.text()).toContain('当前合同效力仍未知')
    expect(section.findAll('a')).toHaveLength(1)
    expect(section.text()).not.toContain('当前价格 2.50')
    expect(transport.calls.every(call => !call.options)).toBe(true)
    w.unmount()
  })
  it('reports read failure without making up rows or triggering a collection', async () => {
    const transport = fixtureTransport({ '/api/v1/bonds/market-data/': new ApiError(503, 'UNAVAILABLE') })
    const w = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.get('[data-bond-market]').text()).toContain('UNAVAILABLE')
    expect(w.find('[aria-label="已采集债券资料"]').exists()).toBe(false)
    expect(transport.calls.filter(call => call.path.includes('market-data'))).toHaveLength(1)
    w.unmount()
  })
})
