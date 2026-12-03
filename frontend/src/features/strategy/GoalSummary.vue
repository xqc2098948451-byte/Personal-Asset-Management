<script setup lang="ts">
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
    <dl><div><dt>当前净资产</dt><dd>{{ net == null ? '待核验' : fixedDecimal(net,2) + ' 元' }}</dd></div>
      <div><dt>距目标</dt><dd>{{ totals ? totals.gap + ' 元' : '待核验' }}</dd></div>
      <div><dt>月均计划投入</dt><dd>{{ contribution }}</dd></div></dl>
    <p v-if="totals">完成度 <strong>{{ totals.percentage }}%</strong></p>
    <progress v-if="totals" max="100" :value="totals.percentage" aria-label="净资产目标完成度" />
    <p v-if="error" role="status">{{ error }} <button type="button" @click="$emit('retry')">重试读取</button></p>
    <p v-else-if="!enabled">目标已关闭</p><p v-else-if="!totals">等待同策略净资产及有效目标。</p>
  </section>
</template>
<style scoped>
.goal-summary { border:1px solid var(--pam-glass-border);border-radius:5px;padding:11px 14px;background:var(--pam-glass-inset); }
h3 { margin:0;font-size:14px; }.goal-summary dl { margin:8px 0; }.goal-summary dl>div { display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid var(--pam-border); }
dd { margin:0; }.goal-summary p { margin:7px 0;color:var(--pam-muted);font-size:12px; }progress { width:100%;height:6px;accent-color:#697d70; }
</style>
