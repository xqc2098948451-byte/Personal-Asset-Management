import type { ReturnRow } from './contracts'
export type Order='ABS'|'ASC'|'DESC'
function exact(value:string){const [whole,fraction='']=value.replace('-','').split('.');const n=BigInt(whole!+fraction.padEnd(40,'0'));return value.startsWith('-')?-n:n}
export function sortReturns(rows:ReturnRow[],order:Order):ReturnRow[]{
  return [...rows].sort((a,b)=>{
    if(a.deviation_pp===null)return b.deviation_pp===null?a.code.localeCompare(b.code):1
    if(b.deviation_pp===null)return -1
    let av=exact(a.deviation_pp),bv=exact(b.deviation_pp)
    if(order==='ABS'){av=av<0?-av:av;bv=bv<0?-bv:bv}
    return av===bv?a.code.localeCompare(b.code):(av<bv?-1:1)*(order==='DESC'?-1:1)
  })
}
export function percent(value:string|null,signed=false):string {
  if(value===null)return '—'
  const v=Number(value),result=v.toFixed(2)
  return (signed&&v>0?'+':'')+(result==='-0.00'?'0.00':result)
}
export const reasonText:Record<string,string>={DOMESTIC_REPORT_MISSING:'尚未取得本期报告',FULL_PERIOD_RETURN_MISSING:'本份额未披露完整期间收益',
  AMBIGUOUS_REPORT_TABLE:'报告中的份额收益尚待核对',BENCHMARK_PERIOD_RETURN_MISSING:'美国基准未取得合格的本期NAV总回报',FX_ENDPOINT_MISSING:'缺少期间端点汇率'}
