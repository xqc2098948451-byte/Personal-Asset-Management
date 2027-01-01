<script setup lang="ts">
import type { MetricDTO } from '../../api/types'
import MetricValue from '../../components/MetricValue.vue'
import { amount, explain } from './format'
import type { target } from './contracts'

type FundMetrics = {
  current_weight: MetricDTO
  target_range: ReturnType<typeof target>
  market_value: MetricDTO
  total_cost: MetricDTO
  unrealized_pl: MetricDTO
  unrealized_return: MetricDTO
  previous_day_delta: { equity?: string | null; gold?: string | null; business_date: string } | null
}

defineProps<{ module: 'equity' | 'gold'; name: string; data: FundMetrics }>()
</script>

<template>
  <section class="fund-metrics" :class="{ 'spine-card bento-card': module === 'gold' }" :aria-label="name + '持仓摘要'">
    <div class="fund-primary">
      <header class="fund-header">
        <MetricValue compact :label="name + '市值'" :metric="data.market_value" :delta="data.previous_day_delta?.[module]"
          :delta-date="data.previous_day_delta?.business_date" />
      </header>
      <MetricValue v-if="module === 'gold'" class="gold-cost" compact label="总成本" :metric="data.total_cost" />
      <div class="fund-return">
        <MetricValue compact signed label="浮动盈亏" :metric="data.unrealized_pl" />
        <MetricValue compact signed label="浮动收益率" :metric="data.unrealized_return" :decimals="2" />
      </div>
    </div>
    <div class="fund-secondary">
      <MetricValue v-if="module === 'equity'" compact label="总成本" :metric="data.total_cost" />

      <div class="fund-weight">占总盘比例
        <strong>{{ amount(data.current_weight.value, 'fraction', 2) }}</strong>
        <small>目标 {{ explain(data.target_range, 'fraction') }}</small>
      </div>
      <slot name="diagnostics" />
    </div>
  </section>
</template>
