<script setup lang="ts">
import { computed } from 'vue'
import InvestmentRiskBadge from '../../components/InvestmentRiskBadge.vue'
import DataStatusBadge from '../../components/DataStatusBadge.vue'
import type { Summary } from './contracts'
import { label, reason } from './format'
const props = defineProps<{ summary: Pick<Summary, 'investment_risk_status' | 'data_status' | 'evaluation_coverage' | 'unknown_rules' | 'worst_known_risk'>; date: string }>()
const coverage = computed(() => ({ complete: props.summary.evaluation_coverage.complete,
  evaluable: props.summary.evaluation_coverage.evaluable_applicable_rules, applicable: props.summary.evaluation_coverage.applicable_rules,
  unknown_rules: props.summary.unknown_rules.map(row => ({ rule_id: row.definition.rule_id, label: `${label(row.definition.module)} · ${label(row.definition.scope)}`, reason: reason(row.reason), critical: row.definition.critical })) }))
</script>
<template><div class="dual-status">
  <div><InvestmentRiskBadge :status="summary.investment_risk_status" :coverage="coverage" />
    <p class="read-note">已知最严重风险：{{ label(summary.worst_known_risk) }}。未知规则单独保留。</p></div>
  <div><DataStatusBadge :status="summary.data_status" :as-of-date="date" /><p class="read-note">投资风险与数据状态分别评估。</p></div>
</div></template>
