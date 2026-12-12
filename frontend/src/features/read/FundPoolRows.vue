<script setup lang="ts">
import LineIcon from '../../components/LineIcon.vue'
import { computed, ref } from 'vue'
import FundPoolTable from './FundPoolTable.vue'
import NavReading from './NavReading.vue'
import PurchaseStatusCell from './PurchaseStatusCell.vue'
import { useCompactAssetLayout } from './compact-asset-layout'
import './asset-bento.css'

type TableProps = InstanceType<typeof FundPoolTable>['$props']
const props = defineProps<{
  variant: 'us' | 'dividend' | 'gold'
  rows: TableProps['rows']
  feeSort: TableProps['feeSort']
  comparisonSort: TableProps['comparisonSort']
  comparisonLabel: string
  comparisonUnit?: string
  emptyText: string
  pagination?: TableProps['pagination']
}>()
const emit = defineEmits<{ sort: [column: 'fee' | 'comparison']; page: [offset: number] }>()
const frame = ref<HTMLElement|null>(null)
const compact = useCompactAssetLayout(frame, props.variant === 'gold' ? 940 : 840)
const labels = { us: '基金池份额', dividend: 'A股红利指数场外份额', gold: '黄金基金池明细' }
const sortColumns = computed(() => [
  { key: 'fee' as const, sortLabel: '综合费率', order: props.feeSort },
  { key: 'comparison' as const, sortLabel: props.comparisonLabel, order: props.comparisonSort },
])
const arrows = { ASC: '↑', DESC: '↓', DEFAULT: '↕', ABS: '↕' }
const sortState = { ASC: '升序', DESC: '降序', DEFAULT: '默认', ABS: '按绝对值' }

function sortLabel(column: (typeof sortColumns.value)[number]) {
  if (props.variant === 'gold') return `按${column.sortLabel}排序，当前${sortState[column.order]}`
  return `按${column.sortLabel}${column.order === 'ASC' ? '降序' : '升序'}排序`
}
</script>

<template>
  <div ref="frame" class="pool-container">
  <div v-if="!compact" class="bento-card pool-table-frame">
    <FundPoolTable v-bind="props" @sort="emit('sort', $event)" @page="emit('page', $event)">
      <template v-if="$slots.pagination" #pagination><slot name="pagination" /></template>
    </FundPoolTable>
  </div>
  <template v-else>
    <template v-if="rows.length">
      <div class="asset-list-toolbar" role="group" aria-label="基金池排序">
        <button v-for="column in sortColumns" :key="column.key" type="button"
          :aria-label="sortLabel(column)"
          @click="emit('sort', column.key)">{{ column.sortLabel }} <span aria-hidden="true">{{ arrows[column.order] }}</span></button>
      </div>
      <ul class="asset-card-list" role="list" :aria-label="labels[variant]">
        <li v-for="row in rows" :key="row.code" class="asset-list-card">
          <details>
            <summary class="asset-list-summary">
              <span class="category-badge" :class="variant === 'gold' ? 'tone-gold' : 'tone-equity'" aria-hidden="true">
                <LineIcon :name="variant === 'gold' ? 'gold' : 'equity'" />
              </span>
              <span class="asset-list-line">
                <strong>{{ row.name }}</strong>
                <span class="asset-list-figure" :class="row.comparisonTone">{{ row.comparison }} <small>{{ comparisonUnit ?? '百分点' }}</small></span>
              </span>
              <span class="asset-list-line"><small>{{ row.code }}</small><small>综合费率 {{ row.fee }}</small></span>
            </summary>
            <div class="asset-list-detail">
              <small>管理公司 {{ row.manager }}</small>
              <small v-if="row.navValue != null"><NavReading show-label :value="row.navValue" :date="row.navDate" /></small>
              <small v-for="(detail, index) in row.nameDetails" :key="index">{{ detail }}</small>
              <small>{{ comparisonLabel }} {{ row.comparison }}</small>
              <small v-if="row.feeDetail !== undefined">{{ row.feeDetail }}</small>
              <template v-for="(detail, index) in row.comparisonDetails" :key="index"><small v-if="detail">{{ detail }}</small></template>
              <PurchaseStatusCell v-bind="row.purchase" as="div" />
            </div>
          </details>
        </li>
      </ul>
    </template>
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
  </div>
</template>

<style scoped>
.pool-container { container-type:inline-size; min-width:0; }
@container (max-width: 940px) {
  .asset-list-toolbar { display:flex; gap:6px; flex-wrap:wrap; }
  .asset-card-list { grid-template-columns: repeat(auto-fit,minmax(min(100%,340px),1fr)); }
}
.pool-table-frame { padding: 0 10px; box-shadow: none; }
.asset-list-card .positive { color: var(--pam-success); }
.asset-list-card .negative { color: var(--pam-danger); }
.asset-list-detail > .purchase-column { margin-block-start: 7px; }
</style>
