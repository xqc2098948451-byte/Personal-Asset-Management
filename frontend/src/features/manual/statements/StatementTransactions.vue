<script setup lang="ts">
import { computed, ref } from 'vue'
import type { StatementData } from './contracts'
import { confirmations, fields, statuses, txValue, types } from './format'

const props = defineProps<{ data: StatementData; names: Map<string, string> }>()
const filters = { all: '全部', review: '仅待核对与差异', matched: '仅已匹配' }
const filter = ref<keyof typeof filters>('all')
const hideMoneyMarket = ref(true)
const hideCustody = ref(false)
const custodyCount = computed(() => props.data.tx_diffs.filter(row => row.statement?.tx_type.startsWith('CUSTODY_TRANSFER_')).length)
const rows = computed(() => props.data.tx_diffs.filter(row => {
  if (filter.value === 'matched' && row.status !== 'MATCHED' || filter.value === 'review' && row.status === 'MATCHED') return false
  if (hideCustody.value && row.statement?.tx_type.startsWith('CUSTODY_TRANSFER_')) return false
  // Match the parser's normalized names. PAM-only deductions are not part of the statement count.
  return !hideMoneyMarket.value || !row.statement || !props.names.get(row.fund_key)?.includes('货币')
}))
</script>

<template>
  <section aria-label="交易流水核对">
    <h3>交易流水核对 <small>显示 {{ rows.length }} / {{ data.tx_diffs.length }} 笔</small></h3>
    <div role="group" aria-label="流水筛选">
      <button v-for="(name, key) in filters" :key="key" type="button" :aria-pressed="filter === key"
        @click="filter = key">{{ name }}</button>
    </div>
    <div class="folds">
      <label><input v-model="hideMoneyMarket" type="checkbox">折叠货币基金流水（共 {{ data.summary.money_market_count }} 笔）</label>
      <label v-if="custodyCount"><input v-model="hideCustody" type="checkbox">折叠转托管流水（共 {{ custodyCount }} 笔）</label>
    </div>
    <p v-if="!rows.length">当前筛选下没有流水。</p>
    <article v-for="(row, index) in rows" :key="index">
      <div class="line">
        <strong>{{ names.get(row.fund_key) ?? row.fund_key }} · {{ row.statement ? types[row.statement.tx_type] : '系统扣款' }}</strong>
        <span class="badge" :data-status="row.status">{{ statuses[row.status] }}</span>
      </div>
      <p v-if="row.statement">
        {{ data.agency_labels[row.statement.sales_agency] ?? '渠道未知' }} · {{ confirmations[row.statement.confirm_status] }}
        <span v-if="row.statement.pairing_status === 'PAIRED'"> · 已配对 #{{ row.statement.pair_id }}，不计外部现金流</span>
        <span v-else-if="row.statement.pairing_status"> · 待配对</span>
      </p>
      <p v-if="row.pam">系统扣款日 {{ row.pam.deduction_date }} · {{ confirmations[row.pam.status] }}</p>
      <table aria-label="交易字段对比">
        <thead><tr><th>核对项</th><th>官方账单</th><th>系统记录</th></tr></thead>
        <tbody>
          <tr v-for="(name, key) in fields" :key="key" :class="{ changed: row.differences.includes(key) }">
            <th scope="row">{{ name }}<small v-if="row.differences.includes(key)"> · 差异</small>
              <small v-else-if="row.unavailable.includes(key)"> · 缺资料</small></th>
            <td>{{ txValue(row, key, 'statement') }}</td><td>{{ txValue(row, key, 'pam') }}</td>
          </tr>
        </tbody>
      </table>
    </article>
  </section>
</template>

<style scoped>
[role=group], .folds { display: flex; flex-wrap: wrap; gap: 6px; }
button { border-radius: var(--pam-pill-radius); padding: 7px 10px; font-size: 13px; }
button[aria-pressed=true] { background: var(--pam-accent); border-color: var(--pam-accent); color: var(--pam-on-accent); }
.folds { margin-block: 8px; }
label { display: flex; align-items: center; gap: 4px; cursor: pointer; min-height: 34px; }
.changed > * { color: var(--pam-danger); background: var(--pam-danger-soft); font-weight: 650; }
</style>
