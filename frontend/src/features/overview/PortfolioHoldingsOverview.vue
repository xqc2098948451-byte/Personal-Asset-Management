<script lang="ts">
const feeTransports = new WeakMap<ReadTransport, number>()
let nextFeeTransport = 0
function feeTransport(client: ReadTransport) {
  if (!feeTransports.has(client)) feeTransports.set(client, ++nextFeeTransport)
  return feeTransports.get(client)!
}
</script>
<script setup lang="ts">
import { readQueryClient } from '../read/query-client'
import { ApiClient } from '../../api/client'
import { ref, watch, computed, reactive, onScopeDispose } from 'vue'
import { readEnvelope, sameRun } from '../read/contracts'
import { holdingFundName } from '../equity/fund-names'
import LineIcon from '../../components/LineIcon.vue'
import { scaled } from '../strategy/allocation'
import { maskMoney } from '../theme/privacy'
import { useCompactAssetLayout } from '../read/compact-asset-layout'
import '../read/asset-bento.css'
import { holdings, type Holding } from '../read/assets'
import { list, oneOf, shape, text } from '../read/decode'
import { useResource, type ReadTransport } from '../read/resource'
import { decodeProductSummary } from '../fund-fees/contracts'
import { reportMoney } from '../history/presentation'
import { percent, fixedDecimal } from '../read/format'

const props = defineProps<{ client: ReadTransport; snapshot: { run_id: string; data_generation: number; strategy_version_id: string } }>()
const frame = ref<HTMLElement | null>(null)
const narrow = useCompactAssetLayout(frame, 800)
// The frame excludes dialog padding. Keep the table at the inclusive viewport breakpoint.
const desktop = window.matchMedia?.('(min-width: 800px)')
const wide = ref(desktop?.matches ?? false)
function resize(event: MediaQueryListEvent) { wide.value = event.matches }
desktop?.addEventListener('change', resize)
onScopeDispose(() => desktop?.removeEventListener('change', resize))
const compact = computed(() => narrow.value && !wide.value)
const rates = reactive(new Map<string, string | null | false>())
const cacheKey = computed(() => ['portfolio', props.snapshot.run_id, props.snapshot.data_generation, props.snapshot.strategy_version_id].join(':'))
const classes = { equity: '股票基金', gold: '黄金基金', bond: '债券', cash: '现金' }
const { value, busy, error, refresh } = useResource(async () => {
  const snapshot = props.snapshot
  const categories = ['equity', 'gold', 'bond'] as const
  const groups = await Promise.allSettled(categories.map(async module => {
    const key = module === 'gold' ? 'funds' : 'holdings'
    const raw = await props.client.request('/api/v1/' + (module === 'bond' ? 'bonds' : module) + '/')
    const body = readEnvelope(raw, 'asset-read-v1', shape({ [key]: holdings }))
    sameRun(snapshot, body)
    return body.data[key]!.filter(row => row.module === module && !row.archived)
  }))
  return {
    rows: groups.flatMap(group => group.status === 'fulfilled' ? group.value : []),
    missing: categories.filter((_, i) => groups[i]?.status === 'rejected'),
  }
}, { key: () => cacheKey.value, transport: props.client, freshForMs: 30_000 })

const search = ref('')
const category = ref<keyof typeof filters>('全部')
const filters = { 全部: '', 股票: 'equity', 黄金: 'gold', 债券: 'bond' }
const sorts = { 市值: 'market_value', 收益率: 'unrealized_return' } as const
const order = ref<keyof typeof sorts>()
const descending = ref(true)
function sortBy(key: keyof typeof sorts) {
  descending.value = order.value !== key || !descending.value
  order.value = key
}
const visible = computed(() => {
  const query = search.value.trim().toLowerCase()
  const module = filters[category.value]
  const rows = (value.value?.rows ?? []).filter(row => (!module || module === row.module) &&
    [classes[row.module], row.asset_code, row.module !== 'bond' ? holdingFundName(row.asset_code) : '']
      .some(text => text?.toLowerCase().includes(query)))
  if (!order.value) return rows
  const key = sorts[order.value]
  return rows.sort((a, b) => {
    const x = a[key]?.value, y = b[key]?.value
    if (x == null || y == null) return Number(x == null) - Number(y == null)
    const difference = scaled(x) - scaled(y)
    return (difference < 0n ? -1 : difference > 0n ? 1 : 0) * (descending.value ? -1 : 1)
  })
})

