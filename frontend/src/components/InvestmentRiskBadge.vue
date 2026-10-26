<script setup lang="ts">
import { computed } from 'vue'
import type { InvestmentRiskStatus, EvaluationCoverage } from '../api/types'
const props = defineProps<{ status: InvestmentRiskStatus; coverage?: EvaluationCoverage; reason?: string }>()
const labels: Record<InvestmentRiskStatus, string> = {
  GREEN: '区间内', YELLOW: '需关注', RED: '需人工检查', NOT_EVALUATED: '无法可靠评估',
}
const label = computed(() => labels[props.status] ?? '状态不可用')
</script>

<template>
  <div class="investment-risk">
    <span role="status" class="status-badge" :data-state="status" :aria-label="`投资风险：${label}`">投资风险 · {{ label }}</span>
    <p v-if="reason" class="status-explanation">{{ reason }}</p>
    <div v-if="coverage" class="coverage">
      <p>可评估规则 {{ coverage.evaluable }} / {{ coverage.applicable }} · {{ coverage.complete ? '全部可评估' : '部分覆盖' }}</p>
      <ul v-if="coverage.unknown_rules.length" aria-label="未知规则">
        <li v-for="rule in coverage.unknown_rules" :key="rule.rule_id">{{ rule.critical ? '关键规则' : '规则' }} {{ rule.label ?? rule.rule_id }}：{{ rule.reason }}</li>
      </ul>
    </div>
  </div>
</template>
