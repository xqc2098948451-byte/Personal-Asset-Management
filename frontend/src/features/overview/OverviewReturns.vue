<script setup lang="ts">
import { computed } from 'vue'
import { metric, readEnvelope, sameRun, type Envelope } from '../read/contracts'
import { invalid, record } from '../read/decode'
import { percent, reason } from '../read/format'
import { problem, useResource, type ReadTransport } from '../read/resource'

const props = defineProps<{ overview: Envelope<unknown>; transport: ReadTransport }>()
const sources = [
  { path: 'bonds', field: 'cost_xirr', key: 'bond_portfolio.cost_xirr', name: '债券成本年化' },
  { path: 'equity', field: 'unrealized_return', key: 'equity.unrealized_return', name: '股票浮动收益率' },
  { path: 'gold', field: 'unrealized_return', key: 'gold.unrealized_return', name: '黄金浮动收益率' },
]
const returns = useResource(async () => {
  const overview = props.overview
  return Promise.all(sources.map(async source => {
    try {
      const raw = await props.transport.request(`/api/v1/${source.path}/`)
      const response = readEnvelope(raw, 'asset-read-v1', data => {
        const field = record(data)[source.field]
        if (field === undefined) return null
        const value = metric(field)
        if (value.metric_key !== source.key || !['fraction', 'DECIMAL_RATE'].includes(value.unit)) return invalid()
        return value
      })
      sameRun(overview, response)
      const value = response.data
      return { name: source.name, value: value?.state === 'EVALUATED' ? value.value : null,
        missing: value ? reason(value.not_evaluated_reason) : '本批次未提供', failed: false }
    } catch (cause) {
      return { name: source.name, value: null, missing: problem(cause), failed: true }
    }
  }))
}, { key: () => `overview:returns:${props.overview.run_id}:${props.overview.strategy_version_id}:${props.overview.data_generation}`, transport: props.transport })
const summary = computed(() => returns.value.value?.map((item, index) => {
  const previous = returns.value.value?.[index - 1]
  const name = index === 2 && previous?.value != null && item.value !== null ? '黄金' : item.name
  if (item.value === null) return name + ' —（' + item.missing + '）。'
  const value = percent(item.value, 2)
  const positive = index > 0 && !value.startsWith('-') && value !== '0.00' ? '+' : ''
  const end = index === 1 && returns.value.value?.[2]?.value != null ? '，' : '。'
  return name + ' ' + positive + value + '%' + end
}).join(''))
</script>

<template>
  <article aria-labelledby="returns-heading">
    <h3 id="returns-heading">收益</h3>
    <p v-if="!returns.value.value" role="status">正在读取收益。</p>
    <p v-else>
      {{ summary }}
      <button v-if="returns.value.value.some(item => item.failed)" type="button" :disabled="returns.busy.value" @click="returns.refresh">重试读取</button>
    </p>
  </article>
</template>

<style scoped>
button { padding: 0; color: var(--pam-link); border: 0; background: transparent; text-decoration: underline; }
</style>
