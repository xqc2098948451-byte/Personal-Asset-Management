<script setup lang="ts">
import { computed } from 'vue'
import NavReading from './NavReading.vue'
import PurchaseStatusCell from './PurchaseStatusCell.vue'

type Sort = 'ASC' | 'DESC' | 'DEFAULT' | 'ABS'
type Column = 'fee' | 'comparison'
type Row = {
  code: string
  name: string
  navValue?: string | null
  navDate?: string | null
  nameDetails?: string[]
  manager: string
  fee: string
  feeDetail?: string
  comparison: string
  comparisonTone?: string
  comparisonDetails?: (string | undefined)[]
  purchase: InstanceType<typeof PurchaseStatusCell>['$props']
}

const props = defineProps<{
  variant: 'us' | 'dividend' | 'gold'
  rows: Row[]
  feeSort: Sort
  comparisonSort: Sort
  comparisonLabel: string
  comparisonUnit?: string
  emptyText: string
  pagination?: { label: string; offset: number; pageSize: number; total: number }
}>()
const emit = defineEmits<{ sort: [column: Column]; page: [offset: number] }>()

const labels = { us: '基金池份额', dividend: 'A股红利指数场外份额', gold: '黄金基金池明细' }
const gold = computed(() => props.variant === 'gold')
const us = computed(() => props.variant === 'us')
const widths = computed(() => us.value ? [30, 18, 17, 17, 18] : [28, 17, 17, 17, 21])
const sortColumns = computed(() => [
  { key: 'fee' as const, label: '综合费率（年化）', sortLabel: '综合费率', order: props.feeSort,
    className: gold.value ? undefined : 'pool-fee-column', unit: undefined },
  { key: 'comparison' as const, label: props.comparisonLabel, sortLabel: props.comparisonLabel, order: props.comparisonSort,
    className: us.value ? 'pool-return-column' : undefined, unit: props.comparisonUnit ?? '百分点' },
])
const ariaSort = { ASC: 'ascending', DESC: 'descending', DEFAULT: 'none', ABS: 'other' } as const
const arrows = { ASC: '↑', DESC: '↓', DEFAULT: '↕', ABS: '↕' }
</script>

<template>
  <div v-if="rows.length || gold" class="table-scroll" tabindex="0" :aria-label="labels[variant]">
    <table :class="[gold ? 'gold-pool-table' : 'pool-table unified-pool-table', { 'pool-with-purchase': !us }]">
      <colgroup><col v-for="(width, index) in widths" :key="index" :style="{ width: width + '%' }"></colgroup>
      <thead>
        <tr>
          <th>{{ gold ? '基金名称 / 代码' : '基金代码 / 基金名称' }}</th>
          <th :class="{ 'gold-manager': gold }">管理公司</th>
          <th v-for="column in sortColumns" :key="column.key" class="numeric" :class="column.className" :aria-sort="ariaSort[column.order]">
            <button v-if="gold" type="button" @click="emit('sort', column.key)">{{ column.label }} ↕</button>
            <button v-else type="button" class="pool-fee-sort" :aria-label="`按${column.sortLabel}${column.order === 'ASC' ? '降序' : '升序'}排序`"
              @click="emit('sort', column.key)">{{ column.label }}<span aria-hidden="true">{{ arrows[column.order] }}</span></button>
            <small v-if="column.unit">{{ column.unit }}</small>
          </th>
          <th class="purchase-column">当前申购状态 / 限额</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.code">
          <th scope="row">{{ row.name }}<small>{{ row.code }}</small>
            <small v-if="row.navValue != null"><NavReading show-label :value="row.navValue" :date="row.navDate" /></small>
            <small v-for="(detail, index) in row.nameDetails" :key="index">{{ detail }}</small>
          </th>
          <td :class="{ 'gold-manager': gold }">{{ row.manager }}</td>
          <td class="numeric" :class="{ 'pool-fee-column': us }">{{ row.fee }}<small v-if="row.feeDetail !== undefined">{{ row.feeDetail }}</small></td>
          <td class="numeric" :class="[row.comparisonTone, { 'pool-return-column': us }]">{{ row.comparison }}<template
            v-for="(detail, index) in row.comparisonDetails" :key="index"><small v-if="detail">{{ detail }}</small></template>
          </td>
          <PurchaseStatusCell v-bind="row.purchase" />
        </tr>
        <tr v-if="!rows.length"><td colspan="5">{{ emptyText }}</td></tr>
      </tbody>
    </table>
  </div>
  <p v-else class="read-empty">{{ emptyText }}</p>
  <slot name="pagination">
    <div v-if="pagination?.total" class="read-actions" :aria-label="pagination.label">
      <button type="button" :disabled="pagination.offset === 0" @click="emit('page', pagination.offset - pagination.pageSize)">上一页</button>
      <span>第 {{ Math.floor(pagination.offset / pagination.pageSize) + 1 }} 页 · 共 {{ pagination.total }} 份额</span>
      <button type="button" :disabled="pagination.offset + pagination.pageSize >= pagination.total"
        @click="emit('page', pagination.offset + pagination.pageSize)">下一页</button>
    </div>
  </slot>
</template>

<style scoped>
.unified-fund-pool .unified-pool-table, .gold-pool-table { width: 100%; table-layout: fixed; }
.unified-fund-pool .unified-pool-table { min-width: 780px; }
.gold-pool-table { min-width: 900px; }
.unified-fund-pool .unified-pool-table :deep(th), .unified-fund-pool .unified-pool-table :deep(td),
.gold-pool-table th, .gold-pool-table td { padding: 16px; overflow-wrap: anywhere; }
.unified-fund-pool .unified-pool-table :deep(th), .unified-fund-pool .unified-pool-table :deep(td) { vertical-align: middle; }
.gold-pool-table th, .gold-pool-table td { vertical-align: top; }
.gold-pool-table th:first-child { width: 25%; }
.unified-fund-pool .unified-pool-table :deep(small), .gold-pool-table small {
  display: block; font-size: .8rem; font-weight: 400; color: var(--pam-muted); margin-top: 5px;
}
.gold-pool-table small { margin-bottom: 5px; }
.gold-pool-table .numeric small { white-space: normal; overflow-wrap: anywhere; }
.unified-fund-pool .unified-pool-table .numeric, .gold-pool-table .numeric { text-align: right; font-variant-numeric: tabular-nums; }
.unified-fund-pool .unified-pool-table .positive, .gold-pool-table .positive { color: var(--pam-success); }
.unified-fund-pool .unified-pool-table .negative, .gold-pool-table .negative { color: var(--pam-danger); }
.unified-fund-pool .unified-pool-table :deep(.purchase-column) { padding-left: 28px; }
.unified-fund-pool .pool-fee-sort {
  display: inline-flex; align-items: center; gap: 7px; max-width: 100%; padding: 0; border: 0;
  background: transparent; color: inherit; font: inherit; text-align: inherit; cursor: pointer;
}
.unified-fund-pool .pool-fee-sort:hover { color: var(--pam-accent); }
.gold-pool-table thead button { padding: 0; border: 0; background: none; font: inherit; color: inherit; text-align: inherit; }
.gold-pool-table th.gold-manager { white-space: nowrap; }
.gold-pool-table td.gold-manager { text-wrap: balance; }
</style>
