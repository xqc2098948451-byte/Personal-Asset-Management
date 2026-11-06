<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import { useResource,type ReadTransport } from '../features/read/resource'
import { decodeFees } from '../features/fund-fees/contracts'
import { amount } from '../features/read/format'
const props=defineProps<{code:string;transport?:ReadTransport}>()
const page=useResource(async()=>decodeFees(await (props.transport??api).request(`/api/v1/fund-fees/?code=${props.code}`),props.code))
const s=computed(()=>page.value.value?.schedule)
function fee(r:{kind:string;value:string|null}) { return r.kind==='UNKNOWN'?'未披露':amount(r.value,r.kind==='PERCENT'?'fraction':'CNY',2)+(r.kind==='FIXED_CNY'?'/笔':'') }
</script>
<template><div class="fund-fee-body">
  <p v-if="page.error.value" role="status">{{page.error.value}}</p><p v-else-if="page.busy.value">正在读取已入库费率…</p>
  <template v-if="s"><h4>申购费率</h4><table><thead><tr><th>申购金额条件</th><th>标准费率</th><th>天天基金优惠</th></tr></thead><tbody>
    <tr v-for="r in s.subscription" :key="r.condition"><td>{{r.condition}}</td><td>{{fee(r.standard)}}</td><td>{{r.platform_discount?fee(r.platform_discount):'未披露'}}</td></tr></tbody></table>
    <h4>赎回费率</h4><table><thead><tr><th>持有期限</th><th>标准费率</th></tr></thead><tbody><tr v-for="r in s.redemption" :key="r.condition"><td>{{r.condition}}</td><td>{{fee(r.standard)}}</td></tr></tbody></table>
    <h4>运作年费率</h4><p>管理费 {{fee(s.operating.management)}} · 托管费 {{fee(s.operating.custody)}} · 销售服务费 {{fee(s.operating.sales_service)}}</p>
    <p class="read-note">运作费已包含在净值中，不重复扣除。其他运作费用未披露。平台优惠仅供参考，实际费率以交易渠道为准。</p>
    <p class="read-note">来源：<a :href="s.source_url" target="_blank" rel="noopener noreferrer">{{s.source_name}}</a> · 抓取时间 {{s.captured_at}} · 来源生效日期 {{s.source_date??'未披露'}}</p>
  </template><p v-else-if="!page.busy.value&&!page.error.value">尚未采集到该份额的费率。</p>
  <p v-if="page.value.value?.issue&&s" role="status" class="read-note">最近复核未完成，保留上述已入库费率和抓取时间。</p>
</div></template>
<style scoped>.fund-fee-body{min-width:360px;max-width:640px;white-space:normal;margin-top:12px}.fund-fee-body table{font-size:13px}.fund-fee-body h4{margin:16px 0 8px}</style>
