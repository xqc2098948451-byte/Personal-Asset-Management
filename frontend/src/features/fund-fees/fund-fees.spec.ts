import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import FundFeeDetails from '../../components/FundFeeDetails.vue'
import { decodeFees } from './contracts'

function fixture() {
  const rate={ kind:'PERCENT',value:'0.012',text:'1.20%' }
  return { schema_version:'fund-fees-v1',data:{code:'017641',evaluated_at:'2026-11-06T01:00:00Z',
    last_attempt_at:'2026-11-06T01:00:00Z',issue:null as string|null,schedule:{version:'FUND_FEE_REFERENCE_V1',code:'017641',
      name:'合成基金',currency:'CNY',source_url:'https://fundf10.eastmoney.com/jjfl_017641.html',
      source_name:'天天基金公开费率参考',source_date:null,captured_at:'2026-11-06T01:00:00Z',body_sha256:'a'.repeat(64),
      subscription:[{condition:'小于50万元',standard:rate,platform_discount:{...rate,value:'0.0012',text:'0.12%'}},
        {condition:'大于等于500万元',standard:{kind:'FIXED_CNY',value:'1000',text:'每笔1000元'},platform_discount:null}],
      redemption:[{condition:'小于7天',standard:{...rate,value:'0.015',text:'1.50%'},platform_discount:null}],
      operating:{management:rate,custody:{...rate,kind:'UNKNOWN',value:null as string|null,text:'--'},sales_service:{...rate,value:'0',text:'0.00%'}},
      other_operating:null,operating_included_in_nav:true,status:'PARTIAL'}} }
}

it('only reads on expansion and separates standard, platform discount, periods and unknown annual fees',async()=>{
  const request=vi.fn(async(_path:string)=>fixture())
  const wrapper=mount(FundFeeDetails,{props:{code:'017641',transport:{async request<T=unknown>(path:string):Promise<T>{ return await request(path) as T }}}})
  expect(request).not.toHaveBeenCalled()
  await wrapper.get('button').trigger('click'); await flushPromises()
  expect(request).toHaveBeenCalledExactlyOnceWith('/api/v1/fund-fees/?code=017641')
  for (const text of ['1.20 %','0.12 %','小于7天','天天基金优惠','未披露','0.00 %','已包含在净值','抓取时间','1000.00 元/笔']) expect(wrapper.text()).toContain(text)
  wrapper.unmount()
})

it('rejects mismatched code or unknown fee presented as zero',()=>{
  expect(()=>decodeFees(fixture(),'008971')).toThrow()
  const bad=fixture(); bad.data.schedule.operating.custody.value='0'
  expect(()=>decodeFees(bad,'017641')).toThrow()
})
