<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import { useResource,type ReadTransport } from '../features/read/resource'
import { decodeProductSummary } from '../features/fund-fees/contracts'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
const props=defineProps<{code:string;transport?:ReadTransport}>()
const page=useResource(async()=>decodeProductSummary(await (props.transport??api).request(`/api/v1/fund-product-summary/?code=${encodeURIComponent(props.code)}`),props.code), { key: () => `fund:fee:${props.code}`, transport: props.transport??api })
const s=computed(()=>page.value.value?.summary)
</script>
<template><div class="fund-fee-body">
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!page.value.value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="s"><h4>基金运作综合费率</h4>
    <p>{{s.comprehensive_rate != null ? `${s.comprehensive_rate}% / 年` : '尚未测算或无法提供'}}</p>
    <p class="read-note">运作费用已包含在净值中，不重复扣除。</p>
    <p class="read-note">来源：<a :href="s.source_url" target="_blank" rel="noopener noreferrer">{{s.source_name}}</a></p>
  </template><p v-else-if="!page.busy.value&&!page.error.value">该份额的官方基金运作综合费率尚未核实。</p>
  <p v-if="page.value.value?.diagnostic" role="status" class="read-note">{{page.value.value.diagnostic.message}}</p>
  <p v-else-if="page.value.value?.issue && page.value.value.issue !== 'EID_PRODUCT_SUMMARY_SEED_ONLY' && s" role="status" class="read-note">官方资料复核未完成，综合费率暂供参考。</p>
</div></template>
<style scoped>.fund-fee-body{min-width:360px;max-width:640px;white-space:normal;margin-top:12px}.fund-fee-body table{font-size:13px}.fund-fee-body h4{margin:16px 0 8px}</style>
