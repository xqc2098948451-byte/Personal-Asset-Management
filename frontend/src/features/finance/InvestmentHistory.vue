<script setup lang="ts">
import { computed } from 'vue'
import { useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { day, decimal, list, nullable, oneOf, shape, text } from '../read/decode'
import { amount } from '../read/format'
const props = defineProps<{ transport: ReadTransport }>()
const decode = shape({ data: shape({ lookup: nullable(text), records: list(shape({ id: text, preview_id: text, content_hash: text,
  module: oneOf('equity', 'gold', 'bond'), instrument_code: text, as_of_date: day,
  kind: oneOf('BUY', 'SELL', 'COUPON', 'REDEMPTION'), amount: decimal, removed_cost: decimal, realized_pl: decimal, interest: decimal })) }) })
const page = useResource(async () => decode(await props.transport.request('/api/v1/investments/settlements/')).data.records, { key: 'finance:settlements', transport: props.transport })
useAutoRefresh(page.refresh, () => page.busy.value, 60_000, () => !!page.error.value)
const rows = computed(() => page.value.value ?? [])
const kinds = { BUY: '买入', SELL: '卖出', COUPON: '票息到账', REDEMPTION: '本金兑付' }
</script>

<template><details class="common-card"><summary>最近投资结算</summary>
  <p class="read-note">最近50笔已确认记录。本金回收不等于收益；实收、移出成本、已实现盈亏和票息分别列示。</p>
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!page.value.value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <p v-if="page.value.value && !rows.length && !page.busy.value && !page.error.value" class="read-empty">暂无投资结算记录。</p>
  <div v-if="rows.length" class="table-scroll" tabindex="0" aria-label="投资结算记录"><table><thead><tr><th>结算日期</th><th>代码</th><th>类型</th><th>实付 / 实收</th><th>移出成本</th><th>已实现盈亏</th><th>票息</th></tr></thead><tbody>
    <tr v-for="row in rows" :key="row.id"><td>{{ row.as_of_date }}</td><td>{{ row.instrument_code }}</td><td>{{ kinds[row.kind] }}</td><td>{{ amount(row.amount, 'CNY', 2) }}</td><td>{{ amount(row.removed_cost, 'CNY', 2) }}</td><td>{{ amount(row.realized_pl, 'CNY', 2) }}</td><td>{{ amount(row.interest, 'CNY', 2) }}</td></tr>
  </tbody></table></div>
</details></template>
