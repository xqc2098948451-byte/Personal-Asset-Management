<script setup lang="ts">
import { computed } from 'vue'
import { bondBanks, isBondBankCode } from '../../api/bond-banks'
import type { ChangeSummary, ConfirmationPreview } from './types'
import type { PurchaseTerms } from '../fund-fees/contracts'
import { quotePurchase } from './purchase'
const props = defineProps<{ preview?: ConfirmationPreview | null; summary?: ChangeSummary; title?: string; labels?: Record<string, string> }>()
const names: Record<string, string> = { units: '已持有份额', total_cost: '总成本', amount: '金额',
  fund_code: '基金代码', bond_code: '债券代码', bank_code: '开户行', bucket: '基金类别',
  'quantity.basis': '余额计量方式', 'quantity.face_amount': '债券面额', 'quantity.original_units': '债券原始份数',
  'quantity.face_value_per_unit': '每份面值', 'quantity.unit_source.kind': '单位来源',
  'in_transit.kind': '在途资料', 'in_transit.value': '在途值', 'in_transit.included_in_total_cost': '在途是否已含总成本',
  'in_transit.included_in_cash': '在途是否已含现金', 'in_transit.attribution': '在途计价归属',
  currency: '币种', cash_kind: '业务类型', storage_label: '账户 / 存放', planned_use: '计划用途', 'intended_asset.asset_class': '计划用途', 'intended_asset.equity_bucket': '用途基金类别',
  active: '计划启用', removed: '计划已删除', effective_date: '计划生效日期', 'frequency.kind': '当前定投频率', as_of_date: '事实截至日期',
  'purchase_terms.channel': '申购渠道', 'purchase_terms.discount': '渠道折扣', purchase_fee: '实际申购费', purchase_net: '净申购金额' }
const words: Record<string, string> = { equity: '股票', gold: '黄金', bond: '债券', cash: '现金',
  sp500: '标普 500', nasdaq100: '纳斯达克 100', china_low_vol_dividend: 'A股红利',
  NONE: '无', AMOUNT: '金额', UNITS: '份额', YES: '是', NO: '否', UNKNOWN: '未知', CONFLICT: '冲突',
  HOLDING: '持仓', CASH: '现金', DIRECT_FACE_AMOUNT: '直接面额', UNITS_CONVERSION: '手工份数换算',
  USER_MANUAL: '用户手工确认', DAILY: '每日（自然日）', WORKDAY: '每个申购开放日', WEEKLY: '每周', MONTHLY: '每月', CLEAR: '已明确',
  EMERGENCY: '现金余额（旧记录）', INVESTMENT: '现金余额', PENDING_ALLOCATION: '待分配现金（旧记录）', FIXED_EXPENSE: '固定支出' }
