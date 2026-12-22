<script setup lang="ts">
import LineIcon from '../../components/LineIcon.vue'
import { computed, inject, nextTick, ref, shallowRef, watch } from 'vue'
import FundPoolTable from './FundPoolTable.vue'
import NavReading from './NavReading.vue'
import PurchaseStatusCell from './PurchaseStatusCell.vue'
import { useCompactAssetLayout } from './compact-asset-layout'
import './asset-bento.css'

type TableProps = InstanceType<typeof FundPoolTable>['$props']
type PoolRow = TableProps['rows'][number] & { navReason?: string }
const props = defineProps<{
  variant: 'us' | 'dividend' | 'gold'
  rows: PoolRow[]
  feeSort: TableProps['feeSort']
  comparisonSort: TableProps['comparisonSort']
  absoluteDirection?: 'ASC' | 'DESC'
  comparisonLabel: string
  comparisonUnit?: string
  emptyText: string
  pagination?: TableProps['pagination']
}>()
const emit = defineEmits<{ sort: [column: 'fee' | 'comparison']; page: [offset: number] }>()
const frame = ref<HTMLElement|null>(null)
const compact = useCompactAssetLayout(frame, props.variant === 'gold' ? 940 : 840)
const labels = { us: '基金池份额', dividend: 'A股红利指数场外份额', gold: '黄金基金池明细' }
const resetPool = inject<(() => void) | null>('resetFundPool', null)
const query = ref('')
const column = computed(() => props.feeSort !== 'DEFAULT' ? 'fee' : props.comparisonSort !== 'DEFAULT' ? 'comparison' : '')
const direction = computed(() => column.value === 'fee' ? props.feeSort : props.comparisonSort)
function selectColumn(event: Event) {
  const next = (event.target as HTMLSelectElement).value
  if (next === 'fee' || next === 'comparison') emit('sort', next)
}
const localRows = shallowRef<PoolRow[]>([])
const localOffset = ref(0)
const searching = computed(() => !!query.value.trim())
let collecting = false
// Equity parents expose in-memory pages only. Read their sorted pages once per
// filter change, without issuing another market request or re-sorting rounded values.
async function collectPages() {
  if (collecting || !searching.value) return
  collecting = true
  try {
    const page = props.pagination
    const all: PoolRow[] = []
    if (page && page.total > page.pageSize) {
      for (let offset = 0; offset < page.total; offset += page.pageSize) {
        emit('page', offset)
        await nextTick()
        if (!searching.value || props.pagination?.offset !== offset) break
        all.push(...props.rows)
      }
      emit('page', 0)
      await nextTick()
    } else all.push(...props.rows)
    localRows.value = all
    localOffset.value = 0
  } finally { collecting = false }
}
watch([searching, () => props.rows], collectPages, { flush: 'post' })
watch(query, () => { localOffset.value = 0 })
const matches = computed(() => localRows.value.filter(row => [row.name, row.code, row.manager]
  .some(value => value.toLowerCase().includes(query.value.trim().toLowerCase()))))
const pagination = computed(() => searching.value && props.pagination
  ? { ...props.pagination, offset: localOffset.value, total: matches.value.length } : props.pagination)
const visibleRows = computed(() => !searching.value ? props.rows : matches.value.slice(localOffset.value,
  localOffset.value + (pagination.value?.pageSize ?? matches.value.length)))
const renderedRows = computed(() => visibleRows.value.map(row => row.navValue == null && row.navReason
  ? { ...row, nameDetails: [`最新净值 ${row.navReason}`, ...(row.nameDetails ?? [])] } : row))
function goTo(offset: number) {
  if (searching.value) localOffset.value = offset
  else emit('page', offset)
}
const comparisonTitle = computed(() => props.comparisonSort === 'ABS'
  ? props.comparisonLabel + (props.absoluteDirection === 'DESC' ? '（绝对值降序）' : '（绝对值升序）')
  : props.comparisonLabel)
const sortColumns = computed(() => [
  { key: 'fee' as const, sortLabel: '综合费率', order: props.feeSort },
  { key: 'comparison' as const, sortLabel: comparisonTitle.value, order: props.comparisonSort },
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
  <div v-if="variant !== 'gold'" class="read-actions pool-options">
    <input v-model="query" type="search" aria-label="搜索基金" placeholder="名称、代码或管理公司" />
    <button v-if="query" type="button" @click="query = ''">清除搜索</button>
    <label>排序字段 <select :value="column" @change="selectColumn">
      <option value="" disabled>默认顺序</option>
      <option value="fee">综合费率</option><option value="comparison">{{ comparisonLabel }}（带符号）</option>
    </select></label>
    <button type="button" :disabled="!column" aria-label="切换排序方向" @click="column && emit('sort', column)">{{ direction === 'DESC' ? '降序 ↓' : direction === 'ASC' ? '升序 ↑' : '排序方向' }}</button>
    <button v-if="resetPool" type="button" @click="resetPool">重置全部筛选与排序</button>
  </div>
  <div v-if="!compact" class="bento-card pool-table-frame">
    <FundPoolTable :variant="props.variant" :rows="renderedRows" :fee-sort="props.feeSort" :comparison-sort="props.comparisonSort" :comparison-label="comparisonTitle" :comparison-unit="props.comparisonUnit" :empty-text="props.emptyText" :pagination="pagination" @sort="emit('sort', $event)" @page="goTo">
      <template v-if="$slots.pagination" #pagination><slot name="pagination" /></template>
    </FundPoolTable>
  </div>
  <template v-else>
    <template v-if="renderedRows.length">
      <div class="asset-list-toolbar" role="group" aria-label="基金池排序">
        <button v-for="column in sortColumns" :key="column.key" type="button"
          :aria-label="sortLabel(column)"
          @click="emit('sort', column.key)">{{ column.sortLabel }} <span aria-hidden="true">{{ arrows[column.order] }}</span></button>
      </div>
      <ul class="asset-card-list" role="list" :aria-label="labels[variant]">
        <li v-for="row in renderedRows" :key="row.code" class="asset-list-card">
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
        <button type="button" :disabled="pagination.offset === 0" @click="goTo(pagination.offset - pagination.pageSize)">上一页</button>
        <span>第 {{ Math.floor(pagination.offset / pagination.pageSize) + 1 }} 页 · 共 {{ pagination.total }} 份额</span>
        <button type="button" :disabled="pagination.offset + pagination.pageSize >= pagination.total"
          @click="goTo(pagination.offset + pagination.pageSize)">下一页</button>
      </div>
    </slot>
  </template>
  </div>
</template>

<style scoped>
.pool-options { margin-block: 10px; flex-wrap: wrap; }
.pool-options :is(input,select) { max-width:100%; }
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
