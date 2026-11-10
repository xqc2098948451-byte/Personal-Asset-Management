import { day,invalid,record,text } from '../read/decode'
import scope from './scope.json'
export type Index='SP500'|'NASDAQ100'
export type ReturnRow={code:string;name:string;share_class:string;domestic_return_pct:string|null;benchmark_cny_return_pct:string|null;
  deviation_pp:string|null;status:'AVAILABLE'|'PENDING';reason:string|null;publication_date:string|null;source_url:string|null}
type Fx={date:string;cny_per_usd:string}
export type Returns={index:Index;period:string|null;periods:string[];snapshot_id:string|null;captured_at:string|null;ticker:'VOO'|'QQQM';
  bounds:{kind:'QUARTERLY'|'ANNUAL';start:string;end:string;base:string}|null;benchmark_usd_return_pct:string|null;fx_start:Fx|null;fx_end:Fx|null;rows:ReturnRow[]}
const reasons=new Set(['DOMESTIC_REPORT_MISSING','FULL_PERIOD_RETURN_MISSING','AMBIGUOUS_REPORT_TABLE','BENCHMARK_PERIOD_RETURN_MISSING','FX_ENDPOINT_MISSING','REPORT_PERIOD_NOT_COVERED','REPORT_TABLE_LAYOUT_UNSUPPORTED'])
const period=(value:unknown)=>{const s=text(value);if(!/^20\d{2}(Q[1-4]|Y)$/.test(s))return invalid();return s}
function decimal(value:unknown):string|null {
  if(value===null)return null
  const s=text(value)
  if(s.length>64||! /^-?(0|[1-9]\d*)(\.\d{1,40})?$/.test(s)||!Number.isFinite(Number(s))||Math.abs(Number(s))>100000)return invalid()
  return s
}
function fx(value:unknown):Fx|null {
  if(value===null)return null
  const p=record(value),valueText=decimal(p.cny_per_usd)
  if(valueText===null||Number(valueText)<=0||Number(valueText)>1000)return invalid()
  return {date:day(p.date),cny_per_usd:valueText}
}
export function decodeReturns(value:unknown,index:Index,selected?:string):Returns {
  const e=record(value),d=record(e.data)
  if(e.schema_version!=='fund-return-comparison-v1'||d.index!==index||d.ticker!==(index==='SP500'?'VOO':'QQQM')
    ||!Array.isArray(d.periods)||d.periods.length>128||!Array.isArray(d.rows)||d.rows.length>55)return invalid()
  const periods=d.periods.map(period),chosen=d.period===null?null:period(d.period)
  if(new Set(periods).size!==periods.length||selected!==undefined&&chosen!==selected)return invalid()
  const snapshot=d.snapshot_id===null?null:text(d.snapshot_id),captured=d.captured_at===null?null:text(d.captured_at)
  if((snapshot===null)!==(captured===null)||snapshot!==null&&!/^[0-9a-f-]{36}$/.test(snapshot)||captured!==null&&(!/T.*(?:Z|\+00:00)$/.test(captured)||!Number.isFinite(Date.parse(captured))))return invalid()
  let bounds:Returns['bounds']=null
  if(d.bounds!==null){const b=record(d.bounds);if(!['QUARTERLY','ANNUAL'].includes(String(b.kind))||chosen===null)return invalid()
    bounds={kind:b.kind as 'QUARTERLY'|'ANNUAL',start:day(b.start),end:day(b.end),base:day(b.base)}
    const year=Number(chosen.slice(0,4)),quarter=chosen.endsWith('Y')?1:Number(chosen.at(-1)),month=(quarter-1)*3
    const iso=(v:Date)=>v.toISOString().slice(0,10),start=new Date(Date.UTC(year,chosen.endsWith('Y')?0:month,1))
    const end=new Date(Date.UTC(chosen.endsWith('Y')?year+1:year,chosen.endsWith('Y')?0:month+3,0))
    if(bounds.start!==iso(start)||bounds.end!==iso(end)||bounds.base!==iso(new Date(start.getTime()-86400000))||bounds.kind!==(chosen.endsWith('Y')?'ANNUAL':'QUARTERLY'))return invalid()
  }
  const first=fx(d.fx_start),last=fx(d.fx_end)
  if(bounds&&(first&&first.date>bounds.base||last&&last.date>bounds.end))return invalid()
  const codes=new Set<string>()
  const rows=d.rows.map(value=>{
    const r=record(value),code=text(r.code),state=text(r.status),reason=r.reason===null?null:text(r.reason)
    if(!/^\d{6}$/.test(code)||(scope as Record<string,string>)[code]!==index||codes.has(code)||!['AVAILABLE','PENDING'].includes(state))return invalid()
    codes.add(code)
    const domestic=decimal(r.domestic_return_pct),benchmark=decimal(r.benchmark_cny_return_pct),deviation=decimal(r.deviation_pp)
    if(state==='AVAILABLE'&&(domestic===null||benchmark===null||deviation===null||reason!==null||first===null||last===null)
      ||state==='PENDING'&&(deviation!==null||benchmark!==null||reason===null||!reasons.has(reason)))return invalid()
    const url=r.source_url===null?null:text(r.source_url),published=r.publication_date===null?null:day(r.publication_date)
    if(url!==null&&!/^https?:\/\/eid\.csrc\.gov\.cn\/fund\/disclose\/instance_show_pdf_id\.do\?instanceid=[1-9]\d{0,8}$/.test(url)||domestic!==null&&(url===null||published===null))return invalid()
    return {code,name:text(r.name),share_class:text(r.share_class),status:state as ReturnRow['status'],reason,
      domestic_return_pct:domestic,benchmark_cny_return_pct:benchmark,deviation_pp:deviation,publication_date:published,source_url:url}
  })
  if(snapshot===null&&rows.length||snapshot!==null&&(chosen===null||!periods.includes(chosen)||bounds===null))return invalid()
  return {index,period:chosen,periods,snapshot_id:snapshot,captured_at:captured,ticker:d.ticker as Returns['ticker'],bounds,
    benchmark_usd_return_pct:decimal(d.benchmark_usd_return_pct),fx_start:first,fx_end:last,rows}
}