const fundingLabels = { HISTORICAL: '历史补录或余额对账', PENDING_INVESTMENT: '待结算定投资金', DCA_RESERVE: '已扣款定投' }
function flatten(value: unknown, prefix = '', result: Record<string, string> = {}): Record<string, string> {
  if (value === null || value === undefined) { if (prefix) result[prefix] = '未提供'; return result }
  if (Array.isArray(value) && prefix === 'purchase_lots') {
    value.forEach((lot, index) => flatten(lot, `purchase_lots.${index}`, result))
    return result
  }
  if (typeof value === 'object' && !Array.isArray(value)) {
    const row = value as Record<string, unknown>
    if (prefix === 'purchase_terms') {
      result['purchase_terms.channel'] = row.channel === 'MANAGER_OWN_DIRECT' ? '基金公司官方直销' : String(row.channel_name ?? '其他渠道')
      if (row.channel === 'OTHER') result['purchase_terms.discount'] = `${row.discount} 折`
      return result
    }
    if (typeof row.value === 'string' && typeof row.unit === 'string') {
      result[prefix] = `${row.value} ${row.unit === 'CNY' ? '元' : row.unit === 'fund_units' ? '份' : row.unit === 'bond_units' ? '份（债券原始单位）' : row.unit}`
    } else for (const key of Object.keys(row)) {
      if (['schema_version', 'scale', 'holding_id', 'position_id', 'revision_id', 'confirmation_id', 'plan_id', 'operation', 'previous_revision', 'created_at'].includes(key)) continue
      flatten(row[key], prefix ? `${prefix}.${key}` : key, result)
    }
  } else result[prefix] = prefix === 'bank_code' && isBondBankCode(value) ? bondBanks[value]
    : typeof value === 'boolean' ? value ? '是' : '否' : words[String(value)] ?? String(value)
  return result
}
function planValues(value: Record<string, unknown> | null) {
  const result = flatten(value)
  if (!value) return result
  const terms = value.purchase_terms as PurchaseTerms | undefined
  delete result.purchase_terms
  result['purchase_terms.channel'] ??= '渠道和申购费用未知'
  const quote = quotePurchase(String((value.amount as { value?: string })?.value ?? ''), terms)
  result.purchase_fee = 'fee' in quote ? `${quote.fee} 元` : '未知，无法计算'
  result.purchase_net = 'net' in quote ? `${quote.net} 元` : '未知，无法计算'
  return result
}
const groups = computed(() => Object.entries(props.preview?.change_summary ?? props.summary ?? {}).flatMap(([kind, entries]) => entries.map(entry => {
  const old = kind === 'dca_plans' ? planValues(entry.old) : flatten(entry.old), next = kind === 'dca_plans' ? planValues(entry.new) : flatten(entry.new)
  return { id: entry.holding_id ?? entry.plan_id ?? entry.position_id, kind: kind === 'dca_plans' ? '当前定投计划' : kind === 'cash_positions' ? '现金事实' : '持仓事实',
    reconciliationRequired: entry.cashflow_reconciliation_required,
    carried: entry.carry_forward, archived: entry.operation === 'ARCHIVE', removed: entry.operation === 'REMOVE',
    rows: [...new Set([...Object.keys(old), ...Object.keys(next)])]
      .filter(key => (Object.hasOwn(names, key) || /^purchase_lots\.\d+\.(settlement_date|face_amount|total_cost)$/.test(key))
        && !(key === 'bucket' && (props.preview?.candidate.module === 'gold' || entry.new?.module === 'gold' || entry.old?.module === 'gold')))
      .map(key => ({ key,
      name: key.startsWith('purchase_lots.') ? `买入批次${Number(key.split('.')[1]) + 1} · ${{ settlement_date: '真实结算日（未提供表示未知）', face_amount: '面额', total_cost: '实付成本' }[key.split('.')[2]!] ?? key}` : names[key] ?? key, old: old[key] ?? '无原记录', next: next[key] ?? '未提供' })) }
})))
</script>

<template>
  <section class="manual-preview" aria-label="原值与新值">
    <h3>{{ title ?? '变更摘要：原值与新值' }}</h3>
    <p v-if="preview">本次事实截至 {{ preview.candidate.as_of }}，确认月份 {{ preview.candidate.period }}。</p>
    <p v-if="preview?.candidate.funding_source">资金来源：{{ fundingLabels[preview.candidate.funding_source.kind] }}</p>
    <p v-if="groups.some(group => group.reconciliationRequired)" role="status">同日已有投资卖出入账。请核对本次债券持仓变更与该笔回款。</p>
    <div v-for="(group, index) in groups" :key="`${group.id}-${index}`" class="table-scroll">
      <table><caption>{{ group.kind }}<span v-if="group.id && labels?.[group.id]"> · {{ labels[group.id] }}</span><span v-if="group.carried"> · 沿用草稿，仍需明确确认</span><span v-if="group.archived"> · 归档，保留历史事实</span><span v-if="group.removed"> · 删除计划</span></caption>
        <thead><tr><th>项目</th><th>原值</th><th>新值</th></tr></thead>
        <tbody><tr v-for="row in group.rows" :key="row.key"><th>{{ row.name }}</th><td>{{ row.old }}</td><td>{{ row.next }}</td></tr></tbody>
      </table>
    </div>
    <p v-if="!groups.length">没有可展示的变更摘要。</p>
    <p v-if="preview" class="manual-note">预览有效至 {{ new Date(preview.expires_at * 1000).toLocaleString() }}；修改草稿后需重新预览。</p>
  </section>
</template>
