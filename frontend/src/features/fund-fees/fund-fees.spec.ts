import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import FundFeeDetails from '../../components/FundFeeDetails.vue'
import { summaryFixture } from './summary-fixtures'

it('only reads on expansion and displays the exact-share EID comprehensive annual fee',async()=>{
  const request=vi.fn(async(_path:string)=>({schema_version:'fund-product-summary-v1',data:{code:'017641',summary:summaryFixture(),issue:'EID_PRODUCT_SUMMARY_SEED_ONLY'}}))
  const wrapper=mount(FundFeeDetails,{props:{code:'017641',transport:{async request<T=unknown>(path:string):Promise<T>{ return await request(path) as T }}}})
  expect(request).not.toHaveBeenCalled()
  await wrapper.get('button').trigger('click'); await flushPromises()
  expect(request).toHaveBeenCalledExactlyOnceWith('/api/v1/fund-product-summary/?code=017641')
  for (const text of ['基金运作综合费率','0.66%','已包含在净值']) expect(wrapper.text()).toContain(text)
  expect(wrapper.get('a').attributes('href')).toContain('eid.csrc.gov.cn')
  for (const text of ['申购费率','赎回费率','托管费','销售服务费','抓取时间','来源生效日期']) expect(wrapper.text()).not.toContain(text)
  wrapper.unmount()
})

it('does not present an unmeasured printed comprehensive rate as confirmed',async()=>{
  const summary={...summaryFixture(),comprehensive_rate:null,disclosed_comprehensive_rate:'0.29',comprehensive_rate_reason:'NOT_YET_MEASURED'}
  const wrapper=mount(FundFeeDetails,{props:{code:'017641',transport:{async request<T=unknown>():Promise<T>{return {schema_version:'fund-product-summary-v1',data:{code:'017641',summary,issue:null}} as T}}}})
  await wrapper.get('button').trigger('click'); await flushPromises()
  expect(wrapper.text()).toContain('尚未测算')
  expect(wrapper.text()).not.toContain('0.29%')
  wrapper.unmount()
})

it('explains a technical acquisition failure without calling it source absence',async()=>{
  const wrapper=mount(FundFeeDetails,{props:{code:'017641',transport:{async request<T=unknown>():Promise<T>{return {
    schema_version:'fund-product-summary-v1',data:{code:'017641',summary:summaryFixture(),issue:'EID_SUMMARY_PDF_TIMEOUT',
      diagnostic:{category:'TECHNICAL',reason:'EID_SUMMARY_PDF_TIMEOUT',message:'原文已取得，PDF解析超时；不代表没有资料。'}}} as T}}}})
  await wrapper.get('button').trigger('click');await flushPromises()
  expect(wrapper.text()).toContain('PDF解析超时')
  expect(wrapper.text()).toContain('不代表没有资料')
  wrapper.unmount()
})
