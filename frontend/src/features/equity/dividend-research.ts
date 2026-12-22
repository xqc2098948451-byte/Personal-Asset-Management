import { navFields, navLabels, optionalReason } from '../read/pool-nav'
import { bool, day, decimal, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'
import { exactDecimal } from '../fund-fees/contracts'

const shareCode = (value: unknown) => /^\d{6}$/.test(text(value)) ? value as string : invalid()
const hash = (value: unknown) => /^[0-9a-f]{64}$/.test(text(value)) ? value as string : invalid()
const method = shape({ index_code: text, index_name: text, rule_group: text, methodology_url: text })
export function navReason(reason: string) {
  return navLabels[reason] ?? '净值待核验'
}
const liveNav = shape({ ...navFields, reason: optionalReason, status: oneOf('MISSING', 'ACCEPTED', 'CONFLICT', 'UNVERIFIED'),
  unit_nav: nullable(decimal), as_of_date: nullable(day), observation_id: nullable(text) })
const optionalRate = (value: unknown) => value == null ? null : exactDecimal(value, 8, '100')
const optionalExcerpt = (value: unknown) => value == null ? null
  : typeof value === 'string' && value.length <= 20000 ? value : invalid()
const fee = shape({ comprehensive_rate: nullable((value: unknown) => exactDecimal(value, 8, '100')),
  management_fee: optionalRate, custody_fee: optionalRate, sales_service_fee: optionalRate,
  legal_fee_excerpt: optionalExcerpt,
  reason: nullable(text), publication_date: day, document_url: text, document_sha256: hash })
const metadata = shape(navFields)
const share = (value: unknown) => {
  const input = record(value)
  return { ...metadata(input), code: shareCode(input.code), share_name: text(input.share_name),
    profile_status: oneOf('ACCEPTED', 'MISSING')(input.profile_status),
    nav: input.nav === null ? null : invalid(), fee: input.fee == null ? null : fee(input.fee),
    fee_reason: input.fee_reason == null ? null : text(input.fee_reason),
    live_nav: input.live_nav == null ? null : liveNav(input.live_nav) }
}
const lead = shape({ parent_code: text, index_code: text, eid_fund_id: text, review_flag: bool,
  status: oneOf('UNVERIFIED', 'DETAIL_VERIFIED', 'COLLECTED'), issue: nullable(text),
  fund_name: nullable(text), manager_name: (value: unknown) => value == null ? null : text(value), shares: list(share) })

export function decodeDividendResearch(value: unknown) {
  const input = record(value)
  if (input.schema_version !== 'dividend-research-v1' || input.operational !== true
    || input.purpose !== 'LIVE_OFFICIAL_DATA') return invalid()
  const output = { observed_on: nullable(day)(input.observed_on), screening_date: day(input.screening_date),
    candidate_leads: integer(input.candidate_leads), collected_leads: integer(input.collected_leads),
    methods: list(method)(input.methods), records: list(lead)(input.records) }
  if (output.methods.length !== 24 || output.candidate_leads !== 74 || output.collected_leads !== output.records.length) return invalid()
  return output
}
