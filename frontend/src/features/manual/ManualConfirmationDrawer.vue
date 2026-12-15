<script setup lang="ts">
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref, shallowRef, useId, watch } from 'vue'
import CommandDrawer from '../commands/CommandDrawer.vue'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import CashAccountSelect from '../cash/CashAccountSelect.vue'
import { useCashAccounts } from '../cash/accounts'
import InvestmentSettlementForm from '../finance/InvestmentSettlementForm.vue'
import { pendingBuyKey, type BuyEntry } from './entry'
import ChangePreview from './ChangePreview.vue'
import DatedFundCheck from './DatedFundCheck.vue'
import HighImpactDialog from './HighImpactDialog.vue'
import ManualFactFields from './ManualFactFields.vue'
import CashCutoffNotice from './CashCutoffNotice.vue'
import DcaPurchaseFields from './DcaPurchaseFields.vue'
import { cents, centsText } from './bond-lots'
import { quotePurchase } from './purchase'
import { ManualSession } from './state'
import type { PendingManualOperation } from './state'
import type { FactReceipt } from '../read/pending-receipts'
import { copy, dcaIdentity, facts, identity } from './types'
import type { CashKind, ChangeSummary, ConfirmationPreview, InTransit, DcaChange, Fact, ManualAction, ManualModule, ManualTransport } from './types'
import './manual.css'
import { holdingFundName } from '../equity/fund-names'
import { useGoldIdentity } from '../gold/names'
import GoldNameSource from '../gold/GoldNameSource.vue'
import { readBankQuotes } from '../bonds/quotes'
import { bondBankCode, bondBanks, defaultBondBank } from '../../api/bond-banks'
import { useResource } from '../read/resource'
const goldIdentity = useGoldIdentity()
const props = defineProps<{ modelValue: boolean; module: ManualModule; period: string; asOf?: string;
  archiveHoldingId?: string; initialAction?: ManualAction; showPeriodSelector?: boolean; transport: ManualTransport;
  alternateTitle?: string; alternateBusy?: boolean; bondNames?: ReadonlyMap<string, string> }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; 'update:period': [value: string];
  saved: [id: string]; purchased: [id: string, generation: number]; recorded: [receipt: FactReceipt]; 'archive-request': [holdingId: string]; 'resume-pending': [operation: PendingManualOperation]; closed: [] }>()
const session = shallowRef<ManualSession | null>(null)
const selectedDcaHolding = ref('')
const blockedAction = ref(false)
const savingFromBackdrop = ref(false)
const closeAfterReview = ref(false)
const formElement = ref<HTMLFormElement | null>(null)
const formId = useId()
const previewElement = ref<HTMLElement | null>(null)
let startedOnBackdrop: boolean | null = null
let dismissedPreview: ConfirmationPreview | null = null
let returnFocus: HTMLElement | null = null
let active = true
function deactivate() {
  active = false
  returnFocus = null
}
onActivated(() => { active = true })
onDeactivated(deactivate)
onBeforeUnmount(deactivate)
const canAutoSave = computed(() => !props.archiveHoldingId && props.initialAction?.kind !== 'dca-remove')
const state = computed(() => session.value?.state)
const cashAccount = ref<string | null>(null), buyBusy = ref(false)
const cashAccounts = useCashAccounts(props.transport, false)
const pendingBuy = computed(() => unresolvedMutations.size ? draftMemory.get(pendingBuyKey(props.module)) as BuyEntry | undefined : undefined)
const buyHolding = computed(() => props.initialAction?.kind === 'holding-edit' ? props.initialAction.holdingId : undefined)
const nonDefaultBondPurchase = computed(() => {
  const change = state.value?.draft.changes[0]
  return props.module === 'bond' && change?.operation === 'CREATE' && 'quantity' in change
    && (change.bank_code ?? defaultBondBank) !== defaultBondBank
})
const purchaseEligible = computed(() => {
  const action = props.initialAction, draft = state.value?.draft
  if (props.module === 'cash' || props.archiveHoldingId || props.alternateTitle || state.value?.saved) return false
  if (action?.kind === 'holding-add') return !nonDefaultBondPurchase.value
  return action?.kind === 'holding-edit' && (props.module !== 'bond' || draft?.changes.some(change =>
    state.value?.entryInputs[identity(change)]?.kind === 'BOND_TOPUP'))
})
const purchase = computed<BuyEntry | undefined>(() => {
  const pending = pendingBuy.value
  if (!cashAccount.value || (!purchaseEligible.value && !(pending && pending.holding === buyHolding.value))) return undefined
  const draft = state.value?.draft, change = draft?.changes[0]
  const entry = change && state.value?.entryInputs[identity(change)]
  const bond = change && 'quantity' in change ? change : null
  return {
    account: cashAccount.value, holding: buyHolding.value,
    code: change && ('fund_code' in change ? change.fund_code : 'bond_code' in change ? change.bond_code : undefined),
    bucket: change && 'bucket' in change ? change.bucket ?? undefined : undefined,
    day: entry && 'settlementDate' in entry ? entry.settlementDate || draft?.as_of : draft?.as_of,
    units: entry?.kind === 'BOND_TOPUP' ? entry.addedUnits :
      bond?.quantity.basis === 'UNITS_CONVERSION' ? bond.quantity.original_units.value : undefined,
    amount: entry?.kind === 'BOND_TOPUP' ? entry.tradeTotal : bond?.total_cost.value,
  }
})
watch(() => [props.modelValue, props.initialAction, props.alternateTitle, props.module] as const, ([open]) => {
  const pending = pendingBuy.value
  cashAccount.value = open && !props.alternateTitle && pending && pending.holding === buyHolding.value &&
    (props.initialAction?.kind === 'holding-add' || props.initialAction?.kind === 'holding-edit') ? pending.account : null
}, { immediate: true })
watch(() => props.modelValue && purchaseEligible.value, enabled => {
  if (enabled) void cashAccounts.refresh()
}, { immediate: true })
watch(() => api.state.sessionEpoch, () => { cashAccount.value = null }, { flush: 'sync' })
watch(() => state.value?.preview, preview => {
  if (preview && props.modelValue && !savingFromBackdrop.value) {
    previewElement.value?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
  }
}, { flush: 'post' })
const busy = computed(() => props.alternateTitle ? !!props.alternateBusy : !!state.value?.busy || savingFromBackdrop.value || buyBusy.value)
const lastConfirmation = computed(() => state.value?.saved ?? state.value?.context?.last_confirmation)
const datedId = computed(() => (props.module === 'gold' || props.module === 'equity') && props.initialAction?.kind === 'holding-edit'
  ? props.initialAction.holdingId : null)
