<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import { computed, ref } from 'vue'
import type { Dca, Holding } from './assets'
import { amount, label } from './format'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import { quotePurchase } from '../manual/purchase'
import { missingPurchaseEvidence } from './fund-evidence'
const props = defineProps<{ rows: readonly Dca[]; holdings: readonly Holding[]; editable?: boolean; emptyTitle?: string; purchaseGaps?: ReadonlySet<string> }>()
const goldIdentity = useGoldIdentity()
const frequency=ref('ALL'),purchaseChannel=ref('ALL')
const frequencies=[['ALL','全部'],['DAILY','每日（自然日）'],['WORKDAY','每个申购开放日'],['WEEKLY','每周'],['MONTHLY','每月']]
const channels=[['ALL','全部渠道'],['OFFICIAL_DIRECT','官方直销'],['THIRD_PARTY','第三方']]
const filteredRows=computed(()=>props.rows.filter(row=>(frequency.value==='ALL'||row.frequency_kind===frequency.value)
  &&(purchaseChannel.value==='ALL'||purchaseChannel.value==='OFFICIAL_DIRECT'&&row.purchase_terms?.channel==='MANAGER_OWN_DIRECT'
    ||purchaseChannel.value==='THIRD_PARTY'&&row.purchase_terms?.channel==='OTHER')))

defineEmits<{ edit: [id: string]; remove: [id: string] }>()
function code(row: Dca) { return row.fund_code ?? props.holdings.find(holding => holding.holding_id === row.holding_id)?.asset_code }
function fundTitle(row: Dca) {
  const shareCode = code(row), name = goldIdentity(shareCode)?.name ?? holdingFundName(shareCode)
  return name === '名称未提供' && shareCode ? shareCode : name
}
function channel(row: Dca): string {
  return !row.purchase_terms ? '渠道与申购费未知' : row.purchase_terms.channel === 'MANAGER_OWN_DIRECT'
    ? '基金公司官方直销' : `${row.purchase_terms.channel_name} · ${row.purchase_terms.discount} 折`
}
function fee(row: Dca): string {
  if (row.purchase_terms?.channel === 'OTHER' && row.purchase_terms.official_summary?.code !== code(row)) return '申购费与净额待核实'
  const quote = quotePurchase(row.amount, row.purchase_terms)
  return 'fee' in quote ? `申购费 ${maskMoney(quote.fee)} 元 · 净额 ${maskMoney(quote.net)} 元` : '申购费与净额待核实'
}
</script>
<template><div class="dca-container"><div class="entry-toolbar dca-toolbar"><h2 v-if="!rows.length && emptyTitle" class="dca-title">{{ emptyTitle }}</h2><div v-if="rows.length" class="dca-filters">
  <div class="read-actions filter-choices pam-chips" role="group" aria-label="定投频率筛选"><button class="pam-chip" v-for="[key,name] in frequencies" :key="key" type="button" :data-dca-frequency="key" :aria-pressed="frequency===key" @click="frequency=key!">{{ name }}</button></div>
  <div class="read-actions filter-choices pam-chips" role="group" aria-label="定投渠道筛选"><button class="pam-chip" v-for="[key,name] in channels" :key="key" type="button" :data-dca-channel="key" :aria-pressed="purchaseChannel===key" @click="purchaseChannel=key!">{{ name }}</button></div>
  </div><slot name="actions" /></div>
  <p v-if="!filteredRows.length" class="read-empty">暂无符合筛选的定投计划。</p>
  <div v-else class="table-scroll dca-scroll" tabindex="0" aria-label="当前定投计划">
    <table class="dca-table blotter-tbl" role="table"><thead role="rowgroup" class="dca-table-head"><tr role="row"><th role="columnheader" scope="col">基金</th><th role="columnheader" scope="col" class="dca-frequency-column">频率</th><th role="columnheader" scope="col" class="numeric dca-amount-column">每期金额</th><th role="columnheader" scope="col">状态</th><th v-if="editable" role="columnheader" scope="col" class="dca-actions-column">操作</th></tr></thead>
      <tbody role="rowgroup"><tr v-for="row in filteredRows" :key="row.plan_id" role="row">
        <th scope="row" role="rowheader">
          <strong>{{ fundTitle(row) }}</strong>
          <small>代码 {{ code(row) ?? '未提供' }} · {{ channel(row) }}</small>
          <details class="dca-row-details">
            <summary>明细</summary>
            <small>生效日期 {{ row.effective_date }}</small>
            <small>{{ fee(row) }}</small>
            <small v-if="goldIdentity(code(row))">{{ goldIdentity(code(row))?.category }}</small>
            <small v-if="row.purchase_terms?.channel === 'OTHER' && row.purchase_terms.official_summary && row.purchase_terms.official_summary.code === code(row)">
              费率依据 <a :href="row.purchase_terms.official_summary.source_url" target="_blank" rel="noopener noreferrer">{{ row.purchase_terms.official_summary.title }}</a>
              · {{ row.purchase_terms.official_summary.publication_date }}
            </small>
            <small v-if="missingPurchaseEvidence(purchaseGaps, row.holding_id)">申购状态缺少依据</small>
          </details>
        </th>
        <td role="cell" class="dca-frequency-column">{{ row.frequency_kind==='DAILY'?'每日（自然日）':row.frequency_kind==='WORKDAY'?'每个申购开放日':label(row.frequency_kind) }}</td>
        <td role="cell" class="numeric dca-amount-column">{{ amount(row.amount, row.unit, 2) }}</td>
        <td role="cell" class="dca-status-column"><span class="plan-status" :class="{active:row.active}">{{ row.active ? '启用' : '停用' }}</span></td>
        <td v-if="editable" role="cell" class="dca-actions-column"><div class="dca-row-actions">
          <button type="button" @click="$emit('edit', row.holding_id ?? row.plan_id)">修改</button>
          <button type="button" class="dca-remove" aria-label="删除计划" @click="$emit('remove', row.plan_id)">删除</button>
        </div></td>
      </tr></tbody>
    </table>
  </div>
  <p v-if="rows.length" class="read-note">定投金额为计划金额，实际成交以确认记录为准。</p>
