<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { fixedDecimal } from '../read/format'
import { decodeGoldPool, goldReason, selectRows } from './pool'
import type { GoldPool, Sort } from './pool'
const props = defineProps<{ transport?: ReadTransport }>()
const emit = defineEmits<{ metadata: [pool: GoldPool | null] }>()
const kind = ref<'quarter' | 'annual'>('quarter'), group = ref('all'), share = ref('all'), search = ref('')
const sort = ref<Sort>('report'), direction = ref<1 | -1>(1), page = ref(1), expanded = ref<string | null>(null)
const reportMode = ref<'absolute' | 'signed'>('absolute')
const orderChoices = [
  { key: 'report-absolute-asc', label: '报告基准偏差 · 绝对值升序', sort: 'report', mode: 'absolute', direction: 1 },
  { key: 'report-absolute-desc', label: '报告基准偏差 · 绝对值降序', sort: 'report', mode: 'absolute', direction: -1 },
  { key: 'report-signed-asc', label: '报告基准偏差 · 带符号数值升序', sort: 'report', mode: 'signed', direction: 1 },
  { key: 'report-signed-desc', label: '报告基准偏差 · 带符号数值降序', sort: 'report', mode: 'signed', direction: -1 },
  { key: 'common-signed-asc', label: 'Au99.99相对收益 · 带符号数值升序', sort: 'common', mode: 'signed', direction: 1 },
  { key: 'common-signed-desc', label: 'Au99.99相对收益 · 带符号数值降序', sort: 'common', mode: 'signed', direction: -1 },
  { key: 'fee-signed-asc', label: '综合费率 · 数值升序', sort: 'fee', mode: 'signed', direction: 1 },
  { key: 'fee-signed-desc', label: '综合费率 · 数值降序', sort: 'fee', mode: 'signed', direction: -1 },
] as const
const selectedOrder = computed({
  get: () => `${sort.value}-${sort.value === 'report' ? reportMode.value : 'signed'}-${direction.value === 1 ? 'asc' : 'desc'}`,
  set: (key: string) => {
    const choice = orderChoices.find(row => row.key === key)
    if (!choice) return
    sort.value = choice.sort; direction.value = choice.direction
    if (choice.sort === 'report') reportMode.value = choice.mode
  },
})
const resource = useResource(async () => {
  const requested = kind.value
  const pool = decodeGoldPool(await (props.transport ?? api).request(`/api/v1/gold/fund-pool/?kind=${requested}`))
  if (pool.selected_kind !== requested) throw new Error('Wrong gold report kind')
  return pool
}, { key: () => `gold:pool:${kind.value}`, transport: props.transport ?? api })
const data = computed(() => resource.value.value)
const current = computed(() => data.value?.selected_kind === kind.value ? data.value : null)
watch(data, value => emit('metadata', value), { immediate: true })
watch(kind, () => { expanded.value = null })
watch([kind, group, share, search, sort, direction, reportMode], () => { page.value = 1 })
const filtered = computed(() => selectRows(current.value?.rows ?? [], { group: group.value, share: share.value, search: search.value, sort: sort.value, direction: direction.value, reportMode: reportMode.value }))
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 10)))
watch(pages, count => { page.value = Math.min(page.value, count) })
const visible = computed(() => filtered.value.slice((page.value - 1) * 10, page.value * 10))
const selected = computed(() => current.value?.periods[kind.value])
function periodLabel(which: 'quarter' | 'annual') {
  const p = data.value?.periods[which]
  const label = p?.period.replace(/^(\d{4})Q([1-4])$/, '$1年第$2季度').replace(/^(\d{4})Y$/, '$1年度')
  return `${which === 'quarter' ? '最近季度' : '最近年度'} · ${label ?? '暂无已取得的完整报告'}`
}
function order(key: Sort) { direction.value = sort.value === key ? direction.value === 1 ? -1 : 1 : key === 'common' ? -1 : 1; sort.value = key }
function number(value: string | null, unit: string) { return value === null ? '—' : `${fixedDecimal(value, 2)} ${unit}` }
defineExpose({ refresh: resource.refresh })
</script>
<template>
  <section class="common-card gold-fund-pool">
    <h2>黄金基金池</h2>
    <div class="gold-filters">
      <div role="group" aria-label="黄金基金分类" class="gold-groups"><button type="button" :aria-pressed="group === 'all'" @click="group = 'all'">全部</button><button v-for="g in data?.groups ?? []" :key="g.key" type="button" :aria-pressed="group === g.key" @click="group = g.key">{{ g.name }}</button></div>
      <label>报告期<select v-model="kind" aria-label="黄金报告期"><option value="quarter">{{ periodLabel('quarter') }}</option><option value="annual">{{ periodLabel('annual') }}</option></select></label>
      <label>份额<select v-model="share" aria-label="黄金份额类别"><option value="all">全部类别</option><option value="A">A类</option><option value="C">C类</option><option value="other">其他类别 / 未分级</option></select></label>
      <label>排序<select v-model="selectedOrder" aria-label="黄金基金排序"><option v-for="choice in orderChoices" :key="choice.key" :value="choice.key">{{ choice.label }}</option></select></label>
      <label>搜索<input v-model="search" aria-label="搜索黄金基金" placeholder="基金代码 / 名称 / 管理公司" type="search"></label>
    </div>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!current" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <template v-if="current">
      <p class="gold-benchmark">报告基准偏差采用同份官方报告披露的完整基准；共同基准为上金所 Au99.99 人民币收盘。<br><span v-if="selected">{{ selected.period }} · {{ selected.start }} 至 {{ selected.end }}</span><span v-else>暂无已取得的完整{{ kind === 'quarter' ? '季度' : '年度' }}报告</span></p>
      <p role="status">筛选结果 {{ filtered.length }} / {{ current.rows.length }} 份额</p>
      <div class="table-scroll" tabindex="0" aria-label="黄金基金池明细"><table class="gold-pool-table"><thead><tr><th>基金代码 / 名称</th><th>管理公司</th><th class="numeric" :aria-sort="sort === 'fee' ? direction === 1 ? 'ascending' : 'descending' : 'none'"><button type="button" @click="order('fee')">综合费率（年化） ↕</button></th><th class="numeric" :aria-sort="sort === 'report' ? direction === 1 ? 'ascending' : 'descending' : 'none'"><button type="button" @click="order('report')">报告基准偏差 ↕</button></th><th class="numeric" :aria-sort="sort === 'common' ? direction === 1 ? 'ascending' : 'descending' : 'none'"><button type="button" @click="order('common')">Au99.99相对收益 ↕</button></th></tr></thead>
        <tbody><template v-for="row in visible" :key="row.code"><tr><th scope="row">{{ row.code }}<small>{{ row.name }}</small><small>{{ row.share_class === 'BASE' ? '未分级' : row.share_class + '类' }} / 人民币</small><small v-if="row.identity_reason">{{ goldReason(row.identity_reason) }}</small><button type="button" :aria-expanded="expanded === row.code" @click="expanded = expanded === row.code ? null : row.code">{{ expanded === row.code ? '收起费率' : '查看费率' }}</button></th>
          <td>{{ row.manager ?? '管理公司待采集' }}<small>{{ current.groups.find(g => g.key === row.group)?.name }}</small></td>
          <td class="numeric">{{ number(row.fees?.comprehensive_rate ?? null, '%') }}<small>{{ goldReason(row.fee_reason) }}</small></td>
          <td class="numeric">{{ number(row.comparison.report.deviation_pp, '个百分点') }}<small>{{ row.comparison.report.benchmark_name ?? '报告所列基准，名称待核验' }}</small><small>{{ goldReason(row.comparison.report.reason) }}</small><details v-if="row.comparison.report.benchmark_changed"><summary>期间基准变更</summary>{{ row.comparison.report.benchmark_change_note }}</details><a v-if="row.comparison.report.source" :href="row.comparison.report.source.url" target="_blank" rel="noopener noreferrer">报告原文</a></td>
          <td class="numeric">{{ number(row.comparison.common.deviation_pp, '个百分点') }}<small>共同基准 Au99.99</small><small>{{ goldReason(row.comparison.common.reason) }}</small><small v-if="row.comparison.common.endpoints">收盘日期 {{ row.comparison.common.endpoints.base_date }} / {{ row.comparison.common.endpoints.end_date }}</small></td></tr>
          <tr v-if="expanded === row.code" class="gold-fee-detail"><td colspan="5"><template v-if="row.fees"><p>官方资料 · {{ row.fees.publication_date }} · <a :href="row.fees.document_url" target="_blank" rel="noopener noreferrer">产品资料概要原文</a></p><p v-if="row.fees.reason">{{ goldReason(row.fees.reason) }}</p><pre v-if="row.fees.legal_fee_excerpt !== null">{{ row.fees.legal_fee_excerpt }}</pre><p v-else>费用条款待核验</p></template><p v-else>{{ goldReason(row.fee_reason) }}</p></td></tr>
        </template><tr v-if="!visible.length"><td colspan="5">没有符合条件的基金。</td></tr></tbody>
      </table></div>
      <div class="gold-pager"><span>每页10条 · {{ sort === 'report' && reportMode === 'absolute' ? '偏差绝对值' : sort === 'fee' ? '数值' : '带符号数值' }}{{ direction === 1 ? '升序' : '降序' }} · 缺失最后</span><div><button type="button" :disabled="page <= 1" @click="page--">上一页</button><span>第 {{ page }} / {{ pages }} 页</span><button type="button" :disabled="page >= pages" @click="page++">下一页</button></div></div>
      <p class="read-note">两项偏差单位为百分点，正值表示高于基准，负值表示低于基准。新一期合格报告入库后统一切期；缺项不回填旧期。综合费率只展示官方披露值，未知保持“—”。基金池用于资料查阅，持仓需单独确认。</p>
    </template>
  </section>
