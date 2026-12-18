<script setup lang="ts">
import { computed } from 'vue'
import { maskMoney } from '../theme/privacy'
import { showMinor } from '../finance/contracts'
import { labels, type Asset } from './allocation'
import type { ReadyPlan } from './trialPlan'

const props = defineProps<{data:ReadyPlan}>()
const steps = computed(()=>props.data.steps)
const money = (n:number|string|null) => n === null ? '—' : maskMoney(showMinor(n))
const disabled = computed(()=>steps.value.disabled_groups.map(key=>labels[key]).join('、'))
const phases = {lower:'补下限', midpoint:'补中点'}
const groups = {allocation:'大类', equity:'股票子类'}
const stages = computed(()=> {
  const rows = []
  for (const group of ['allocation','equity'] as const) {
    for (const phase of ['lower','midpoint'] as const) {
      const stage = steps.value[group][phase]
      if (!stage) continue
      const shares:Partial<Record<Asset,number|string>> = stage.shares_minor
      rows.push({name:groups[group]+' · '+phases[phase], stage,
        items:Object.entries(stage.deficits_minor).map(([key,gap])=>({
          name:labels[key as Asset],gap, share:shares[key as Asset]!,
        }))})
    }
  }
  return rows
})
</script>
<template>
  <details>
    <summary>分配步骤与约束（元）</summary>
    <h4>1 · 可用现金</h4>
    <p>现金 {{ money(steps.cash_total_minor) }} − 底线占用 {{ money(steps.floor_cash_minor) }} − 第一层缺口 {{ money(steps.tier1_gap_minor) }} − 战术预留 {{ money(steps.tactical_reserved_minor) }}，可用 {{ money(steps.free_cash_minor) }}（最低为零）。</p>
    <p v-if="steps.savings_split">仅分配新增流入 {{ money(data.hypothetical_inflow_minor) }}，补底线 {{ money(steps.savings_split.top_up_minor) }}，战术 {{ money(steps.savings_split.tactical_minor) }}{{ steps.tactical_paused?'（暂停）':'' }}，战略预算 {{ money(steps.savings_split.strategic_minor) }}。</p>
    <h4>2 · 分配顺序</h4>
    <p>停用组 · {{ disabled || '无' }}</p>
    <div class="stages">
      <div v-for="row in stages" :key="row.name">
        <strong>{{ row.name }}</strong>
        <p>总缺口 {{ money(row.stage.demand_minor) }} · 预算 {{ money(row.stage.budget_minor) }}</p>
        <p v-for="item in row.items" :key="item.name">{{ item.name }} · 缺口 {{ money(item.gap) }} / 分得 {{ money(item.share) }}</p>
      </div>
    </div>
    <h4>3 · QDII 限额与美股上限</h4>
    <p v-if="!steps.constraints_fresh">约束数据非最新，限额需复核。</p>
    <p v-for="(n,key) in steps.qdii_remaining_minor" :key="key">{{ labels[key] }} · 剩余额度 {{ money(n) }} · Q1 {{ money(data.plan.q1_minor[key]) }}</p>
    <p v-for="item in steps.limit_conflicts" :key="item.codes.join()">限额归属冲突 · {{ item.codes.join('、') }}（{{ item.buckets.join('、') }}）</p>
    <p>美股 75% 上限空间 {{ money(steps.equity.us_cap_room_minor) }}</p>
    <template v-if="steps.equity.before_cap_minor">
      <p v-for="(n,key) in steps.equity.before_cap_minor" :key="key">{{ labels[key] }} · 限制前 {{ money(n) }} → 限制后 {{ money(data.plan.equity_minor[key]) }}</p>
    </template>
    <h4>4 · 预算核对</h4>
    <p>可执行 E {{ money(data.executable_minor) }} + Q1 暂存 {{ maskMoney(showMinor(BigInt(data.plan.q1_minor.sp500)+BigInt(data.plan.q1_minor.nasdaq100))) }} + 未分配 {{ money(data.plan.unallocated_minor) }} = {{ money(steps.budget_minor) }}。仅可执行部分可填入试算。</p>
  </details>
</template>
<style scoped>
summary { cursor:pointer; color:var(--pam-link); }
h4 { margin:14px 0 6px; }
p { color:var(--pam-muted); font-size:13px; line-height:1.6; margin:4px 0; }
.stages { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr)); gap:8px; }
.stages div { padding:10px; border-radius:var(--pam-control-radius); background:var(--pam-glass-inset); }
</style>