const removePlan = computed(() => {
  const action = props.initialAction
  return action?.kind === 'dca-remove' ? state.value?.context?.dca_plans?.find(plan => plan.plan_id === action.planId) : undefined
})
const cashEntry = computed(() => props.module === 'cash' && props.initialAction?.kind === 'holding-add')
const cashModal = computed(() => props.module === 'cash' &&
  (props.initialAction?.kind === 'holding-add' || props.initialAction?.kind === 'holding-edit'))
const bondEditDates = computed(() => props.module === 'bond' && props.initialAction?.kind === 'holding-edit')
const compactEntry = computed(() => !!props.initialAction && (props.module === 'equity' || props.module === 'gold'
  || cashModal.value || (props.module === 'bond' && props.initialAction.kind === 'holding-add')) || !!props.archiveHoldingId)
const drawerSize = computed(() => {
  if (cashModal.value) return 'var(--asset-form-modal-width)'
  if (compactEntry.value || bondEditDates.value || props.alternateTitle) return 'var(--asset-form-width)'
  return 'min(860px, calc(100vw - 48px))'
})
const cashConfirmationDates = computed(() => props.module === 'cash' && !cashEntry.value && !props.archiveHoldingId)
const groupedEntryDates = computed(() => compactEntry.value || bondEditDates.value || cashConfirmationDates.value)
const basis = ref<string | null>(null)
const fundingOptions = computed(() => {
  const draft = state.value?.draft, context = state.value?.context, options = context?.funding_options
  if (!draft || !context || draft.module === 'cash' || !draft.changes.length || !options) return []
  const choices: { label: string; source: NonNullable<typeof draft.funding_source> }[] = []
  if (options.baseline_date && draft.as_of <= options.baseline_date) {
    choices.push({ label: `补录期初持仓（现金基线 ${options.baseline_date}）`, source: { kind: 'HISTORICAL' } })
  }
  if (options.anchor?.as_of === draft.as_of) {
    choices.push({ label: `与 ${options.anchor.as_of} 余额校对对账`, source: { kind: 'HISTORICAL', anchor_id: options.anchor.id } })
  }
  const change = draft.changes[0]
  if (draft.changes.length === 1 && change && 'holding_id' in change) {
    const code = 'fund_code' in change ? change.fund_code : context.holdings?.find(row => row.holding_id === change.holding_id)?.fund_code
    for (const row of options.pending) if (row.code === code && row.date <= draft.as_of) {
      choices.push({ label: `待结算定投资金 · ${row.date} · ${centsText(BigInt(row.amount_minor))} 元`,
        source: { kind: 'PENDING_INVESTMENT', simulation_id: row.id } })
    }
    for (const row of options.reserves) if (row.code === code && row.date <= draft.as_of) {
      choices.push({ label: `已扣款定投 · ${row.date} · ${centsText(BigInt(row.amount_minor))} 元`,
        source: { kind: 'DCA_RESERVE', deduction_id: row.id } })
    }
  }
  return choices
})
function fundingKey(source: unknown) { return source ? JSON.stringify(source) : '' }
function selectFunding(event: Event) {
  const key = (event.target as HTMLSelectElement).value
  const selected = fundingOptions.value.find(item => fundingKey(item.source) === key)
  session.value?.edit(draft => {
    if (selected) draft.funding_source = selected.source
    else delete draft.funding_source
  }, true)
}
const dateReload = ref(0)
function useLatest() { session.value?.useLatestBaseline(); dateReload.value++ }
const datedEntry = computed(() => {
  const entry = datedId.value ? state.value?.entryInputs[datedId.value] : null
  return entry?.kind === 'FUND_REPORTED_VALUE' ? entry : null
})
function setBasis(hash: string | null, transit?: InTransit) {
  basis.value = hash
  const change = state.value?.draft.changes[0]
  if (hash && transit && change && 'in_transit' in change && JSON.stringify(change.in_transit) !== JSON.stringify(transit)
      && state.value?.phase === 'editing') {
    change.in_transit = copy(transit)
    session.value?.changed()
  }
}
function changeDate(event: Event) {
  const day = (event.target as HTMLInputElement).value, target = session.value
  if (!target || day === target.state.draft.as_of) return
  target.edit(draft => {
    draft.as_of = day
    delete draft.funding_source
    if (!datedId.value) return
    basis.value = null
    const change = draft.changes[0]
    if (change && 'units' in change) change.units.value = ''
    target.state.entryInputs[datedId.value] = { kind: 'FUND_REPORTED_VALUE', reportedValue: '', reportedProfit: '' }
  }, true)
}
function useValues(units: string, market: string, profit: string, nav: string | null) {
  const target = session.value, change = target?.state.draft.changes[0]
  if (locked.value || !target || !change || !('units' in change) || !datedEntry.value) return
  change.units.value = units
  Object.assign(datedEntry.value, { reportedValue: market, reportedProfit: profit, navDate: nav ?? '' })
  target.changed(true)
}
function prepare() {
  if (datedId.value && !basis.value) return
  return session.value?.preparePreview(datedId.value ? basis.value! : undefined)
}
function isBackdrop(event: MouseEvent) {
  return event.target instanceof HTMLElement && event.target.classList.contains('asset-form-backdrop')
}
function startBackdrop(event: MouseEvent) { startedOnBackdrop = isBackdrop(event) }
watch(() => props.modelValue, open => {
  if (active && open) returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
}, { immediate: true })
function restoreFocus() {
  if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true })
  returnFocus = null
  emit('closed')
}
function cancelReview() {
  dismissedPreview = state.value?.preview ?? null
  closeAfterReview.value = false
  session.value?.cancelHighImpact()
}
async function saveOnBackdrop(event: MouseEvent) {
  const startedHere = startedOnBackdrop ?? (event.detail === 0)
  startedOnBackdrop = null
  if (!startedHere || !isBackdrop(event) || !props.modelValue || savingFromBackdrop.value) return
  if (props.alternateTitle || purchase.value) {
    if (!busy.value) emit('update:modelValue', false)
    return
  }
  const current = session.value
  if (!current || current.state.busy || current.state.phase === 'high-impact') return
  const localErrors = Object.keys(current.state.entryErrors).length > 0 ||
    current.state.draft.changes.some(change => 'amount' in change && cents(change.amount.value) === null)
  if (!canAutoSave.value || current.state.saved || !current.state.userEdited || locked.value || !current.state.context
      || !focusedDraftAvailable.value || !purchaseReady.value || (datedId.value && !basis.value)
      || (current.state.preview && current.state.preview === dismissedPreview)
      || (!current.state.preview && (current.state.message || localErrors || !formElement.value?.checkValidity()))) {
    emit('update:modelValue', false)
    return
  }
  savingFromBackdrop.value = true
  try {
    if (!current.state.preview) await prepare()
    if (session.value !== current || !props.modelValue || !current.state.preview) return
    await current.requestSave()
    if (session.value !== current) return
    if (current.state.saved) emit('update:modelValue', false)
    else closeAfterReview.value = state.value?.phase === 'high-impact'
  } finally { savingFromBackdrop.value = false }
}
const current = computed(() => state.value?.context ? facts(state.value.context) : [])
const managedBond = computed(() => {
  const action = props.initialAction
  if (props.module !== 'bond' || action?.kind !== 'holding-edit') return undefined
  return current.value.find(row => row.holding_id === action.holdingId)
})
const needsBondQuotes = computed(() => props.modelValue && typeof managedBond.value?.bond_code === 'string'
  && !bondShortName(managedBond.value))
