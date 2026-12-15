<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import GoalMilestones from '../../components/GoalMilestones.vue'
import { computed } from 'vue'
import { fixedDecimal } from '../read/format'
import { showMinor } from '../finance/contracts'
import type { Value } from './fields'

const props = defineProps<{ net: string | null; error: string; target?: Value; enabled: boolean; contribution: string }>()
defineEmits<{ retry: [] }>()
const totals = computed(() => {
  if (!props.enabled || props.net == null || typeof props.target !== 'string' || !/^\d+(?:\.\d{1,2})?$/.test(props.target)) return null
  const scale = Math.max(2, props.net.split('.')[1]?.length ?? 0)
  const scaled = (value: string) => { const [whole, fraction = ''] = value.split('.'); return BigInt(whole! + fraction.padEnd(scale,'0')) }
  const value = scaled(props.net), target = scaled(props.target)
  if (target <= 0n) return null
  const round = (n: bigint, d: bigint) => n < 0n ? -((-n + d / 2n) / d) : (n + d / 2n) / d
  return { gap: showMinor(round(target - value, 10n ** BigInt(scale - 2))), percentage: showMinor(round(10000n * value, target)) }
})
</script>
<template>
  <section class="goal-summary" aria-label="目标计划摘要"><h3>净资产目标进度</h3>
    <dl><div><dt>当前净资产</dt><dd>{{ net == null ? '待核验' : maskMoney(fixedDecimal(net,2)) + ' 元' }}</dd></div>
      <div><dt>距目标</dt><dd>{{ totals ? maskMoney(totals.gap) + ' 元' : '待核验' }}</dd></div>
      <div><dt>月均计划投入</dt><dd>{{ maskMoney(contribution) }}</dd></div></dl>
    <p v-if="totals">完成度 <strong>{{ totals.percentage }}%</strong></p>
    <progress v-if="totals" max="100" :value="totals.percentage" aria-label="净资产目标完成度" />
    <GoalMilestones v-if="totals" />
    <p v-if="error" role="status">{{ error }} <button type="button" @click="$emit('retry')">重试读取</button></p>
    <p v-else-if="!enabled">目标已关闭</p><p v-else-if="!totals">等待同策略净资产及有效目标。</p>
  </section>
</template>
<style scoped>
.goal-summary { min-width: 0; padding: 12px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-radius); background: var(--pam-glass-inset); box-shadow: var(--pam-glass-rim); }
h3 { margin: 0; color: var(--pam-ink); font-size: 15px; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 120px), 1fr)); gap: 6px; margin: 9px 0; }
dl > div { min-width: 0; padding: 7px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-glass); }
dt, p { color: var(--pam-muted); font-size: 12px; }
dd { margin: 3px 0 0; color: var(--pam-ink); font-weight: 650; overflow-wrap: anywhere; }
p { margin: 8px 0; }
progress { display: block; width: 100%; height: 8px; accent-color: var(--pam-accent); }
button { border-radius: var(--pam-pill-radius); }
@media (max-width: 650px) {
  dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  dl > div:first-child { grid-column: 1 / -1; }
}
</style>