</template>
<style scoped>
.gold-pool-table .numeric small,.gold-pool-table .numeric details{white-space:normal;overflow-wrap:anywhere}
.gold-filters{display:flex;align-items:end;flex-wrap:wrap;gap:16px;margin:20px 0}.gold-filters label{display:grid;gap:6px;font-size:.875rem;color:var(--pam-muted)}.gold-filters select{max-width:310px}.gold-groups{display:flex;gap:6px;flex-wrap:wrap}.gold-groups [aria-pressed=true]{background:var(--pam-accent);color:white}.gold-benchmark{padding:12px 14px;background:var(--pam-bg);color:var(--pam-muted);font-size:.875rem}.gold-pool-table{width:100%;min-width:900px;table-layout:fixed}.gold-pool-table th,.gold-pool-table td{padding:16px;vertical-align:top;overflow-wrap:anywhere}.gold-pool-table th:first-child{width:25%}.gold-pool-table small{display:block;font-size:.8rem;font-weight:400;color:var(--pam-muted);margin:5px 0}.gold-pool-table .numeric{text-align:right;font-variant-numeric:tabular-nums}.gold-pool-table thead button{padding:0;border:0;background:none;font:inherit;color:inherit;text-align:inherit}.gold-pool-table tbody th button{margin-top:8px}.gold-fee-detail{background:var(--pam-bg)}.gold-fee-detail pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;font-size:.8rem}.gold-pager{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:18px 0;font-size:.8rem;color:var(--pam-muted)}.gold-pager>div{display:flex;gap:12px;align-items:center}@media(max-width:640px){.gold-filters label,.gold-filters input,.gold-filters select{width:100%;max-width:100%}.gold-pager>div{width:100%;justify-content:space-between}}
</style>
