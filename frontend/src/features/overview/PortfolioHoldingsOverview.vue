<script setup lang="ts">
import { ref, watch, onActivated, onDeactivated, onBeforeUnmount } from 'vue'
import { readEnvelope, sameRun } from '../read/contracts'
import { holdingFundName } from '../equity/fund-names'
import { holdings } from '../read/assets'
import { shape } from '../read/decode'
import { useResource, type ReadTransport } from '../read/resource'
import { decodeProductSummary } from '../fund-fees/contracts'
import { reportMoney } from '../history/presentation'
import { percent, fixedDecimal } from '../read/format'

const props = defineProps<{ client: ReadTransport; snapshot: { run_id: string; data_generation: number; strategy_version_id: string } }>()
const opened = ref(false)
let active = true
onDeactivated(() => { active = false })
onBeforeUnmount(() => { active = false })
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
  const rows = groups.flat()
  const codes = [...new Set(rows.flatMap(row => row.module !== 'bond' && row.asset_code && /^\d{6}$/.test(row.asset_code) ? [row.asset_code] : []))]
  const rates = new Map<string, string | null>()
  async function worker() {
    while (active && codes.length && opened.value && snapshot.run_id === props.snapshot.run_id) {
      const code = codes.pop()!
      try {
        const raw = await props.client.request('/api/v1/fund-product-summary/?code=' + code)
        rates.set(code, decodeProductSummary(raw, code).summary?.comprehensive_rate ?? null)
      } catch { rates.set(code, null) }
    }
  }
  await Promise.all([worker(), worker(), worker()])
  return rows.map(row => ({ ...row, fee: row.module === 'bond' ? null : rates.get(row.asset_code ?? '') }))
}, { key: () => 'portfolio:' + props.snapshot.run_id + ':' + props.snapshot.data_generation, transport: props.client },
{ immediate: false, refreshOnKeyChange: false })
watch(() => props.snapshot.run_id, () => { if (active && opened.value) void refresh() })
onActivated(() => { active = true; if (opened.value) void refresh() })
function toggle(event: Event) {
  opened.value = (event.target as HTMLDetailsElement).open
  if (opened.value) void refresh()
}
</script>
<template>
  <details class="bento-card portfolio" @toggle="toggle">
    <summary>全资产持仓全景表</summary>
    <p v-if="busy" role="status">正在核对持仓…</p>
    <p v-else-if="error || !value" role="status">暂缺同批持仓。<button type="button" @click="refresh()">重试</button></p>
    <p v-else-if="!value.length">暂无投资持仓。</p>
    <template v-else>
      <p>金额单位为元。基金综合费率取自产品概要，缺失以「—」表示。</p>
      <div class="table-scroll"><table>
        <thead><tr><th>资产类别</th><th>名称 / 代码</th><th>份额 / 面额</th><th>总成本</th><th>市值</th><th>浮动盈亏</th><th>收益率</th><th>综合费率</th></tr></thead>
        <tbody><tr v-for="row in value" :key="row.holding_id">
          <td>{{ classes[row.module] }}</td><th scope="row"><small v-if="row.module !== 'bond'">{{ holdingFundName(row.asset_code) }}</small>{{ row.asset_code ?? '—' }}</th>
          <td>{{ row.module === 'bond' ? reportMoney(row.face_amount) : row.units ?? '—' }}</td>
          <td>{{ reportMoney(row.total_cost) }}</td><td>{{ reportMoney(row.market_value?.value) }}</td>
          <td>{{ reportMoney(row.unrealized_pl?.value) }}</td>
          <td>{{ row.unrealized_return?.value == null ? '—' : percent(row.unrealized_return.value, 2) + '%' }}</td>
          <td>{{ row.module === 'bond' ? '不适用' : row.fee == null ? '—' : fixedDecimal(row.fee, 2) + '%' }}</td>
        </tr></tbody>
      </table></div>
    </template>
  </details>
</template>
<style scoped>
.portfolio { min-width:0; }
small { display:block;color:var(--pam-muted); }
summary { cursor:pointer;font-weight:600; }
p { font-size:12px;color:var(--pam-muted); }
table { width:100%; font-variant-numeric:tabular-nums; }
th,td { white-space:nowrap;text-align:right;padding:9px;border-bottom:1px solid var(--pam-border-soft); }
</style>
