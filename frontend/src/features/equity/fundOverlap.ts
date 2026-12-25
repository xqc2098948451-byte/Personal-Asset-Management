import { withDefault } from '../finance/contracts'
import { holdingFundName } from './fund-names'
import { bool, day, decimal, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'

export const statuses = {
  DISCLOSURES_MISSING:'待补充披露 / 未知', REJECTED_FUTURE_DISCLOSURE:'披露晚于估值日，已拒绝',
  MANUAL_REVIEW_REQUIRED:'需要人工复核', PARTIAL:'部分披露', READY:'披露可用',
}
// Django may encode a very small Decimal as 1E-8 or an empty sum as integer zero.
const decimalZero = /^0(?:\.0+)?(?:[Ee][+-]?\d+)?$/
function ratio(raw:unknown) {
  if (raw === 0 || raw === 1) return String(raw)
  if (decimalZero.test(text(raw))) return '0'
  const match = /^(\d)(?:\.(\d+))?[Ee]-(\d{1,3})$/.exec(text(raw))
  if (match && Number(match[3]) === 0) return invalid()
  const value = decimal(match ? '0.' + '0'.repeat(Math.max(0,parseInt(match[3]!,10)-1)) + match[1] + (match[2] ?? '') : raw)
  return /^(?:0(?:\.\d+)?|1(?:\.0+)?)$/.test(value) ? value : invalid()
}
const weight = withDefault(nullable(ratio),null)
const coverage = {disclosed_coverage:weight,unknown_weight:weight}
const optionalText = withDefault(nullable(text),null)
const optionalDay = withDefault(nullable(day),null)
const evidence = withDefault(nullable(shape({
  parent_code:optionalText, report_type:optionalText, report_end_date:optionalDay, published_at:optionalText,
  document_id:optionalText, evidence_hash:optionalText, payload_hash:optionalText,
})),null)
const route = {share_code:text, parent_code:optionalText, target_etf_code:optionalText}
const pending = shape({
  ...route, coverage_kind:optionalText, valuation_pending:bool, collection_pending:bool,
  last_collection_status:optionalText, last_collection_reason:optionalText,
})
export const decodeReadiness = shape({pending_holdings:withDefault(list(pending),[])})
const markets = new Map(Object.entries({US:'美股', CN:'A股', SH:'A股', SZ:'A股', HK:'港股', FUND:'基金'}))
export function marketLabel(market:string) {
  return markets.get(market) ?? '其他'
}
// Input is a normalized, non-negative ratio from the decoder.
export function hasPositiveWeight(value:string|null) {
  return /[1-9]/.test(value ?? '')
}
export function fundLabel(code:string, etf=false) {
  const name = holdingFundName(code)
  if (name !== '名称未提供') return `${name}（${code}）`
  return etf || /^(?:5[168]\d{4}|159\d{3})$/.test(code) ? `ETF ${code}` : `基金 ${code}`
}
export function pendingLabel(row:ReturnType<typeof pending>) {
  return [row.valuation_pending && '待估值', row.collection_pending && (row.coverage_kind==='TARGET_UNAVAILABLE'
    ? '目标 ETF 待采集' : '待采集')].filter(Boolean).join(' · ') || '披露待更新'
}
const disclosure = shape({
  ...route, ...coverage, target_weight:weight, coverage_kind:optionalText, stale_reason:optionalText,
  disclosure:evidence, target_disclosure:evidence,
  fund_holdings:withDefault(list(shape({security_id:text, weight_of_nav:weight})),[]),
})
function decodeDisclosure(raw:unknown) {
  const {fund_holdings,...row} = disclosure(raw)
  // The current projection includes the ETF in the fund instruments list.
  row.target_weight ??= fund_holdings.find(item => item.security_id===row.target_etf_code)?.weight_of_nav ?? null
  return row
}
const contribution = shape({
  ...route, portfolio_weight:weight, direct_weight:weight, target_weight:weight,
  target_equity_weight:weight, weight_of_nav:weight,
})
// Projection amounts can include fractional minor units. Keep Decimal strings intact.
function marketValue(raw:unknown) {
  if (typeof raw==='number') return integer(raw)
  if (decimalZero.test(text(raw))) return '0'
  const value=decimal(raw)
  return value.startsWith('-') ? invalid() : value
}
const security = {market:text, security_id:text}
const indexGroup = shape({
  index_id:text, index_name:text, member_codes:list(text), market_value_minor:marketValue,
  portfolio_weight:ratio, ...coverage, holdings:list(shape({...security, weight_of_nav:ratio})),
})
const indexPair = shape({
  index_a:text, index_b:text, overlap_lower_bound:nullable(ratio),
  portfolio_common_exposure_lower_bound:nullable(ratio), common_securities:list(shape(security)),
  member_pair_count:integer, member_pair_min:nullable(ratio), member_pair_max:nullable(ratio),
})
const ungroupedFund = shape({
  share_code:text, parent_code:optionalText, index_id:optionalText, index_name:optionalText,
  verification_status:text, reason:optionalText,
})
const fields = {
  run_id:withDefault(nullable(text),null),
  issuer_groups:withDefault(list(shape({issuer_id:text,issuer_name:text,share_classes:list(text),portfolio_weight:ratio})),[]),
  index_groups:withDefault(list(indexGroup),[]),
  index_pairs:withDefault(list(indexPair),[]),
  ungrouped_funds:withDefault(list(ungroupedFund),[]),
  ...coverage,
  funds:withDefault(list(shape({fund_code:text,...coverage})),[]),
  pairs:withDefault(list(shape({fund_a:text,fund_b:text,same_parent:withDefault(bool,false),overlap_lower_bound:weight})),[]),
  look_through:withDefault(list(shape({market:text,security_id:text,security_name:optionalText,portfolio_weight:weight,
    contributions:withDefault(list(contribution),[])})),[]),
}
export const decodeOverlap = shape({
  mode:withDefault(nullable(oneOf('AUTO','MANUAL')),null),
  owner_fund_codes:withDefault(list(text),[]), owner_valuation_date:optionalDay,
  disclosures:withDefault(list(decodeDisclosure),[]), pending_holdings:withDefault(list(pending),[]),
  ...fields, status:oneOf(...Object.keys(statuses) as (keyof typeof statuses)[]),
  reason:withDefault(nullable(text),null),proxy:withDefault(nullable(shape(fields)),null),
})
export const limit = 512000
export function disclosureBody(source:string, valuationDate:string|null) {
  const size = (value:string) => new TextEncoder().encode(value).length
  if (size(source)>limit) invalid()
  JSON.parse(source) // Reject malformed tokens before the lossless transformation.
  // Preserve decimal tokens as strings before JSON.parse can round NAV fractions.
  const exact = source.replace(/"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g,
    token => token.startsWith('"') || !/[.eE]/.test(token) ? token : JSON.stringify(token))
  const body = record(JSON.parse(exact, (_,v) => typeof v==='number' && !Number.isSafeInteger(v) ? invalid() : v))
  if (Object.keys(body).some(k => !['valuation_date','funds','direct_holdings'].includes(k)) ||
      !Array.isArray(body.funds) || (body.direct_holdings!==undefined && !Array.isArray(body.direct_holdings))) invalid()
  if (body.valuation_date!==undefined && day(body.valuation_date)!==valuationDate) invalid()
  if (valuationDate) body.valuation_date=valuationDate
  if (size(JSON.stringify(body))>limit) invalid()
  return body
}