</div></template>
<style scoped>
.dca-scroll.table-scroll table.dca-table { min-width: 440px; }
.dca-table .dca-frequency-column, .dca-table .dca-amount-column { min-width: 0; }
.dca-table small { display:block; color:var(--pam-muted); font-size:12px; font-weight:400; line-height:1.6; }
.dca-row-details { font-size: 12px; font-weight: 400; }
.dca-row-details summary { width: fit-content; margin-top: 4px; padding: 4px 10px; border-radius: var(--pam-pill-radius); background: var(--pam-accent-soft); cursor: pointer; color: var(--pam-link); }
.dca-toolbar .dca-filters, .dca-toolbar .dca-title { margin: 0 auto 0 0; }
.dca-filters { display: grid; gap: 4px; min-width: 0; font-size: 12px; }
.dca-toolbar .dca-filters .filter-choices { gap: 4px; margin: 0; }
.dca-toolbar :slotted(.add-entry) { flex: none; white-space: nowrap; }
.dca-table .dca-actions-column { text-align: right; vertical-align: middle; white-space: nowrap; }
.dca-row-actions { display: flex; justify-content: flex-end; gap: 4px; }
.dca-table .dca-row-actions button { min-height: 32px; padding: 3px 8px; border-radius: var(--pam-pill-radius); border: 1px solid var(--pam-card-border); background: var(--pam-accent-soft); color: var(--pam-link); font-size: 12px; }
.dca-table .dca-row-actions .dca-remove { background: var(--pam-danger-soft); color: var(--pam-danger); }
.dca-table .dca-amount-column { padding-inline-end: 14px; white-space: nowrap; }
.dca-table .dca-amount-column + :is(th, td) { padding-inline-start: 14px; }
.plan-status { display:inline-flex; align-items:center; gap:6px; color:var(--pam-muted); font-size:12px; white-space:nowrap; }
.plan-status::before { content:""; width:6px; height:6px; border-radius:50%; background:currentColor; }
.plan-status.active { color:var(--pam-success); }
.dca-container { container-type:inline-size; min-width:0; }
@container (max-width: 740px) {
  .dca-scroll.table-scroll { overflow: visible; }
  .read-page .dca-scroll.table-scroll .dca-table { display: block; min-width: 0; }
  .dca-table-head { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .dca-table tbody { display: grid; gap: 8px; }
  .dca-table tbody tr {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, auto) minmax(0, auto);
    align-items: baseline;
    gap: 4px 8px;
    padding: 9px 11px;
    border: 1px solid var(--pam-border-soft);
    border-radius: var(--pam-control-radius);
    background: var(--pam-glass-inset);
    box-shadow: var(--pam-glass-rim);
  }
  .read-page .dca-table tbody tr > * { padding: 0; border: 0; white-space: normal; }
  .dca-table tbody th { grid-column: span 2; font-size: 12.5px; }
  .dca-table .dca-amount-column { grid-area: 1 / 3; align-self: start; font-weight: 650; }
  .dca-table .dca-frequency-column { font-size: 12px; color: var(--pam-muted); }
}
</style>