const managedBank = computed(() => bondBankCode(managedBond.value?.bank_code))
const bondQuotes = useResource(() => needsBondQuotes.value ? readBankQuotes(props.transport, managedBank.value) : Promise.resolve(null),
  { key: () => needsBondQuotes.value ? `bonds:bank-quotes:${managedBank.value}` : 'bonds:drawer-idle', transport: props.transport }, { immediate: false })

function bondShortName(row: Fact) {
  if (typeof row.bond_code !== 'string') return undefined
  return props.bondNames?.get(row.bond_code)?.trim()
    || (typeof row.bond_name === 'string' ? row.bond_name.trim() : undefined)
}
const eligibleDcaHoldings = computed(() => current.value.filter(row => !row.archived && row.holding_id &&
  !state.value?.context?.dca_plans?.some(plan => plan.holding_id === row.holding_id || plan.fund_code === row.fund_code)))
watch(() => state.value?.draft.dca_changes[0]?.holding_id, draftId => {
  selectedDcaHolding.value = draftId ?? ''
})
const titles = { equity: '股票', gold: '黄金', bond: '债券', cash: '现金' }
const actionTitles = { 'holding-add': '添加持仓', 'holding-edit': '修改持仓', 'dca-add': '添加定投', 'dca-edit': '修改定投', 'dca-remove': '删除定投计划' }
function pendingButtonLabel(operation: PendingManualOperation): string {
  return operation.kind === 'archive' ? '返回归档操作查询结果' : operation.kind === 'confirmation'
    ? '返回人工确认操作查询结果' : `返回${actionTitles[operation.kind]}操作查询结果`
}
const cashNames = { EMERGENCY: '现金余额（旧记录）', INVESTMENT: '现金余额', PENDING_ALLOCATION: '待分配现金（旧记录）', FIXED_EXPENSE: '固定支出' }
const addCashNames = { INVESTMENT: '现金余额', FIXED_EXPENSE: '固定支出' }
const locked = computed(() => blockedAction.value || !!state.value?.busy || !!session.value?.hasOtherPending || ['uncertain', 'saved'].includes(state.value?.phase ?? ''))
function purchased(id: string, generation: number) {
  emit('purchased', id, generation)
  emit('update:modelValue', false)
}
const purchaseReady = computed(() => state.value?.draft.dca_changes.every(plan => plan.purchase_terms === undefined || !('error' in quotePurchase(plan.amount.value, plan.purchase_terms))) ?? true)
const dcaTargetUnavailable = computed(() => props.initialAction?.kind === 'dca-add' && !!state.value?.draft.dca_changes[0] &&
  !!state.value.draft.dca_changes[0].holding_id &&
  !eligibleDcaHoldings.value.some(row => row.holding_id === state.value?.draft.dca_changes[0]?.holding_id))
