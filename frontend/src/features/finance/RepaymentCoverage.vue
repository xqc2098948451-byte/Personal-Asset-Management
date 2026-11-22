<script setup lang="ts">
import { computed } from 'vue'
import MetricValue from '../../components/MetricValue.vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import SnapshotWarning from '../read/SnapshotWarning.vue'
import type { ReadTransport } from '../read/resource'
import { useResource } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { readEnvelope } from '../read/contracts'
import { repaymentCoverage } from './coverage'
import { showMinor } from './contracts'
const money = (value: number | string) => showMinor(value).replace(/\B(?=(\d{3})+\.)/g, ',') + ' 元'
const props=defineProps<{transport:ReadTransport}>()
const page=useResource(async()=>readEnvelope(await props.transport.request('/api/v1/finance/coverage/'),'asset-read-v1',repaymentCoverage), { key: 'finance:coverage', transport: props.transport })
useAutoRefresh(page.refresh,()=>page.busy.value)
const data=computed(()=>page.value.value?.data)
</script>
<template><section aria-label="偿债覆盖预测"><p class="read-note">按所选资金、预留后的可用现金和债券自然回款计算。</p>
 <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
 <SnapshotWarning :sources="[{ label: '偿债预测', snapshot: page.value.value?.snapshot }]" />
 <template v-if="data">
 <p v-if="data.forecast.reason==='CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED'">请先在余额校对中明确选择本月工资实际到账状态，再评估偿债覆盖。</p>
 <p v-else-if="data.forecast.reason==='DCA_CALENDAR_BUDGET_UNKNOWN'">后续月份的定投预算待确认，仅展示已有依据的还款期数。</p>
 <p v-else-if="data.forecast.state!=='READY'">偿债预测尚不能评估：请核对现金余额、固定生活费、负债、工资、定投计划与日历和债券资料；新设置须等待下一估值批次。</p>
 <p v-else-if="!data.forecast.payments.length">已明确无待偿还期数。</p>
 <div v-if="data.forecast.payments.length" class="table-scroll" tabindex="0" aria-label="负债偿还覆盖表">
   <table class="payment-table"><thead><tr><th>负债 / 到期日</th><th>应还本息</th><th>可用于偿还</th><th>同日资金缺口</th></tr></thead>
     <tbody><tr v-for="row in data.forecast.payments" :key="row.id + ':' + row.date">
       <th scope="row">{{ row.name }}<small>{{ row.date }}{{ row.overdue?'（逾期未结清）':'' }}</small></th>
       <td>{{ money(row.amount_minor) }}</td><td>{{ money(row.available_before_minor) }}</td>
       <td><span class="gap" :class="{shortfall:BigInt(row.shortfall_minor)>0n}">{{ money(row.shortfall_minor) }}</span>
         <small v-if="row.same_day_count>1">同日 {{ row.same_day_count }} 笔应还合计 {{ money(row.same_day_total_minor) }}</small></td>
     </tr></tbody>
   </table>
 </div>
 </template>
 <section class="coverage-basis" aria-labelledby="cash-coverage-basis">
   <h3 id="cash-coverage-basis">覆盖依据与净资产</h3>
   <MetricValue v-if="data" label="净资产（扣除未偿本金）" :metric="data.net_assets" />
   <p class="read-note">月初预留固定生活费和定投。同日先还后收，多笔到期款共用当日资金缺口，不分摊到单笔。合同日期未调整，到账可能顺延；预测不等于实际扣款或偿债保证。</p>
 </section>
</section></template>
<style scoped>
.read-note { margin: 7px 0 12px; font-size: 12px; color: var(--pam-muted); }
.payment-table { width: 100%; min-width: 440px; border-collapse: collapse; }
.payment-table :is(th, td) { border: 0; padding: 10px 9px; text-align: right; vertical-align: middle; }
.payment-table thead th { background: transparent; font-size: 12px; }
.payment-table :is(th, td):first-child { padding-left: 0; text-align: left; }
.payment-table :is(th, td):last-child { padding-right: 0; }
.payment-table tbody tr { border-top: 1px solid var(--pam-border); }
.payment-table tbody th { color: var(--pam-ink); }
.payment-table tbody td { font-variant-numeric: tabular-nums; }
.payment-table small { display: block; margin-top: 3px; color: var(--pam-muted); font-size: 11px; font-weight: 400; }
.gap { display: inline-flex; align-items: center; gap: 6px; color: var(--pam-muted); font-size: 12px; }
.gap::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.shortfall { color: var(--pam-warning, #856b35); }
</style>
