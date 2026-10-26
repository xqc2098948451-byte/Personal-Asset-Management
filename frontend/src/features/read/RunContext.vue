<script setup lang="ts">
import type { Envelope } from './contracts'
defineProps<{ context: Omit<Envelope<unknown>, 'data'> }>()
</script>
<template><details class="run-context"><summary>估值与策略口径 · {{ context.valuation_date }}</summary>
  <dl class="fact-list"><dt>估值批次</dt><dd>{{ context.run_id }}</dd><dt>策略版本</dt><dd>{{ context.strategy_version_id }}</dd>
    <dt>数据代次</dt><dd>{{ context.data_generation }}</dd><dt>计算时间</dt><dd>{{ context.calculated_at }}</dd>
    <dt>输入日期</dt><dd>{{ [...new Set(context.input_dates.map(item => `${item.kind}：${item.as_of_date}`))].join('；') || '未提供' }}</dd></dl>
</details></template>
