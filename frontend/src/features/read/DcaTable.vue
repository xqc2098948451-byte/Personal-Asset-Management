<script setup lang="ts">
import type { Dca, Holding } from './assets'
import { amount, label } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import GoldNameSource from '../gold/GoldNameSource.vue'
import { quotePurchase } from '../manual/purchase'
const props = defineProps<{ rows: readonly Dca[]; holdings: readonly Holding[]; editable?: boolean }>()
const goldIdentity = useGoldIdentity()
defineEmits<{ edit: [id: string] }>()
function code(row: Dca) { return row.fund_code ?? props.holdings.find(holding => holding.holding_id === row.holding_id)?.asset_code }
function channel(row: Dca): string {
  return !row.purchase_terms ? '渠道与申购费未知' : row.purchase_terms.channel === 'MANAGER_OWN_DIRECT'
    ? '基金公司官方直销' : `${row.purchase_terms.channel_name} · ${row.purchase_terms.discount} 折`
}
function fee(row: Dca): string {
  const quote = quotePurchase(row.amount, row.purchase_terms)
  return 'fee' in quote ? `申购费 ${quote.fee} 元 · 净额 ${quote.net} 元` : '申购费与净额待核实'
}
</script>
<template><p class="read-note">当前定投计划不代表实际成交；计划与战略目标分别记录。</p>
  <p v-if="!rows.length" class="read-empty">暂无当前定投计划。</p>
  <div v-else class="table-scroll" tabindex="0" aria-label="当前定投计划"><table class="dca-table"><thead><tr><th>基金</th><th class="numeric dca-amount-column">计划金额</th><th class="dca-frequency-column">频率</th><th>计划状态</th><th>生效日期</th><th v-if="editable">操作</th></tr></thead><tbody>
    <tr v-for="row in rows" :key="row.plan_id"><th scope="row">{{ code(row) ?? row.plan_id }}<small>{{ goldIdentity(code(row))?.name ?? holdingFundName(code(row)) }}</small><small v-if="goldIdentity(code(row))">{{ goldIdentity(code(row))?.category }}</small><GoldNameSource :code="code(row)" /><small>{{ channel(row) }}</small></th>
      <td class="numeric dca-amount-column">{{ amount(row.amount, row.unit) }}<small>{{ fee(row) }}</small></td><td class="dca-frequency-column">{{ label(row.frequency_kind) }}</td><td>{{ row.active ? '计划启用' : '计划停用' }}</td><td>{{ row.effective_date }}</td>
      <td v-if="editable"><button type="button" @click="$emit('edit', row.holding_id ?? row.plan_id)">修改</button></td></tr>
  </tbody></table></div>
</template>
<style scoped>.dca-table small{display:block;color:var(--pam-muted);font-size:11px;font-weight:400;line-height:1.6}.dca-amount-column small{white-space:normal}</style>
