/** Synthetic exact-share EID contract; never a production fee schedule. */
export function summaryFixture() {
  return { version: 'EID_PRODUCT_SUMMARY_V1' as const, code: '017641', currency: 'CNY' as const,
    customer: 'ORDINARY' as const, source_name: '中国证监会基金电子披露网站',
    source_url: 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1502144',
    publication_date: '2026-06-05', title: '合成基金产品资料概要更新', body_sha256: 'a'.repeat(64),
    subscription: [{ lower: '0', upper: '500000' as string | null, kind: 'RATE' as 'RATE' | 'FIXED', value: '0.012' },
      { lower: '500000', upper: '5000000' as string | null, kind: 'RATE' as 'RATE' | 'FIXED', value: '0.008' },
      { lower: '5000000', upper: null as string | null, kind: 'FIXED' as 'RATE' | 'FIXED', value: '1000' }],
    operating_included_in_nav: true as const, verified_on: '2026-11-06', captured_at: '2026-11-06T03:38:01+00:00',
    comprehensive_rate: '0.66', fee_pages: [4], catalog_sha256: 'b'.repeat(64) }
}