const focusedDraftAvailable = computed(() => {
  const action = props.initialAction, value = state.value
  if (props.archiveHoldingId) return !!value?.context?.base_revisions[props.archiveHoldingId]
    && current.value.some(row => rowId(row) === props.archiveHoldingId && !row.archived)
  if (!action) return true
  if (!value?.context || value.phase === 'conflict') return false
  if (action.kind === 'holding-add') return value.draft.changes.length === 1 && value.draft.changes[0]?.operation === 'CREATE'
  if (action.kind === 'holding-edit') return value.draft.changes.length === 1 && value.draft.changes[0]?.operation === 'REVISE' &&
    identity(value.draft.changes[0]) === action.holdingId && current.value.some(row => rowId(row) === action.holdingId && !row.archived)
  if (action.kind === 'dca-add') return value.draft.dca_changes.length === 1 && value.draft.dca_changes[0]?.operation === 'CREATE' &&
    (value.draft.dca_changes[0].holding_id
      ? value.draft.dca_changes[0].holding_id === selectedDcaHolding.value &&
        eligibleDcaHoldings.value.some(row => row.holding_id === selectedDcaHolding.value)
      : !!value.draft.dca_changes[0].fund_code && /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(value.draft.dca_changes[0].fund_code) &&
        !value.context.dca_plans?.some(plan => plan.fund_code === value.draft.dca_changes[0]?.fund_code))
  if (action.kind === 'dca-remove') return value.draft.dca_changes[0]?.operation === 'REMOVE'
    && !!removePlan.value && !!value.context.base_revisions[action.planId]
  if (!('holdingId' in action)) return false
  return value.draft.dca_changes.length === 1 && value.draft.dca_changes[0]?.operation === 'REVISE' &&
    dcaIdentity(value.draft.dca_changes[0]) === action.holdingId &&
    !!value.context.dca_plans?.some(plan => (plan.holding_id ?? plan.plan_id) === action.holdingId &&
      (!plan.holding_id || current.value.some(row => row.holding_id === action.holdingId && !row.archived)))
})
function today() { const date = new Date(); return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}` }
function applyAction(target: ManualSession, action: ManualAction) {
  if (action.kind === 'holding-add') {
    const id = crypto.randomUUID()
    if (props.module === 'cash') target.addCash(id, 'INVESTMENT')
    else if (props.module === 'bond') target.addBondFromTrade(id)
    else target.addFundFromReportedValue(id)
  } else if (action.kind === 'holding-edit') {
    if (props.module === 'bond') target.selectBondTopup(action.holdingId)
    else target.selectCurrent(action.holdingId)
  }
  else if (action.kind === 'dca-edit') {
    if (!target.state.context?.dca_plans?.some(plan => (plan.holding_id ?? plan.plan_id) === action.holdingId)) throw new Error('Plan is unavailable')
    target.selectDca(action.holdingId)
  } else if (action.kind === 'dca-remove') {
    if (!target.state.context?.dca_plans?.some(plan => plan.plan_id === action.planId)) throw new Error('Plan is unavailable')
    target.edit(draft => { draft.dca_changes = [{ operation: 'REMOVE', plan_id: action.planId }] })
  }
}
function changeDcaHolding(event: Event) {
  const id = (event.target as HTMLSelectElement).value
  if (state.value?.draft.dca_changes[0]?.operation !== 'CREATE' || !session.value) return
  if (id && !eligibleDcaHoldings.value.some(row => row.holding_id === id)) return
  const old = state.value.draft.dca_changes[0]
  const fields = old ? { amount: copy(old.amount), frequency: copy(old.frequency), active: old.active,
    effective_date: old.effective_date, ...(old.purchase_terms ? { purchase_terms: copy(old.purchase_terms) } : {}) } : null
  if (old) session.value.remove(dcaIdentity(old))
  if (id) session.value.selectDca(id)
  else session.value.addIndependentDca(crypto.randomUUID())
  if (fields) session.value.edit(draft => Object.assign(draft.dca_changes[0]!, fields), true)
  selectedDcaHolding.value = id
}
function seedAction(next: ManualSession) {
  const action = props.initialAction, draft = next.state.draft
  if (!action || !next.state.context || next.state.phase !== 'editing' || next.hasOtherPending) return
  selectedDcaHolding.value = draft.dca_changes[0]?.holding_id ?? ''
  if (props.archiveHoldingId || draft.changes.length || draft.carry_forward.length || draft.dca_changes.length) return
  try {
    if (action.kind === 'dca-add') {
      next.addIndependentDca(crypto.randomUUID())
    }
    else applyAction(next, action)
  } catch { next.state.message = '所选记录已变化，请重新读取页面后再操作。' }
}
async function retryBlockedAction() {
  const next = session.value
  if (!blockedAction.value || !next || !props.modelValue) return
  if (next.hasOtherPending) { next.state.message = '原操作的保存结果仍未确认，请先返回原操作查询结果。'; return }
  next.state.message = ''
  await next.load()
  if (session.value !== next || !props.modelValue || next.hasOtherPending || next.state.message || next.state.phase !== 'editing') return
  blockedAction.value = false
  seedAction(next)
}
watch(() => [props.modelValue, props.module, props.period, props.archiveHoldingId, props.initialAction, props.alternateTitle] as const, async ([open]) => {
  if (!open || props.alternateTitle) return
  blockedAction.value = false
  closeAfterReview.value = false
  dismissedPreview = null
  basis.value = null
  const action = props.initialAction
  const draftScope = action ? `${action.kind}:${'planId' in action ? action.planId : 'holdingId' in action ? action.holdingId : 'new'}` : undefined
  const next = new ManualSession(props.transport, { module: props.module, period: props.period,
    asOf: props.asOf ?? today(), archiveHoldingId: props.archiveHoldingId, draftScope })
  session.value = next; await next.load()
  if (session.value !== next || !props.modelValue || props.alternateTitle) return
  if (next.hasOtherPending) {
    blockedAction.value = true
    next.state.message = '本模块本月另有保存结果未确认。请返回原操作查询结果，完成后点击重新读取当前操作。'
    return
  }
  seedAction(next)
}, { immediate: true })
watch(() => state.value?.saved?.id, id => {
  const saved = state.value?.saved
  if (!id || !saved || !state.value) return
  const affected = [...state.value.draft.changes.map(change => labels.value[identity(change)] ?? identity(change)),
    ...state.value.draft.dca_changes.map(plan => labels.value[dcaIdentity(plan)] ?? dcaCode(plan))].filter(Boolean)
  if (!saved.historical_only) emit('recorded', { ...saved, description: `${drawerTitle.value}${affected.length ? ` · ${[...new Set(affected)].join('、')}` : ''}` })
  emit('saved', id)
  if (closeAfterReview.value) {
    closeAfterReview.value = false
    emit('update:modelValue', false)
  }
})
function rowId(row: Fact) { return row.holding_id ?? row.position_id ?? '' }
function rowTitle(row: Fact, showBank = true) {
  if (props.module === 'bond' && typeof row.bond_code === 'string') {
    const code = row.bond_code
    const name = bondShortName(row) || bondQuotes.value.value?.data.find(quote => quote.instrument_code === code)?.name.trim()
    const label = name && name !== code ? `${name} ${code}` : code
    return showBank ? `${label} · ${bondBanks[bondBankCode(row.bank_code)]}` : label
  }
  return String(row.fund_code ?? row.bond_code ?? row.storage_label ?? cashNames[row.cash_kind as CashKind] ?? rowId(row))
}
function dcaHoldingLabel(row: Fact) {
  const code = rowTitle(row)
  return `${goldIdentity(code)?.name ?? holdingFundName(code)} · ${code}`
}
const drawerTitle = computed(() => {
  const action = props.initialAction
  if (managedBond.value) return `债券 · ${rowTitle(managedBond.value, false)}`
  if (datedId.value) return `${titles[props.module]} · 校对持仓`
  if (props.module === 'cash' && action?.kind === 'holding-edit') {
    const row = current.value.find(item => rowId(item) === action.holdingId)
    const name = row ? cashNames[row.cash_kind as CashKind] : undefined
    return `现金 · 修改${name ?? '现金明细'}`
  }
  if (cashEntry.value) return '添加现金账户'
  if (props.archiveHoldingId) return props.module === 'cash' ? '删除现金账户' : '删除已清仓持仓'
  if (action?.kind === 'dca-remove') return '删除定投计划'
  const title = action ? actionTitles[action.kind] : '人工确认'
  return `${titles[props.module]} · ${title}`
})
const labels = computed<Record<string, string>>(() => {
  const result = Object.fromEntries(current.value.map(row => [rowId(row), rowTitle(row)]))
  for (const change of state.value?.draft.changes ?? []) if (change.operation === 'CREATE') {
    result[identity(change)] = 'fund_code' in change ? change.fund_code || '新增基金' : 'bond_code' in change
      ? change.bond_code || '新增债券' : 'cash_kind' in change && change.cash_kind ? cashNames[change.cash_kind] : '新增事实'
  }
  for (const plan of state.value?.context?.dca_plans ?? []) result[plan.plan_id] = plan.fund_code
  for (const plan of state.value?.draft.dca_changes ?? []) if (plan.plan_id && plan.operation === 'CREATE') result[plan.plan_id] = plan.fund_code || '新增基金'
  return result
})
function amount(value: unknown) { const row = value as { value?: string; unit?: string } | null; return row?.value ? `${row.value} ${row.unit === 'CNY' ? '元' : '份'}` : '未提供' }
function balance(row: Fact) { return row.units ?? row.amount ?? (row.quantity as { face_amount?: unknown } | undefined)?.face_amount }
function economic(row: Fact): Record<string, unknown> {
  const keys = props.module === 'cash' ? ['amount', 'intended_asset', 'currency', 'cash_kind', 'storage_label', 'planned_use'] : props.module === 'bond' ? ['quantity', 'total_cost', 'purchase_lots', 'bank_code'] : ['units', 'total_cost', 'in_transit']
  return Object.fromEntries(keys.map(key => [key, row[key] === undefined ? null : copy(row[key])]))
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
  const dca = state.value.draft.dca_changes.map(plan => ({ holding_id: plan.holding_id, plan_id: plan.plan_id, operation: plan.operation,
    old: state.value!.latestContext!.dca_plans?.find(row => (plan.plan_id ? row.plan_id : row.holding_id) === dcaIdentity(plan)) ?? null,
    new: { ...plan } as Record<string, unknown> }))
  for (const carry of state.value.draft.carry_forward) {
    if (!('include_dca' in carry) || !carry.include_dca) continue
    const plan = state.value.context?.dca_plans?.find(row => row.holding_id === carry.holding_id)
    dca.push({ holding_id: carry.holding_id, plan_id: undefined, operation: 'REVISE',
      old: state.value.latestContext.dca_plans?.find(row => row.holding_id === carry.holding_id) ?? null,
      new: plan ? copy(plan) : {} })
  }
  return { [props.module === 'cash' ? 'cash_positions' : 'holdings']: changes, dca_plans: dca }
})
function add() { applyAction(session.value!, { kind: 'holding-add' }) }
function addCash(kind: keyof typeof addCashNames) { session.value!.addCash(crypto.randomUUID(), kind) }
function kind(id: string): CashKind | undefined { return current.value.find(row => rowId(row) === id)?.cash_kind as CashKind | undefined }
function dcaCode(plan: DcaChange): string {
  const created = state.value?.draft.changes.find(row => 'holding_id' in row && row.holding_id === plan.holding_id && 'fund_code' in row)
  return plan.fund_code ?? String(state.value?.context?.dca_plans?.find(row => dcaIdentity(plan) === (row.holding_id ?? row.plan_id))?.fund_code
    ?? (created && 'fund_code' in created ? created.fund_code : undefined)
    ?? current.value.find(row => row.holding_id === plan.holding_id)?.fund_code ?? '')
}
function editDcaCode(plan: DcaChange, event: Event) {
  if (!plan.plan_id || plan.operation !== 'CREATE') return
  const input = event.target as HTMLInputElement
  input.value = input.value.trim().toUpperCase()
  plan.fund_code = input.value
  session.value?.changed(true)
}
</script>

<template>
  <div @mousedown="startBackdrop" @click="saveOnBackdrop">
  <CommandDrawer :model-value="modelValue" :title="alternateTitle ?? drawerTitle" modal-class="asset-form-backdrop" :with-header="false"
    :size="drawerSize" :class="{ 'compact-entry-drawer': compactEntry || alternateTitle, 'asset-form-modal': cashModal, 'bond-edit-drawer': bondEditDates }" :close-on-click-modal="false" :busy="busy"
    :before-close="done => { if (!busy) done() }"
    @close="emit('update:modelValue', false)" @closed="restoreFocus" class="manual-drawer">
    <slot name="actions" :disabled="busy || !!pendingBuy || (!alternateTitle && (state?.phase === 'high-impact' || state?.phase === 'uncertain'))" />
    <slot v-if="alternateTitle" name="alternate" />
    <div v-else-if="state && session" class="manual-form-panel asset-form-panel" :class="{ 'bond-edit-panel': bondEditDates }">
      <InvestmentSettlementForm v-if="purchase && module !== 'cash'" :module="module" :transport="transport" :purchase="purchase"
        @busy-change="buyBusy = $event" @saved="purchased" />
      <template v-else>
      <p v-if="!initialAction && !archiveHoldingId" class="manual-note">仅确认本模块账户事实。沿用、编辑与预览均不会自动更新事实或其他模块的日期。</p>
      <label v-if="showPeriodSelector && !archiveHoldingId && (!groupedEntryDates || (state.saved && !cashEntry))" class="manual-date">确认月份
        <input :value="period" type="month" aria-label="确认月份" :disabled="locked" @change="emit('update:period', ($event.target as HTMLInputElement).value)">
      </label>
      <p v-if="!initialAction && !archiveHoldingId">上次确认：{{ lastConfirmation?.confirmed_at ?? '尚无记录' }}；事实截至：{{ lastConfirmation?.as_of_date ?? '尚无记录' }}。</p>
      <details v-if="!initialAction && !archiveHoldingId"><summary>上月（{{ state.context?.previous_period ?? '尚无记录' }}）已确认值</summary>
        <p v-if="!state.context?.previous_period_facts.length">尚无上月确认记录。</p>
        <ul><li v-for="row in state.context?.previous_period_facts" :key="rowId(row)">{{ rowTitle(row) }} · {{ amount(balance(row)) }} · 截至 {{ row.as_of_date }}</li></ul>
      </details>
      <p v-if="state.message" :role="state.phase === 'saved' ? 'status' : 'alert'" :class="state.phase === 'saved' ? 'manual-success' : 'manual-message'">{{ state.message }}</p>
      <button v-if="blockedAction && session.otherPendingOperation" type="button" :disabled="state.busy"
        @click="emit('resume-pending', session.otherPendingOperation!)">{{ pendingButtonLabel(session.otherPendingOperation) }}</button>
      <button v-if="blockedAction" type="button" :disabled="state.busy" @click="retryBlockedAction">重新读取当前操作</button>
      <p v-if="(archiveHoldingId || initialAction?.kind === 'holding-edit' || initialAction?.kind === 'dca-edit' || initialAction?.kind === 'dca-remove') && state.phase === 'editing' &&
        state.context && !focusedDraftAvailable && !state.message && !session.hasOtherPending" class="manual-message" role="alert">
        所选记录已变化，请刷新页面后重新操作。
      </p>
      <p v-if="state.saved">本次确认：{{ state.saved.confirmed_at }}；事实截至 {{ state.saved.as_of_date }}。</p>
      <form v-if="!state.saved" :id="formId" ref="formElement" @submit.prevent="prepare">
        <fieldset :disabled="locked" :aria-label="!initialAction && !archiveHoldingId ? `本次 ${period} 确认` : undefined">
          <p v-if="cashEntry" class="manual-note">余额日期 {{ state.draft.as_of }}</p>
          <div v-else-if="!archiveHoldingId && initialAction?.kind !== 'dca-remove'" :class="{ 'entry-dates': groupedEntryDates, 'bond-edit-dates': bondEditDates, 'cash-confirmation-dates': cashConfirmationDates }">
            <label v-if="groupedEntryDates && showPeriodSelector" class="manual-date">确认月份
              <input :value="period" type="month" aria-label="确认月份" @change="emit('update:period', ($event.target as HTMLInputElement).value)">
            </label>
            <label class="manual-date"><span>{{ datedId ? '校对日期' : initialAction ? '事实截至日期' : '本模块事实截至日期' }}
              <small v-if="initialAction?.kind === 'holding-edit' && labels[initialAction.holdingId]"> · {{ labels[initialAction.holdingId] }}</small></span>
              <input :value="state.draft.as_of" type="date" :aria-label="datedId ? '校对日期' : '本模块事实截至日期'" required @input="changeDate">
            </label>
          </div>
          <CashCutoffNotice v-if="cashConfirmationDates" />
          <template v-if="archiveHoldingId">
            <p v-if="labels[archiveHoldingId]">{{ labels[archiveHoldingId] }}</p>
            <p class="manual-note">{{ module === 'cash' ? '归档零余额账户，保留账本和历史校对。' : '归档清仓持仓，保留历史持仓和成交。' }}</p>
          </template>
          <template v-else-if="initialAction?.kind === 'dca-remove'">
            <p>{{ removePlan?.fund_code }}</p>
            <p class="manual-note">删除后停止未来定投安排，已记录的扣款和待核验申请可继续处理。</p>
          </template>
          <template v-else>
            <div v-if="initialAction?.kind === 'dca-add'" class="manual-dca-select">
              <label class="manual-date">基金来源
                <select :value="selectedDcaHolding" aria-label="基金来源" @change="changeDcaHolding">
                  <option value="">输入基金代码</option>
                  <option v-for="row in eligibleDcaHoldings" :key="rowId(row)" :value="rowId(row)">{{ dcaHoldingLabel(row) }}</option>
                </select>
              </label>
              <p v-if="dcaTargetUnavailable" class="manual-message">原持仓的定投状态已变化，请重新选择基金后预览。</p>
            </div>
            <template v-if="!initialAction">
            <section v-for="row in current" :key="rowId(row)" class="manual-fact-card" :aria-label="rowTitle(row)">
              <h3>{{ rowTitle(row) }} <span v-if="row.archived" class="manual-note">已归档 · 只读</span></h3>
              <p>已确认值：{{ amount(balance(row)) }}<span v-if="row.total_cost">；总成本 {{ amount(row.total_cost) }}</span> · 截至 {{ row.as_of_date }}</p>
              <div v-if="!row.archived" class="manual-actions">
                <button type="button" @click="session.selectCurrent(rowId(row))">编辑事实</button>
                <button v-if="state.context?.carry_forward_candidates.some(item => (item.holding_id ?? item.position_id) === rowId(row))" type="button" @click="session.carry(rowId(row))">沿用为草稿</button>
                <button v-if="module === 'equity' || module === 'gold'" type="button" @click="session.selectDca(rowId(row))">编辑定投计划</button>
                <button v-if="module === 'equity' || module === 'gold'" type="button" @click="emit('archive-request', rowId(row))">归档</button>
              </div>
            </section>
            <div class="manual-actions"><button v-if="module !== 'cash'" type="button" @click="add()">{{ module === 'bond' ? '新增债券事实' : '新增基金事实' }}</button>
              <template v-else><button v-for="(name, key) in addCashNames" :key="key" type="button" @click="addCash(key)">新增{{ name }}</button></template>
            </div>
            <section v-for="carry in state.draft.carry_forward" :key="identity(carry)" class="manual-draft-card">
              <h3>{{ current.find(row => rowId(row) === identity(carry)) ? rowTitle(current.find(row => rowId(row) === identity(carry))!) : identity(carry) }} · 沿用草稿</h3>
              <p>未保存，事实与确认日期未更新。</p>
              <label v-if="'include_dca' in carry && state.context?.carry_forward_candidates.find(item => item.holding_id === carry.holding_id)?.include_dca_available"><input v-model="carry.include_dca" type="checkbox" @change="session.changed(true)">同时沿用当前定投计划</label>
              <button type="button" @click="session.selectCurrent(identity(carry))">改为编辑</button><button type="button" @click="session.remove(identity(carry))">移出本次草稿</button>
            </section>
            </template>
            <section v-for="change in state.draft.changes" :key="identity(change)" class="manual-draft-card"
              :aria-label="initialAction?.kind === 'holding-edit' ? labels[identity(change)] : undefined">
              <h3 v-if="!initialAction">未保存草稿 · {{ change.operation === 'CREATE' ? '新增' : '修订' }}</h3>
              <button v-if="module === 'bond' && state.entryInputs[identity(change)]?.kind === 'BOND_TOPUP'"
                type="button" class="bond-correction" @click="session.selectCurrent(identity(change))">补录历史批次 / 余额纠错</button>
              <ManualFactFields :as-of="state.draft.as_of" :change="change" :module="module" :cash-entry="cashEntry" :cash-kind="kind(identity(change))" :show-transit="initialAction?.kind !== 'holding-edit'"
                :entry="state.entryInputs[identity(change)]" :show-errors="state.entryValidationAttempted" @edited="session.changed(true)" />
              <button v-if="!initialAction && (module === 'equity' || module === 'gold')" type="button" @click="session.selectDca(identity(change))">编辑定投计划</button>
              <button v-if="!initialAction" type="button" @click="session.remove(identity(change))">移出本次草稿</button>
            </section>
            <label v-if="fundingOptions.length && !purchase" class="manual-date">持仓成本资金来源
              <select aria-label="持仓成本资金来源" :value="fundingKey(state.draft.funding_source)" @change="selectFunding">
                <option value="">请选择资金来源</option>
                <option v-for="option in fundingOptions" :key="fundingKey(option.source)" :value="fundingKey(option.source)">{{ option.label }}</option>
              </select>
            </label>
            <section v-for="plan in state.draft.dca_changes.filter(plan => plan.operation !== 'REMOVE')" :key="dcaIdentity(plan)" class="manual-draft-card manual-fields"
              :aria-label="initialAction ? labels[dcaIdentity(plan)] : undefined">
              <h3 v-if="!initialAction && (plan.operation === 'REVISE' || plan.holding_id)">{{ labels[dcaIdentity(plan)] }} · 当前定投计划 · 未保存</h3>
              <p v-if="!initialAction && !archiveHoldingId" class="manual-note">记录当前计划，不记录逐笔成交，不改变策略目标。</p>
              <label v-if="plan.plan_id && plan.operation === 'CREATE'">基金代码<input :value="plan.fund_code" aria-label="定投基金代码" placeholder="如 050025" maxlength="32" required @input="editDcaCode(plan, $event)"></label>
              <p v-if="module === 'equity' && plan.plan_id && plan.operation === 'CREATE' && holdingFundName(plan.fund_code) !== '名称未提供'" class="manual-note">{{ holdingFundName(plan.fund_code) }}</p>
              <label><span>计划生效日期<small v-if="initialAction?.kind === 'dca-edit'"> · {{ labels[dcaIdentity(plan)] }}</small></span>
                <input v-model="plan.effective_date" type="date" aria-label="计划生效日期" required @input="session.changed(true)"></label>
              <label>当前定投金额（元）<input v-model="plan.amount.value" aria-label="当前定投金额（元）" placeholder="如 500.00" inputmode="decimal" required @input="session.changed(true)"></label>
              <label>当前定投频率<select v-model="plan.frequency.kind" aria-label="当前定投频率" @change="session.changed(true)"><option value="DAILY">每日（自然日）</option><option value="WORKDAY">每个申购开放日</option><option value="WEEKLY">每周</option><option value="MONTHLY">每月</option></select></label>
              <p v-if="module === 'gold'" class="manual-note">{{ goldIdentity(dcaCode(plan))?.name ?? '名称未提供' }} · {{ goldIdentity(dcaCode(plan))?.category ?? '分类待核验' }}</p>
              <GoldNameSource v-if="module === 'gold'" :code="dcaCode(plan)" />
              <DcaPurchaseFields :plan="plan" :code="dcaCode(plan)" :transport="transport" @edited="session.changed(true)" />
              <label><input v-model="plan.active" type="checkbox" aria-label="启用当前定投计划" @change="session.changed(true)">启用当前定投计划</label>
            </section>
          </template>
        </fieldset>
      </form>
      </template>
      <div v-if="purchaseEligible || purchase" class="manual-fields cash-purchase-source">
        <CashAccountSelect v-model="cashAccount" label="扣款现金账户" empty="不从现金账户扣款"
          :accounts="cashAccounts.value.value?.accounts ?? []" :disabled="locked || buyBusy || !!pendingBuy || cashAccounts.busy.value" />
        <p v-if="!purchase && datedId && cashAccounts.value.value?.accounts.length" class="manual-note">选择扣款账户后可登记本次加仓的实际成交。</p>
        <p v-if="cashAccounts.error.value" class="manual-note">现金账户读取失败。<button type="button" @click="cashAccounts.refresh()">重试读取</button></p>
      </div>
      <template v-if="!purchase">
      <div v-if="canAutoSave && !locked && state.phase !== 'high-impact'" class="manual-note">
        修改有效事实后，点击遮罩将自动预览并保存。也可先预览，再确认保存。高影响变更需再次确认。
        <button type="button" :disabled="busy" @click="emit('update:modelValue', false)">取消并关闭</button>
      </div>
      <div v-if="!state.saved" :class="{ 'cash-confirmation-actions': module === 'cash' }">
        <button type="submit" :form="formId" :disabled="locked || !state.context || !focusedDraftAvailable || !purchaseReady || (!!datedId && !basis)" class="manual-primary">预览变更</button>
      </div>
      <section v-if="state.latestContext" class="manual-conflict"><h3>最新事实已变化，草稿未覆盖</h3>
        <ChangePreview :summary="conflictSummary" :labels="labels" title="当前草稿与最新事实比较" />
        <button type="button" :disabled="state.busy" @click="useLatest">保留草稿值，采用最新事实基线重新预览</button>
      </section>
      <button v-else-if="state.phase === 'conflict'" type="button" :disabled="state.busy" @click="session.load()">重试读取最新事实以比较</button>
      <div ref="previewElement" :class="{ 'manual-preview-flow': state.preview }">
        <ChangePreview v-if="state.preview && state.preview.fund_check?.mode !== 'HISTORICAL'" :preview="state.preview" :labels="labels" />
        <div :class="{ 'manual-preview-actions': state.preview }">
          <button v-if="state.phase === 'uncertain'" type="button" :disabled="state.busy" @click="session.retrySave()">{{ state.queryOnly ? '查询保存结果（预览已过期，结果仍未知）' : '查询保存结果，再使用相同操作重试' }}</button>
          <button v-if="state.phase !== 'saved' && (!initialAction || state.preview)" type="button" class="manual-primary" :disabled="!state.preview || locked" @click="session.requestSave()">确认保存</button>
        </div>
      </div>
      <DatedFundCheck v-if="datedId && state.context && datedEntry" :key="datedId" :holding-id="datedId" :as-of="state.draft.as_of"
        :nav-date="datedEntry.navDate" :generation="state.context.data_generation" :reload="dateReload" :transport="transport" :preview="state.preview" :saved="state.saved?.id"
        @basis="setBasis" @use="useValues" />
      <HighImpactDialog v-if="state.phase === 'high-impact' && state.preview" :model-value="true" :preview="state.preview" :labels="labels"
        @cancel="cancelReview" @confirm="session.confirmHighImpact()" />
      </template>
    </div>
  </CommandDrawer>
  </div>
</template>

<style scoped>
.cash-purchase-source { margin-bottom: 12px; }
.bond-edit-panel .bond-edit-dates { max-width: none; margin-inline: 0; gap: 10px 20px; }
.bond-edit-panel fieldset { margin-block: 10px; }
.bond-edit-panel .manual-draft-card { margin-block: 8px; padding-block: 6px; }
.bond-edit-panel .manual-date, .bond-edit-panel :deep(.manual-fields label) { gap: 3px; }
.bond-edit-panel :deep(.manual-fields) { row-gap: 10px; }
.bond-edit-panel .bond-correction {
  margin-bottom: 8px;
  padding: 3px 8px;
  background: transparent;
  color: var(--pam-link);
  font-size: 12px;
}
@media (max-width: 600px) {
  .bond-edit-panel .bond-edit-dates { grid-template-columns: minmax(0, 1fr); }
}
</style>
