<script setup lang="ts">
import type { Dca, Holding } from './assets'
import { amount, label } from './format'
import { holdingFundName } from '../equity/fund-names'
defineProps<{ rows: readonly Dca[]; holdings: readonly Holding[]; editable?: boolean }>()
defineEmits<{ edit: [id: string] }>()
</script>
<template><p class="read-note">当前定投计划不代表实际成交；计划与战略目标分别记录。</p>
  <p v-if="!rows.length" class="read-empty">暂无当前定投计划。</p>
  <div v-else class="table-scroll" tabindex="0" aria-label="当前定投计划"><table class="dca-table"><thead><tr><th>基金</th><th class="numeric dca-amount-column">计划金额</th><th class="dca-frequency-column">频率</th><th>计划状态</th><th>生效日期</th><th v-if="editable">操作</th></tr></thead><tbody>
    <tr v-for="row in rows" :key="row.plan_id"><th scope="row">{{ row.fund_code ?? holdings.find(holding => holding.holding_id === row.holding_id)?.asset_code ?? row.plan_id }}<small>{{ holdingFundName(row.fund_code ?? holdings.find(holding => holding.holding_id === row.holding_id)?.asset_code) }}</small></th>
      <td class="numeric dca-amount-column">{{ amount(row.amount, row.unit) }}</td><td class="dca-frequency-column">{{ label(row.frequency_kind) }}</td><td>{{ row.active ? '计划启用' : '计划停用' }}</td><td>{{ row.effective_date }}</td>
      <td v-if="editable"><button type="button" @click="$emit('edit', row.holding_id ?? row.plan_id)">修改</button></td></tr>
  </tbody></table></div>
</template>