const summaryPath = '/api/v1/fund-product-summary/'
const admission = shape({ schema_version: oneOf('fund-product-summary-v1'), data: shape({ admitted_codes: list(text) }) })
watch([value, busy, error, cacheKey], ([result, loading, failure], _, cleanup) => {
  rates.clear()
  if (!result || loading || failure) return
  const client = props.client
  const version = () => client instanceof ApiClient ? client.readVersion : ''
  const revision = version()
  let active = true
  const current = () => active && revision === version()
  cleanup(() => { active = false })
  const candidates = [...new Set(result.rows.flatMap(row => row.module !== 'bond' && row.asset_code && /^\d{6}$/.test(row.asset_code) ? [row.asset_code] : []))]

  if (!candidates.length) return
  const codes: string[] = []
  async function loadRates() {
    try {
      const raw = await props.client.request(summaryPath)
      if (!current()) return
      const admitted = new Set(admission(raw).data.admitted_codes)
      for (const code of candidates) {
        if (admitted.has(code)) codes.push(code)
        else rates.set(code, null)
      }
    } catch {
      if (current()) for (const code of candidates) rates.set(code, false)
      return
    }
    await Promise.all(Array.from({ length: 6 }, worker))
  }
  async function worker() {
    while (current() && codes.length) {
      const code = codes.pop()!
      try {
        const rate = await readQueryClient.fetchQuery({
          queryKey: [`fund:fee:${code}`, feeTransport(client), revision],
          staleTime: 30_000,
          queryFn: async () => {
            const raw = await client.request(summaryPath + '?code=' + code)
            return decodeProductSummary(raw, code).summary?.comprehensive_rate ?? null
          },
        })
        if (current()) rates.set(code, rate)
      } catch { if (current()) rates.set(code, false) }
    }
  }
  void loadRates()
}, { immediate: true })
function fee(row: Holding) {
  const rate = rates.get(row.asset_code ?? '')
  if (row.module === 'bond') return '不适用'
  if (!/^\d{6}$/.test(row.asset_code ?? '')) return '暂无数据'
  if (rate === undefined) return '加载中…'
  if (rate === false) return '读取失败'
  return rate === null ? '暂无数据' : fixedDecimal(rate, 2) + '%'
}
function quantity(row: Holding) {
  return row.module === 'bond' ? reportMoney(row.face_amount) : row.units == null ? '—' : maskMoney(row.units)
}
function gain(row: Holding) {
  return row.unrealized_return?.value == null ? '—' : percent(row.unrealized_return.value, 2) + '%'
}
</script>
<template>
  <div ref="frame" class="portfolio">
    <p v-if="busy" role="status">正在核对持仓…</p>
    <p v-else-if="error || !value" role="status">暂缺同批持仓。<button type="button" @click="refresh()">重试</button></p>
    <template v-else>
      <p v-if="value.missing.length" role="alert" class="read-notice">
        {{ value.missing.map(key => classes[key]).join('、') }}同批持仓读取失败，仅显示可核对的类别。
        <button type="button" @click="refresh()">重试</button>
      </p>
      <div class="read-actions portfolio-options">
        <input v-model="search" type="search" aria-label="搜索持仓" placeholder="名称或代码" />
        <button v-for="(_, label) in filters" :key="label" type="button" :aria-pressed="category === label" @click="category = label">{{ label }}</button>
        <button v-for="(_, key) in sorts" :key="key" type="button" :aria-pressed="order === key" @click="sortBy(key)">{{ key }} {{ order === key ? descending ? '↓' : '↑' : '↕' }}</button>
      </div>
      <p>金额单位为元。基金综合费率取自产品概要。</p>
      <p v-if="!visible.length">{{ value.rows.length ? '没有符合条件的持仓。' : value.missing.length ? '暂无可核对持仓。' : '暂无投资持仓。' }}</p>
      <ul v-else-if="compact" class="asset-card-list">
        <li v-for="row in visible" :key="row.holding_id" class="asset-list-card">
          <details>
            <summary>
              <span :class="'tone-' + row.module"><LineIcon :name="row.module" />{{ row.module === 'bond' ? classes.bond : holdingFundName(row.asset_code) || classes[row.module] }}</span>
              <strong>{{ reportMoney(row.market_value?.value) }}</strong>
              <small>{{ row.asset_code ?? '—' }}</small>
              <span>{{ reportMoney(row.unrealized_pl?.value) }} · {{ gain(row) }}</span>
            </summary>
            <p>{{ row.module === 'bond' ? '面额' : '份额' }} {{ quantity(row) }} · 总成本 {{ reportMoney(row.total_cost) }} · 综合费率 {{ fee(row) }}</p>
          </details>
        </li>
      </ul>
      <div v-else class="table-scroll"><table>
        <thead><tr><th scope="col">资产类别</th><th scope="col">名称 / 代码</th><th scope="col">份额 / 面额</th><th scope="col">总成本</th><th scope="col">市值</th><th scope="col">浮动盈亏</th><th scope="col">收益率</th><th scope="col">综合费率</th></tr></thead>
        <tbody><tr v-for="row in visible" :key="row.holding_id">
          <td>{{ classes[row.module] }}</td><th scope="row"><small v-if="row.module !== 'bond'">{{ holdingFundName(row.asset_code) }}</small>{{ row.asset_code ?? '—' }}</th>
          <td>{{ quantity(row) }}</td>
          <td>{{ reportMoney(row.total_cost) }}</td><td>{{ reportMoney(row.market_value?.value) }}</td>
          <td>{{ reportMoney(row.unrealized_pl?.value) }}</td>
          <td>{{ gain(row) }}</td>
          <td>{{ fee(row) }}</td>
        </tr></tbody>
      </table></div>
    </template>
  </div>
</template>
<style scoped>
.portfolio { min-width:0; }
.portfolio-options { flex-wrap: wrap; gap: 6px; }
.portfolio-options input { max-width:100%; }
.portfolio-options button { border-radius: 1em; }
.portfolio-options button[aria-pressed=true] { border-color:var(--pam-accent); color:var(--pam-link); }
small { display:block;color:var(--pam-muted); }
summary { cursor: pointer; display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1.2fr); gap: 6px; overflow-wrap: anywhere; }
summary > :nth-child(even) { text-align: right; font-variant-numeric: tabular-nums; }
summary svg { color: var(--category-ink); vertical-align: middle; margin-right: 4px; }
summary small::before { content: '▸ '; }
details[open] small::before { content: '▾ '; }
p { font-size:12px;color:var(--pam-muted); }
table { width:100%; font-variant-numeric:tabular-nums; }
th,td { white-space:nowrap;text-align:right;padding:9px;border-bottom:1px solid var(--pam-border-soft); }
</style>
