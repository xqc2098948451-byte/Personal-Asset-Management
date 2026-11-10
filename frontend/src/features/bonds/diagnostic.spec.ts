import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import QuoteDiagnostic from './QuoteDiagnostic.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { readDiagnostic } from './diagnostic'
const path = '/api/v1/bonds/quote-diagnostic/'
const sample = () => ({ schema_version: 'abc-quote-diagnostic-v1', data: { run_id: 'test-run', attempt: 1,
  scheduled_slot: '2026-11-10T03:30:00Z', query_date: '2026-11-10', checked_at: '2026-11-10T03:31:00Z',
  phase: 'PUBLISH', update_state: 'CHANGED', outcome: 'FAILED', reason: 'SOURCE05_DB_LOCKED',
  failure_category: 'STORAGE', failure_domain: 'LOCAL', request_sent: true, response_received: true,
  http_status: 200, row_count: 147, events: [{ phase: 'PUBLISH', at: '2026-11-10T03:31:00Z', elapsed_ms: 60000 }] } })
describe('ABC quote diagnostics pilot', () => {
  it('keeps detected change distinct from database failure and reads only', async () => {
    const transport = fixtureTransport({ [path]: sample() })
    const w = mount(QuoteDiagnostic, { props: { transport } }); await flushPromises()
    expect(w.text()).toContain('发现新信息'); expect(w.text()).toContain('采集失败')
    expect(w.text()).toContain('数据库正被占用'); expect(w.text()).toContain('保存报价')
    expect(transport.calls.every(c => !c.options)).toBe(true); w.unmount()
  })
  it('rejects unknown schema and unknown outcomes rather than guess success', async () => {
    await expect(readDiagnostic(fixtureTransport({ [path]: { ...sample(), schema_version: 'wrong' } }))).rejects.toThrow()
    const data = sample(); data.data.outcome = 'HEALTHY'
    await expect(readDiagnostic(fixtureTransport({ [path]: data }))).rejects.toThrow()
  })
  it('calls empty records a completed query, not a failed or new quote', async () => {
    const data = sample(); Object.assign(data.data, { update_state: 'NO_RECORDS', outcome: 'SUCCEEDED', reason: 'SOURCE05_NO_RECORDS', row_count: 0 })
    const w = mount(QuoteDiagnostic, { props: { transport: fixtureTransport({ [path]: data }) } }); await flushPromises()
    expect(w.text()).toContain('本次无报价记录'); expect(w.text()).toContain('保留上次有效报价')
    expect(w.text()).not.toContain('采集失败'); w.unmount()
  })
})
