import { day, invalid, json, record, text } from '../read/decode'

export type OfficialSummary = Record<string, unknown> & {
  version: 'EID_PRODUCT_SUMMARY_V1'; code: string; currency: 'CNY'; customer: 'ORDINARY';
  source_name: string; source_url: string; publication_date: string; title: string; body_sha256: string;
  subscription: Array<{ lower: string; upper: string | null; kind: 'RATE' | 'FIXED'; value: string }>;
  operating_included_in_nav: true; comprehensive_rate?: string | null
}
export type PurchaseTerms = { schema_version: 1; channel: 'MANAGER_OWN_DIRECT'; fee_amount: string } |
  { schema_version: 1; channel: 'OTHER'; channel_name: string; discount: string; official_summary?: OfficialSummary }

export function exactDecimal(value: unknown, places: number, maximum: string): string {
  if (typeof value !== 'string' || value.length > 40 || !new RegExp(`^(?:0|[1-9][0-9]*)(?:\\.[0-9]{1,${places}})?$`).test(value)) return invalid()
  const units = (v: string) => { const [whole, fraction = ''] = v.split('.'); return BigInt(whole! + fraction.padEnd(places, '0')) }
  if (units(value) > units(maximum)) return invalid()
  return value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value
}
export function decodeOfficialSummary(value: unknown, code?: string): OfficialSummary {
  const s = record(value)
  if (s.version !== 'EID_PRODUCT_SUMMARY_V1' || typeof s.code !== 'string' || !/^\d{6}$/.test(s.code)
    || code !== undefined && code !== s.code || s.currency !== 'CNY' || s.customer !== 'ORDINARY'
    || s.operating_included_in_nav !== true || typeof s.source_url !== 'string'
    || !/^https?:\/\/eid\.csrc\.gov\.cn\/fund\/disclose\/instance_show_pdf_id\.do\?instanceid=[1-9][0-9]{0,8}$/.test(s.source_url)
    || typeof s.body_sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(s.body_sha256)
    || !Array.isArray(s.subscription) || s.subscription.length > 16) return invalid()
  text(s.source_name); text(s.title); day(s.publication_date)
  if (s.comprehensive_rate !== undefined && s.comprehensive_rate !== null) exactDecimal(s.comprehensive_rate, 8, '100')
  let next: string | null = '0'
  for (const [index, value] of s.subscription.entries()) {
    const tier = record(value)
    const lower = exactDecimal(tier.lower, 2, '1000000000000000')
    const upper = tier.upper === null ? null : exactDecimal(tier.upper, 2, '1000000000000000')
    if (next === null || lower !== next || (upper === null) !== (index === s.subscription.length - 1)
      || !['RATE', 'FIXED'].includes(String(tier.kind))) return invalid()
    if (upper !== null) {
      const cents = (v: string) => { const [w, f = ''] = v.split('.'); return BigInt(w! + f.padEnd(2, '0')) }
      if (cents(upper) <= cents(lower)) return invalid()
    }
    exactDecimal(tier.value, tier.kind === 'RATE' ? 12 : 2, tier.kind === 'RATE' ? '1' : '1000000')
    next = upper
  }
  // Preserve the complete, unchanged server-reviewed document snapshot.
  return json(s) as OfficialSummary
}
export function decodePurchaseTerms(value: unknown): PurchaseTerms {
  const p = record(value), keys = Object.keys(p)
  if (p.schema_version !== 1) return invalid()
  if (p.channel === 'MANAGER_OWN_DIRECT') {
    if (keys.length !== 3 || !keys.every(k => ['schema_version', 'channel', 'fee_amount'].includes(k))) return invalid()
    return { schema_version: 1, channel: p.channel, fee_amount: exactDecimal(p.fee_amount, 2, '92233720368547758.07') }
  }
  if (p.channel !== 'OTHER' || keys.length !== 5 || !keys.every(k => ['schema_version', 'channel', 'channel_name', 'discount', 'official_summary'].includes(k))
    || typeof p.channel_name !== 'string' || !p.channel_name.trim() || p.channel_name.trim().length > 80 || [...p.channel_name].some(char => char.charCodeAt(0) < 32)) return invalid()
  const summary = decodeOfficialSummary(p.official_summary)
  if (!summary.subscription.length) return invalid()
  return { schema_version: 1, channel: p.channel, channel_name: p.channel_name.trim(),
    discount: exactDecimal(p.discount, 4, '10'), official_summary: summary }
}
export function decodeProductSummary(value: unknown, code: string) {
  const envelope = record(value), data = record(envelope.data)
  if (envelope.schema_version !== 'fund-product-summary-v1' || data.code !== code
    || data.issue !== null && typeof data.issue !== 'string') return invalid()
  let diagnostic:null|{category:string;reason:string;message:string}=null
  if(data.diagnostic!==undefined&&data.diagnostic!==null){
    const d=record(data.diagnostic),category=text(d.category)
    if(!['TECHNICAL','RESTRICTED','DEFERRED','SOURCE_ERROR','NOT_DISCLOSED','NOT_COLLECTED','UNCONFIRMED'].includes(category))return invalid()
    diagnostic={category,reason:text(d.reason),message:text(d.message)}
  }
  return { code, summary: data.summary === null ? null : decodeOfficialSummary(data.summary, code), issue: data.issue as string | null,diagnostic }
}
