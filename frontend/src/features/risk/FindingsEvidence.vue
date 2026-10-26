<script setup lang="ts">
import type { Finding } from '../read/contracts'
import type { Json } from '../read/decode'
import { explain, label } from '../read/format'
defineProps<{ rows: readonly Pick<Finding, 'definition' | 'target' | 'input_dates' | 'provenance' | 'input_hash'>[] }>()
function tolerance(value: Json, side: 'lower_tolerance' | 'upper_tolerance', unit: string) {
  return explain(value !== null && typeof value === 'object' && !Array.isArray(value) ? value[side] ?? null : null, unit)
}
</script>
<template><details><summary>输入证据、参数与可追溯标识</summary><article v-for="(row, index) in rows" :key="`${row.definition.rule_id}:${row.definition.scope}:${index}`">
  <h3>{{ row.definition.rule_id }} · {{ label(row.definition.module) }} / {{ label(row.definition.scope) }}</h3>
  <p>下方容忍带：{{ tolerance(row.target, 'lower_tolerance', row.definition.unit) }}；上方容忍带：{{ tolerance(row.target, 'upper_tolerance', row.definition.unit) }}</p>
  <dl class="fact-list"><dt>规则版本 / 输入摘要</dt><dd>{{ row.definition.rule_version }} / {{ row.input_hash }}</dd><dt>输入业务日期</dt><dd><span v-for="(input, dateIndex) in row.input_dates" :key="dateIndex">{{ input.kind }}：{{ input.as_of_date }} · {{ input.reference.entity_type }} / {{ input.reference.id }}<br></span><span v-if="!row.input_dates.length">未提供</span></dd>
    <dt>输入证据</dt><dd><span v-for="(ref, refIndex) in row.provenance" :key="refIndex">{{ ref.entity_type }} / {{ ref.id }} · 版本 {{ ref.version ?? '未提供' }}<br></span><span v-if="!row.provenance.length">未提供</span></dd></dl>
</article><p v-if="!rows.length">暂无规则输入证据。</p></details></template>
