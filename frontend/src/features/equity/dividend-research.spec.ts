import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import DividendResearch from './DividendResearch.vue'

const methods = Array.from({ length: 24 }, (_, n) => ({ index_code: String(n + 1).padStart(6, '0'),
  index_name: `指数 ${n + 1}`, rule_group: n < 2 ? '历史高股息' : '高股息＋低波',
  methodology_url: 'https://www.csindex.com.cn/method.pdf' }))
const share = (code: string, rate: string | null) => ({ code, share_name: `红利指数 ${code}`,
  nav: { as_of_date: '2026-11-06', unit_nav: '1.2345', cumulative_nav: '1.5000' },
  fee: rate === null ? undefined : { comprehensive_rate: rate, reason: null,
    publication_date: '2026-10-20', document_url: 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123',
    document_sha256: 'a'.repeat(64) } })
const body = { schema_version: 'dividend-research-v1', purpose: 'RESEARCH_ONLY_NOT_PURCHASE_OR_VALUATION_INPUT',
  observed_on: '2026-11-06', screening_date: '2026-11-06', candidate_leads: 74, collected_leads: 2, methods,
  records: [{ parent_code: '000001', index_code: '000001', eid_fund_id: '1', review_flag: false,
    status: 'COLLECTED', issue: null, fund_name: '红利基金 1', shares: [share('000001', '0.3'), share('000002', null)] },
  { parent_code: '000003', index_code: '000002', eid_fund_id: '2', review_flag: true,
    status: 'COLLECTED', issue: null, fund_name: '红利基金 2', shares: [share('000003', '0.2')] }] }

it('shows dated exact-share NAV and sorts operating fees with unknown values last', async () => {
  const calls: string[] = []
  const transport = { async request<T = unknown>(path: string): Promise<T> { calls.push(path); return body as T } }
  const w = mount(DividendResearch, { props: { transport } })
  await flushPromises()
  expect(calls).toEqual(['/api/v1/equity/dividend-research/'])
  expect(w.text()).toContain('2026-11-06')
  expect(w.text()).toContain('1.2345')
  expect(w.text()).toContain('未核验')
  const codes = () => w.findAll('tbody tr').map(row => row.get('th').text().slice(0, 6))
  expect(codes()).toEqual(['000001', '000002', '000003'])
  await w.get('th[aria-sort] button').trigger('click')
  expect(codes()).toEqual(['000003', '000001', '000002'])
  await w.get('th[aria-sort] button').trigger('click')
  expect(codes()).toEqual(['000001', '000003', '000002'])
  expect(w.get('th[aria-sort]').attributes('aria-sort')).toBe('descending')
})
