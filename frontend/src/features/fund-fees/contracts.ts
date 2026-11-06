import { bool, day, decimal, invalid, list, nullable, oneOf, shape, text } from '../read/decode'

const rate=shape({kind:oneOf('PERCENT','FIXED_CNY','UNKNOWN'),value:nullable(decimal),text})
const tier=shape({condition:text,standard:rate,platform_discount:nullable(rate)})
const schedule=shape({version:text,code:text,name:text,currency:oneOf('CNY'),source_url:text,source_name:text,
  source_date:nullable(day),captured_at:text,body_sha256:text,subscription:list(tier),redemption:list(tier),
  operating:shape({management:rate,custody:rate,sales_service:rate}),other_operating:nullable(text),
  operating_included_in_nav:bool,status:oneOf('COMPLETE','PARTIAL')})
const envelope=shape({schema_version:text,data:shape({code:text,schedule:nullable(schedule),issue:nullable(text),
  last_attempt_at:nullable(text),evaluated_at:text})})

export function decodeFees(value:unknown,code:string) {
  const result=envelope(value)
  if(result.schema_version!=='fund-fees-v1'||result.data.code!==code) return invalid()
  const s=result.data.schedule
  if(s) {
    if(s.version!=='FUND_FEE_REFERENCE_V1'||s.code!==code||!/^\d{6}$/.test(code)
      ||s.source_url!==`https://fundf10.eastmoney.com/jjfl_${code}.html`||!s.operating_included_in_nav
      || !/^[0-9a-f]{64}$/.test(s.body_sha256)||!s.subscription.length||!s.redemption.length
      ||s.subscription.length>32||s.redemption.length>32) return invalid()
    const rates=[...Object.values(s.operating),...s.subscription.flatMap(r=>[r.standard,...r.platform_discount?[r.platform_discount]:[]]),...s.redemption.map(r=>r.standard)]
    if(rates.some(r=>(r.kind==='UNKNOWN')!==(r.value===null)||r.value!==null&&(Number(r.value)<0||r.kind==='PERCENT'&&Number(r.value)>1))) return invalid()
    if(Object.values(s.operating).some(r=>r.kind==='FIXED_CNY')||s.redemption.some(r=>r.platform_discount!==null)) return invalid()
  }
  return result.data
}
