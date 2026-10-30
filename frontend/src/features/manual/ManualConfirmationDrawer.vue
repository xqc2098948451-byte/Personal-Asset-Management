<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { ElDrawer } from 'element-plus'
import ChangePreview from './ChangePreview.vue'
import HighImpactDialog from './HighImpactDialog.vue'
import ManualFactFields from './ManualFactFields.vue'
import { ManualSession } from './state'
import { copy, facts, identity } from './types'
import type { CashKind, ChangeSummary, Fact, ManualModule, ManualTransport } from './types'
import './manual.css'
const props = defineProps<{ modelValue: boolean; module: ManualModule; period: string; asOf?: string;
  archiveHoldingId?: string; transport: ManualTransport }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; saved: [id: string]; 'archive-request': [holdingId: string] }>()
const session = shallowRef<ManualSession | null>(null)
const state = computed(() => session.value?.state)
const lastConfirmation = computed(() => state.value?.saved ?? state.value?.context?.last_confirmation)
const current = computed(() => state.value?.context ? facts(state.value.context) : [])
const titles = { equity: '股票', gold: '黄金', bond: '债券', cash: '现金' }
const cashNames = { EMERGENCY: '应急备用金', INVESTMENT: '投资现金', PENDING_ALLOCATION: '待配置资金' }
const locked = computed(() => !!state.value?.busy || ['uncertain', 'saved'].includes(state.value?.phase ?? ''))
function today() { const date = new Date(); return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}` }
watch(() => [props.modelValue, props.module, props.period, props.archiveHoldingId] as const, async ([open]) => {
  if (!open) return
  const next = new ManualSession(props.transport, { module: props.module, period: props.period,
    asOf: props.asOf ?? today(), archiveHoldingId: props.archiveHoldingId })
  session.value = next; await next.load()
}, { immediate: true })
watch(() => state.value?.saved?.id, id => { if (id) emit('saved', id) })
function rowId(row: Fact) { return row.holding_id ?? row.position_id ?? '' }
function rowTitle(row: Fact) { return String(row.fund_code ?? row.bond_code ?? cashNames[row.cash_kind as CashKind] ?? rowId(row)) }
const labels = computed<Record<string, string>>(() => {
  const result = Object.fromEntries(current.value.map(row => [rowId(row), rowTitle(row)]))
  for (const change of state.value?.draft.changes ?? []) if (change.operation === 'CREATE') {
    result[identity(change)] = 'fund_code' in change ? change.fund_code || '新增基金' : 'bond_code' in change
      ? change.bond_code || '新增债券' : 'cash_kind' in change && change.cash_kind ? cashNames[change.cash_kind] : '新增事实'
  }
  return result
})
function amount(value: unknown) { const row = value as { value?: string; unit?: string } | null; return row?.value ? `${row.value} ${row.unit === 'CNY' ? '元' : '份'}` : '未提供' }
function balance(row: Fact) { return row.units ?? row.amount ?? (row.quantity as { face_amount?: unknown } | undefined)?.face_amount }
function economic(row: Fact): Record<string, unknown> {
  const keys = props.module === 'cash' ? ['amount', 'intended_asset', 'currency'] : props.module === 'bond' ? ['quantity', 'total_cost'] : ['units', 'total_cost', 'in_transit']
  return Object.fromEntries(keys.map(key => [key, copy(row[key])]))
}
const conflictSummary = computed<ChangeSummary>(() => {
  if (!state.value?.latestContext) return {} as ChangeSummary
  const latest = facts(state.value.latestContext), baseline = current.value
  const changes = state.value.draft.changes.map(change => {
    const id = identity(change), old = latest.find(row => rowId(row) === id)
    return { holding_id: id, operation: change.operation, old: old ? { ...economic(old), as_of_date: old.as_of_date, archived: old.archived ?? false } : null,
      new: { ...change, as_of_date: state.value!.draft.as_of } as Record<string, unknown> }
  })
  for (const carry of state.value.draft.carry_forward) {
    const id = identity(carry), old = latest.find(row => rowId(row) === id), draft = baseline.find(row => rowId(row) === id)
    changes.push({ holding_id: id, operation: 'REVISE', old: old ? { ...economic(old), as_of_date: old.as_of_date, archived: old.archived ?? false } : null,
      new: draft ? { ...economic(draft), as_of_date: state.value.draft.as_of } : {} })
  }
  const dca = state.value.draft.dca_changes.map(plan => ({ holding_id: plan.holding_id, operation: plan.operation,
    old: state.value!.latestContext!.dca_plans?.find(row => row.holding_id === plan.holding_id) ?? null,
    new: { ...plan } as Record<string, unknown> }))
  for (const carry of state.value.draft.carry_forward) {
    if (!('include_dca' in carry) || !carry.include_dca) continue
    const plan = state.value.context?.dca_plans?.find(row => row.holding_id === carry.holding_id)
    dca.push({ holding_id: carry.holding_id, operation: 'REVISE',
      old: state.value.latestContext.dca_plans?.find(row => row.holding_id === carry.holding_id) ?? null,
      new: plan ? copy(plan) : {} })
  }
  return { [props.module === 'cash' ? 'cash_positions' : 'holdings']: changes, dca_plans: dca }
})
function add() { const id = crypto.randomUUID(); if (props.module === 'bond') session.value!.addBondFromTrade(id); else session.value!.addFundFromReportedValue(id) }
function addCash(kind: CashKind) { session.value!.addCash(crypto.randomUUID(), kind) }
function kind(id: string): CashKind | undefined { return current.value.find(row => rowId(row) === id)?.cash_kind as CashKind | undefined }
</script>

<template>
  <ElDrawer :model-value="modelValue" :title="`${titles[module]} · ${archiveHoldingId ? '归档确认' : '人工确认'}`"
    size="min(860px, 100vw)" :close-on-click-modal="false" :close-on-press-escape="!state?.busy"
    @close="emit('update:modelValue', false)" class="manual-drawer">
    <div v-if="state && session" class="manual-form-panel">
      <p class="manual-note">仅确认本模块账户事实。沿用、编辑与预览均不会自动更新事实或其他模块的日期。</p>
      <p>上次确认：{{ lastConfirmation?.confirmed_at ?? '尚无记录' }}；事实截至：{{ lastConfirmation?.as_of_date ?? '尚无记录' }}。</p>
      <details><summary>上月（{{ state.context?.previous_period ?? '尚无记录' }}）已确认值</summary>
        <p v-if="!state.context?.previous_period_facts.length">尚无上月确认记录。</p>
        <ul><li v-for="row in state.context?.previous_period_facts" :key="rowId(row)">{{ rowTitle(row) }} · {{ amount(balance(row)) }} · 截至 {{ row.as_of_date }}</li></ul>
      </details>
      <p v-if="state.message" :role="state.phase === 'saved' ? 'status' : 'alert'" :class="state.phase === 'saved' ? 'manual-success' : 'manual-message'">{{ state.message }}</p>
      <p v-if="state.saved">本次确认：{{ state.saved.confirmed_at }}；事实截至 {{ state.saved.as_of_date }}。</p>
      <form v-if="!state.saved" @submit.prevent="session.preparePreview()">
        <fieldset :disabled="locked"><legend>本次 {{ period }} 确认</legend>
          <label class="manual-date">本模块事实截至日期<input v-model="state.draft.as_of" type="date" aria-label="本模块事实截至日期" required @input="session.changed()"></label>
          <p v-if="archiveHoldingId" class="manual-message">归档将保留历史事实，并停用该持仓的当前定投计划；不产生卖出成交或现金收入。</p>
          <template v-else>
            <section v-for="row in current" :key="rowId(row)" class="manual-fact-card" :aria-label="rowTitle(row)">
              <h3>{{ rowTitle(row) }} <span v-if="row.archived" class="manual-note">已归档 · 只读</span></h3>
              <p>已确认值：{{ amount(balance(row)) }}<span v-if="row.total_cost">；总成本 {{ amount(row.total_cost) }}</span> · 截至 {{ row.as_of_date }}</p>
              <div v-if="!row.archived" class="manual-actions">
                <button type="button" @click="session.selectCurrent(rowId(row))">编辑事实</button>
                <button v-if="state.context?.carry_forward_candidates.some(item => (item.holding_id ?? item.position_id) === rowId(row))" type="button" @click="session.carry(rowId(row))">沿用为草稿</button>
                <button v-if="module === 'equity' || module === 'gold'" type="button" @click="session.selectDca(rowId(row))">编辑定投计划</button>
                <button v-if="module !== 'cash'" type="button" @click="emit('archive-request', rowId(row))">归档</button>
              </div>
            </section>
            <div class="manual-actions"><button v-if="module !== 'cash'" type="button" @click="add()">{{ module === 'bond' ? '新增债券事实' : '新增基金事实' }}</button>
              <template v-else><button v-for="(name, key) in cashNames" :key="key" type="button" :disabled="current.some(row => row.cash_kind === key) || state.draft.changes.some(change => 'cash_kind' in change && change.cash_kind === key)" @click="addCash(key)">新增{{ name }}</button></template>
            </div>
            <section v-for="carry in state.draft.carry_forward" :key="identity(carry)" class="manual-draft-card">
              <h3>{{ current.find(row => rowId(row) === identity(carry)) ? rowTitle(current.find(row => rowId(row) === identity(carry))!) : identity(carry) }} · 沿用草稿</h3>
              <p>未保存，事实与确认日期未更新。</p>
              <label v-if="'include_dca' in carry && state.context?.carry_forward_candidates.find(item => item.holding_id === carry.holding_id)?.include_dca_available"><input v-model="carry.include_dca" type="checkbox" @change="session.changed()">同时沿用当前定投计划</label>
              <button type="button" @click="session.selectCurrent(identity(carry))">改为编辑</button><button type="button" @click="session.remove(identity(carry))">移出本次草稿</button>
            </section>
            <section v-for="change in state.draft.changes" :key="identity(change)" class="manual-draft-card">
              <h3>未保存草稿 · {{ change.operation === 'CREATE' ? '新增' : '修订' }}</h3>
              <ManualFactFields :change="change" :module="module" :cash-kind="kind(identity(change))"
                :entry="state.entryInputs[identity(change)]" :show-errors="state.entryValidationAttempted" @edited="session.changed()" />
              <button v-if="module === 'equity' || module === 'gold'" type="button" @click="session.selectDca(identity(change))">编辑定投计划</button>
              <button type="button" @click="session.remove(identity(change))">移出本次草稿</button>
            </section>
            <section v-for="plan in state.draft.dca_changes" :key="plan.holding_id" class="manual-draft-card manual-fields">
              <h3>{{ labels[plan.holding_id] }} · 当前定投计划 · 未保存</h3><p class="manual-note">记录当前计划，不记录逐笔成交，不改变策略目标。</p>
              <label>当前定投金额（元）<input v-model="plan.amount.value" aria-label="当前定投金额（元）" inputmode="decimal" required @input="session.changed()"></label>
              <label>当前定投频率<select v-model="plan.frequency.kind" aria-label="当前定投频率" @change="session.changed()"><option value="DAILY">每日</option><option value="WEEKLY">每周</option><option value="MONTHLY">每月</option></select></label>
              <label>计划生效日期<input v-model="plan.effective_date" type="date" aria-label="计划生效日期" required @input="session.changed()"></label>
              <label><input v-model="plan.active" type="checkbox" aria-label="启用当前定投计划" @change="session.changed()">启用当前定投计划</label>
            </section>
          </template>
        </fieldset>
        <button v-if="state.phase !== 'saved'" type="submit" :disabled="locked || !state.context" class="manual-primary">预览变更</button>
      </form>
      <section v-if="state.latestContext" class="manual-conflict"><h3>最新事实已变化，草稿未覆盖</h3>
        <ChangePreview :summary="conflictSummary" :labels="labels" title="当前草稿与最新事实比较" />
        <button type="button" :disabled="state.busy" @click="session.useLatestBaseline()">保留草稿值，采用最新事实基线重新预览</button>
      </section>
      <button v-else-if="state.phase === 'conflict'" type="button" :disabled="state.busy" @click="session.load()">重试读取最新事实以比较</button>
      <ChangePreview v-if="state.preview" :preview="state.preview" :labels="labels" />
      <button v-if="state.phase === 'uncertain'" type="button" :disabled="state.busy" @click="session.retrySave()">{{ state.queryOnly ? '查询保存结果（预览已过期，结果仍未知）' : '查询保存结果，再使用相同操作重试' }}</button>
      <button v-if="state.phase !== 'saved'" type="button" class="manual-primary" :disabled="!state.preview || locked" @click="session.requestSave()">确认保存</button>
      <HighImpactDialog v-if="state.phase === 'high-impact' && state.preview" :model-value="true" :preview="state.preview" :labels="labels"
        @cancel="session.cancelHighImpact()" @confirm="session.confirmHighImpact()" />
    </div>
  </ElDrawer>
</template>
