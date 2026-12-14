<script setup lang="ts">
import { ref, watch, computed, reactive, onScopeDispose } from 'vue'
import { readEnvelope, sameRun } from '../read/contracts'
import { holdingFundName } from '../equity/fund-names'
import LineIcon from '../../components/LineIcon.vue'
import { maskMoney } from '../theme/privacy'
import { useCompactAssetLayout } from '../read/compact-asset-layout'
import '../read/asset-bento.css'
import { holdings, type Holding } from '../read/assets'
import { shape } from '../read/decode'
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
const rates = reactive(new Map<string, string | null>())
const cacheKey = computed(() => ['portfolio', props.snapshot.run_id, props.snapshot.data_generation, props.snapshot.strategy_version_id].join(':'))
const classes = { equity: '股票基金', gold: '黄金基金', bond: '债券', cash: '现金' }
const { value, busy, error, refresh } = useResource(async () => {
  const snapshot = props.snapshot
  const groups = await Promise.all((['equity', 'gold', 'bond'] as const).map(async module => {
    const key = module === 'gold' ? 'funds' : 'holdings'
    const raw = await props.client.request('/api/v1/' + (module === 'bond' ? 'bonds' : module) + '/')
    const body = readEnvelope(raw, 'asset-read-v1', shape({ [key]: holdings }))
    sameRun(snapshot, body)
    return body.data[key]!.filter(row => row.module === module && !row.archived)
  }))
  return groups.flat()
}, { key: () => cacheKey.value, transport: props.client, freshForMs: 0 })

watch([value, busy, error, cacheKey], ([rows, loading, failure], _, cleanup) => {
  rates.clear()
  if (!rows || loading || failure) return
  let active = true
  cleanup(() => { active = false })
  const codes = [...new Set(rows.flatMap(row => row.module !== 'bond' && row.asset_code && /^\d{6}$/.test(row.asset_code) ? [row.asset_code] : []))]

  async function worker() {
    while (active && codes.length) {
      const code = codes.pop()!
      try {
        const raw = await props.client.request('/api/v1/fund-product-summary/?code=' + code)
        if (active) rates.set(code, decodeProductSummary(raw, code).summary?.comprehensive_rate ?? null)
      } catch { if (active) rates.set(code, null) }
    }
  }
  void Promise.all([worker(), worker(), worker()])
})
function fee(row: Holding) {
  const rate = rates.get(row.asset_code ?? '')
  return row.module === 'bond' ? '不适用' : rate == null ? '—' : fixedDecimal(rate, 2) + '%'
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
    <p v-else-if="!value.length">暂无投资持仓。</p>
    <template v-else>
      <p>金额单位为元。基金综合费率取自产品概要，缺失以「—」表示。</p>
      <ul v-if="compact" class="asset-card-list">
        <li v-for="row in value" :key="row.holding_id" class="asset-list-card">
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
        <tbody><tr v-for="row in value" :key="row.holding_id">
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
