import type { ReturnRow } from './contracts'
export type Order='ABS'|'ASC'|'DESC'
export type PoolOrder=Order|'DEFAULT'
function exact(value:string){const [whole,fraction='']=value.replace('-','').split('.');const n=BigInt(whole!+fraction.padEnd(40,'0'));return value.startsWith('-')?-n:n}
function compare(a:string|null,b:string|null,order:Order){
  if(a===null)return b===null?0:1
  if(b===null)return -1
  let av=exact(a),bv=exact(b)
  if(order==='ABS'){av=av<0?-av:av;bv=bv<0?-bv:bv}
  return av===bv?0:(av<bv?-1:1)*(order==='DESC'?-1:1)
}
export function sortReturns(rows:ReturnRow[],order:Order):ReturnRow[]{
  return [...rows].sort((a,b)=>compare(a.deviation_pp,b.deviation_pp,order)||a.code.localeCompare(b.code))
}
export function sortPoolByDeviation<T extends {share_code:string}>(members:T[],rows:ReturnRow[],order:Order):T[]{
  const values=new Map(rows.map(row=>[row.code,row.deviation_pp]))
  return [...members].sort((a,b)=>compare(values.get(a.share_code)??null,values.get(b.share_code)??null,order)||a.share_code.localeCompare(b.share_code))
}
export function percent(value:string|null,signed=false):string {
  if(value===null)return '—'
  const v=Number(value),result=v.toFixed(2)
  return (signed&&v>0?'+':'')+(result==='-0.00'?'0.00':result)
}
export const reasonText:Record<string,string>={DOMESTIC_REPORT_MISSING:'尚未取得本期报告，不能判断为官方未披露',FULL_PERIOD_RETURN_MISSING:'完整期间收益尚未核实',
  REPORT_PERIOD_NOT_COVERED:'报告未覆盖本份额完整期间收益',REPORT_TABLE_LAYOUT_UNSUPPORTED:'报告已取得，份额收益表尚未成功解析',
  AMBIGUOUS_REPORT_TABLE:'报告中的份额收益尚待核对',BENCHMARK_PERIOD_RETURN_MISSING:'美国基准未取得合格的本期NAV总回报',FX_ENDPOINT_MISSING:'缺少期间端点汇率'}
