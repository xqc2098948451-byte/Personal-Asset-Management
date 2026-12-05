<script setup lang="ts">
import { computed, nextTick, inject, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { onBeforeRouteLeave, routerKey } from 'vue-router'
import { api, ApiError, draftMemory, unresolvedMutations } from '../api/client'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import { amount, explain, label, reason } from '../features/read/format'
import MonthlyIndex from '../features/history/MonthlyIndex.vue'
import PeriodReport from '../features/history/PeriodReport.vue'
import HistorySnapshot from '../features/history/HistorySnapshot.vue'
import { readCommit, readDetail, readIndex, readPreview, validId } from '../features/history/contracts'
import type { Correction, CorrectionRequest, HistoryItem, Mode, Preview } from '../features/history/contracts'
import { itemTitle, months, reportOf, reportPeriodTitle } from '../features/history/presentation'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const category = ref('MONTHLY'), offset = ref(0), chainOffset = ref(0), selected = shallowRef<HistoryItem | null>(null), mode = ref<Mode>('ORIGINAL')
const catalog = useResource(async () => readIndex(await client.request(`/api/v1/history/?limit=50&offset=${offset.value}`)),
  { key: () => `history:catalog:${offset.value}`, transport: client }, { refreshOnKeyChange: false })
const route = (item: HistoryItem) => `/api/v1/history/${item.artifact_kind === 'SNAPSHOT' ? 'snapshots' : 'reports'}/${item.artifact_id}/`
const detail = useResource(async () => {
  const item = selected.value, viewMode = mode.value, ownOffset = chainOffset.value
  if (!item) return null
  return readDetail(await client.request(`${route(item)}?mode=${viewMode}&review=1&amendment_limit=50&amendment_offset=${ownOffset}`), item, viewMode, ownOffset)
}, { key: () => selected.value ? `history:detail:${route(selected.value)}:${mode.value}:${chainOffset.value}` : '', transport: client },
{ immediate: false, refreshOnKeyChange: false })
const data = computed(() => { const value = detail.value.value; return value && selected.value?.artifact_id === value.artifact_id && selected.value.artifact_kind === value.artifact_kind && value.mode === mode.value && value.amendment_pagination.offset === chainOffset.value ? value : null })
const items = computed(() => (catalog.value.value?.data.filter(item => category.value === 'MONTHLY' ? item.artifact_kind === 'SNAPSHOT' : item.report_kind === category.value) ?? [])
  .sort((a,b) => (b.period ?? b.report_end_period ?? '').localeCompare(a.period ?? a.report_end_period ?? '')))
const sheet = ref<HTMLDialogElement>(), sheetNotices = ref<HTMLElement>(), sheetOpen = ref(false), technicalOpen = ref(false)
let startedOnBackdrop: boolean | null = null
function rememberDisclosure(event: Event) {
  technicalOpen.value = (event.currentTarget as HTMLDetailsElement).open
}
async function refocus(selector: string) {
  await nextTick()
  sheet.value?.querySelector<HTMLButtonElement>(selector)?.focus()
}
function periodTitle(item: HistoryItem) {
  if (!item.report_end_period || !item.report_start_period) return itemTitle(item)
  return reportPeriodTitle(item.report_kind!, item.report_start_period, item.report_end_period)
}
function reportTitle(item: HistoryItem) {
  if (item.artifact_kind === 'SNAPSHOT') return `${item.period} · 月度报告`
  return `${item.report_start_period} 至 ${item.report_end_period} · ${item.report_kind === 'ANNUAL' ? '年度报告' : '半年度报告'}`
}
function openSheet() {
  const dialog = sheet.value
  if (dialog?.tagName !== 'DIALOG' || dialog.open) return
  if (typeof dialog.showModal === 'function') dialog.showModal()
  else dialog.open = true
  sheetOpen.value = true
}
function closeSheet() {
  if (mutationBusy.value) return
  sheetOpen.value = false
  if (sheet.value?.close) sheet.value.close()
  else if (sheet.value) sheet.value.open = false
}
function closeOnBackdrop(event: MouseEvent) {
  const startedHere = startedOnBackdrop ?? event.detail === 0
  startedOnBackdrop = null
  const bounds = sheet.value?.getBoundingClientRect()
  if (startedHere && bounds && (event.clientX < bounds.left || event.clientX >= bounds.right ||
    event.clientY < bounds.top || event.clientY >= bounds.bottom)) closeSheet()
}
watch(sheet, () => { sheetOpen.value = false; openSheet() }, { flush:'post' })
function choosePeriod(event: Event) {
  const item = items.value.find(row => row.artifact_id === (event.target as HTMLSelectElement).value)
  if (item) void select(item)
}
const assetNames = { equity: '股票基金', bond: '债券', gold: '黄金基金', cash: '现金余额' }
function changeTone(value: string | null) {
  const sign = Math.sign(Number(value))
  return sign === 1 ? 'positive' : sign === -1 ? 'negative' : undefined
}
const movementNames: Record<string,string> = { SALARY: '工资到账', INCOME: '其他收入', EXPENSE: '实际支出', INVESTMENT_BUY: '投资买入', INVESTMENT_SELL: '投资卖出', BOND_COUPON: '债券票息', BOND_REDEMPTION: '债券还本' }
const report = computed(() => reportOf(data.value)), snapshots = computed(() => data.value ? months(data.value) : [])
const correctionRows = reactive<Correction[]>([{ entity_type: 'cash_position', revision_id: '', field: 'amount_minor' }])
const amendmentIds = ref(['']), correctionReason = ref(''), requiresRecompute = ref(false), includeNew = ref(false), confirmed = ref(false)
const preview = shallowRef<Preview | null>(null), previewRequest = shallowRef<CorrectionRequest | null>(null), mutationBusy = ref(false), mutationError = ref(''), message = ref('')
type Pending = { selected: HistoryItem; path: string; key: string; body: { correction_request: CorrectionRequest; preview: Preview }; uncertain: boolean }
const memoryKey = 'history-unresolved-correction-v1'
function savedPending() { return (draftMemory.get(memoryKey) as Pending | undefined) ?? null }
const pending = shallowRef<Pending | null>(savedPending())
if (pending.value) unresolvedMutations.add(memoryKey)
type EditDraft = { selected: HistoryItem; mode: Mode; correctionRows: Correction[]; amendmentIds: string[]; reason: string; requiresRecompute: boolean; includeNew: boolean }
type EditDrafts = { byTarget: Map<string, EditDraft>; last: string | null }
const editMemoryKey = 'history-edit-drafts', hasEditDraft = ref(false), restoredTarget = shallowRef<HistoryItem | null>(null)
const draftKey = (item: HistoryItem) => `${item.artifact_kind}:${item.artifact_id}`
function savedEdits() { return draftMemory.get(editMemoryKey) as EditDrafts | undefined }
let suppressDraftSave = false
function storeEditDraft(draft: EditDraft) {
  const edits = savedEdits() ?? { byTarget: new Map<string, EditDraft>(), last: null }
  edits.last = draftKey(draft.selected)
  edits.byTarget.set(edits.last, draft)
  draftMemory.set(editMemoryKey, edits)
  hasEditDraft.value = true
}
function forgetEditDraft(item = selected.value) {
  const edits = savedEdits()
  if (edits) {
    const key = item ? draftKey(item) : edits.last
    if (key) edits.byTarget.delete(key)
    if (edits.last === key) edits.last = null
    if (!edits.byTarget.size) draftMemory.delete(editMemoryKey)
  }
  hasEditDraft.value = false; restoredTarget.value = null
}
function saveEditDraft() {
  if (suppressDraftSave || !selected.value || pending.value) return
  const hasChanges = correctionReason.value !== '' || requiresRecompute.value || includeNew.value || amendmentIds.value.some(Boolean)
    || correctionRows.length > 1 || correctionRows.some(row => row.revision_id !== '' || row.entity_type !== 'cash_position' || row.field !== 'amount_minor')
  if (!hasChanges) { forgetEditDraft(); return }
  storeEditDraft({ selected: selected.value, mode: mode.value, correctionRows: correctionRows.map(row => ({ ...row })), amendmentIds: [...amendmentIds.value], reason: correctionReason.value, requiresRecompute: requiresRecompute.value, includeNew: includeNew.value })
}
function retainRejectedDraft(operation: Pending) {
  const request = operation.body.correction_request
  storeEditDraft({ selected: operation.selected, mode: 'ORIGINAL', reason: request.reason, requiresRecompute: request.requires_recompute,
    correctionRows: 'corrections' in request ? request.corrections.map(row => ({ ...row })) : [{ entity_type: 'cash_position', revision_id: '', field: 'amount_minor' }],
    amendmentIds: 'snapshot_amendment_ids' in request ? [...request.snapshot_amendment_ids] : [''], includeNew: 'include_new_snapshots' in request && request.include_new_snapshots })
}
function applyEditDraft(draft: EditDraft) {
  suppressDraftSave = true
  technicalOpen.value = true; hasEditDraft.value = true; restoredTarget.value = draft.selected; mode.value = draft.mode
  correctionRows.splice(0, correctionRows.length, ...draft.correctionRows.map(row => ({ ...row }))); amendmentIds.value = [...draft.amendmentIds]
  correctionReason.value = draft.reason; requiresRecompute.value = draft.requiresRecompute; includeNew.value = draft.includeNew
  suppressDraftSave = false
}
function restoreEditDraft() {
  const edits = savedEdits()
  const draft = edits?.last ? edits.byTarget.get(edits.last) : undefined
  if (pending.value || selected.value || !draft || api.state.authenticated === false) return
  selected.value = draft.selected
  category.value = draft.selected.artifact_kind === 'SNAPSHOT' ? 'MONTHLY' : draft.selected.report_kind!
  applyEditDraft(draft)
  void detail.ensure()
}
watch([correctionRows, amendmentIds, correctionReason, requiresRecompute, includeNew], saveEditDraft, { deep: true, flush: 'sync' })
const locked = computed(() => mutationBusy.value || pending.value !== null)
const formLocked = computed(() => locked.value || preview.value !== null)
const requestValid = computed(() => !!data.value && data.value.integrity_status === 'VALID' && (selected.value?.artifact_kind === 'SNAPSHOT'
  ? correctionRows.length > 0 && correctionRows.every(row => validId(row.revision_id))
  : (includeNew.value || amendmentIds.value.some(id => id !== '')) && amendmentIds.value.filter(Boolean).every(validId) && new Set(amendmentIds.value.filter(Boolean)).size === amendmentIds.value.filter(Boolean).length))
function clearForm() {
  suppressDraftSave = true
  preview.value = null; previewRequest.value = null; confirmed.value = false; mutationError.value = ''; message.value = ''
  correctionRows.splice(0, correctionRows.length, { entity_type: 'cash_position', revision_id: '', field: 'amount_minor' })
  amendmentIds.value = ['']; correctionReason.value = ''; requiresRecompute.value = false; includeNew.value = false
  hasEditDraft.value = false; restoredTarget.value = null; suppressDraftSave = false
}
function discardEditDraft() { if (locked.value) return; forgetEditDraft(); clearForm(); message.value = '已明确放弃未提交更正草稿。' }
function deselect() {
  selected.value = null
  const edits = savedEdits()
  if (edits) edits.last = null
  clearForm()
}
function selectCategory(next: string) {
  if (locked.value || category.value === next) return
  category.value = next; deselect()
  if (next !== 'MONTHLY' && items.value[0]) void select(items.value[0])
}
async function select(item: HistoryItem) {
  if (locked.value) return
  if (selected.value && draftKey(selected.value) === draftKey(item)) { await nextTick(); openSheet(); return }
  technicalOpen.value = false; selected.value = item; mode.value = item.has_corrections ? 'CURRENT_CORRECTED_VIEW' : 'ORIGINAL'; chainOffset.value = 0; clearForm()
  const edits = savedEdits()
  const draft = edits?.byTarget.get(draftKey(item))
  if (edits) edits.last = draft ? draftKey(item) : null
  if (draft) {
    selected.value = draft.selected // Revalidate against the original draft binding.
    applyEditDraft(draft)
  }
  await detail.ensure()
}
async function selectMode(next: Mode) { if (locked.value || next === mode.value) return; mode.value = next; chainOffset.value = 0; editPreview(); saveEditDraft(); await detail.ensure(); await refocus('[data-view-mode="' + next + '"]') }
watch(items, () => {
  if (category.value !== 'MONTHLY' && !selected.value && !locked.value && items.value[0]) void select(items.value[0])
})
async function page(next: number) {
  if (locked.value) return
  const session = api.state.sessionEpoch
  deselect(); offset.value = next
  await catalog.ensure()
  if (session === api.state.sessionEpoch && category.value !== 'MONTHLY' && items.value[0]) await select(items.value[0])
}
async function chainPage(next: number) {
  if (locked.value) return
  const forward = next > chainOffset.value
  chainOffset.value = next
  await detail.ensure()
  const more = next + 50 < (data.value?.amendment_pagination.count ?? 0)
  await refocus('[aria-label="' + (forward && more || !forward && !next ? '下一页更正链' : '上一页更正链') + '"]:not(:disabled)')
}
async function refresh() { if (locked.value) return; editPreview(); await catalog.refresh(); if (selected.value) await detail.refresh() }
useAutoRefresh(refresh, () => locked.value || hasEditDraft.value || preview.value !== null || catalog.busy.value || detail.busy.value)
function mutationProblem(error: unknown) {
  if (error instanceof ApiError) {
    const explanations: Record<string, string> = { PREVIEW_EXPIRED: '预览已过期，请重新读取并预览。', AMENDMENT_CHAIN_CONFLICT: '更正链已变化，请重新读取最新历史后预览。', IDEMPOTENCY_CONFLICT: '幂等请求冲突，服务端未接受本次不同内容。', RECOMPUTE_UNAVAILABLE: '当前无法重算历史，不能提交。', INVALID_PREVIEW: '预览校验未通过，请重新预览。', INVALID_REQUEST: '更正来源未被接受，请检查来源修订、日期与字段。' }
    return `${explanations[error.code] ?? problem(error)}（${error.code}）`
  }
  return problem(error)
}
async function makePreview() {
  if (!selected.value || !data.value || !requestValid.value || locked.value) return
  const item = selected.value, session = api.state.sessionEpoch
  mutationBusy.value = true; mutationError.value = ''; message.value = ''
  try {
    let base = data.value
    const total = base.amendment_pagination.count
    if (total > 50 || base.amendment_pagination.offset !== 0) base = readDetail(await client.request(`${route(item)}?mode=CURRENT_CORRECTED_VIEW&amendment_limit=50&amendment_offset=${Math.max(0, total - 50)}`), item, 'CURRENT_CORRECTED_VIEW', Math.max(0, total - 50))
    if (session !== api.state.sessionEpoch) return
    const latest = base.amendment_chain.at(-1)
    const shared = { base_latest_amendment_id: latest?.id ?? null, reason: correctionReason.value, requires_recompute: requiresRecompute.value }
    const request: CorrectionRequest = item.artifact_kind === 'SNAPSHOT' ? { ...shared, corrections: correctionRows.map(row => ({ ...row })) } : { ...shared, snapshot_amendment_ids: amendmentIds.value.filter(Boolean), include_new_snapshots: includeNew.value }
    const result = readPreview(await client.request(`${route(item)}amendments/preview/`, { method: 'POST', body: request }), item, request, latest?.corrected_payload_hash ?? base.original_hash)
    if (session !== api.state.sessionEpoch) return
    previewRequest.value = request; preview.value = result; confirmed.value = false
  } catch (cause) { if (session === api.state.sessionEpoch) mutationError.value = mutationProblem(cause) }
  finally { if (session === api.state.sessionEpoch) mutationBusy.value = false }
}
async function submit(exactRetry = false) {
  if (mutationBusy.value || api.state.authenticated === false) return
  if (!exactRetry) {
    if (!confirmed.value || preview.value?.status !== 'READY' || !previewRequest.value || !selected.value || pending.value) return
    pending.value = { selected: selected.value, path: `${route(selected.value)}amendments/commit/`, key: `history-${crypto.randomUUID()}`, body: { correction_request: previewRequest.value, preview: preview.value }, uncertain: false }
    draftMemory.set(memoryKey, pending.value)
    unresolvedMutations.add(memoryKey)
    forgetEditDraft()
  }
  const operation = pending.value
  if (!operation) return
  const session = api.state.sessionEpoch
  mutationBusy.value = true; mutationError.value = ''; message.value = ''
  try {
    const result = readCommit(await client.request(operation.path, { method: 'POST', body: operation.body, idempotencyKey: operation.key }), operation.selected, operation.body.preview)
    if (session !== api.state.sessionEpoch) return
    pending.value = null; draftMemory.delete(memoryKey); unresolvedMutations.delete(memoryKey)
    forgetEditDraft(operation.selected); clearForm()
    message.value = result.replayed ? '已恢复原成功回执；更正已保存。' : '更正已保存；原件保持不变。'
    selected.value = operation.selected; mode.value = 'CURRENT_CORRECTED_VIEW'; chainOffset.value = 0
    await detail.refresh()
  } catch (cause) {
    if (session !== api.state.sessionEpoch) return
    const rejected = cause instanceof ApiError && [400, 401, 403, 404, 409].includes(cause.status) && ['INVALID_REQUEST', 'INVALID_IDEMPOTENCY_KEY', 'AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED', 'CSRF_FAILED', 'NOT_FOUND', 'PREVIEW_EXPIRED', 'AMENDMENT_CHAIN_CONFLICT', 'IDEMPOTENCY_CONFLICT', 'RECOMPUTE_UNAVAILABLE', 'INVALID_PREVIEW'].includes(cause.code)
    if (!rejected || operation.uncertain) {
      pending.value = { ...operation, uncertain: true }; draftMemory.set(memoryKey, pending.value)
      mutationError.value = `提交结果尚未确认。保留原请求与幂等标识，请使用原请求重试。${mutationProblem(cause)}`
    } else {
      pending.value = null; draftMemory.delete(memoryKey); unresolvedMutations.delete(memoryKey); preview.value = null; previewRequest.value = null; confirmed.value = false
      mutationError.value = `服务端已拒绝提交。${mutationProblem(cause)}`
      retainRejectedDraft(operation)
    }
  } finally { if (session === api.state.sessionEpoch) mutationBusy.value = false }
}
function editPreview() { if (locked.value) return; preview.value = null; previewRequest.value = null; confirmed.value = false; mutationError.value = '' }
function unload(event: BeforeUnloadEvent) { if (pending.value) { event.preventDefault(); event.returnValue = '' } }
const hasRouter = inject(routerKey, null)
if (hasRouter) onBeforeRouteLeave(to => { if (pending.value && to.name !== 'login') { mutationError.value = '提交结果尚未确认，请先使用原请求重试，避免丢失未决操作。'; return false } })
watch(() => api.state.sessionEpoch, () => {
  selected.value = null; category.value = 'MONTHLY'; mode.value = 'ORIGINAL'; offset.value = 0; chainOffset.value = 0
  technicalOpen.value = false; mutationBusy.value = false; clearForm()
  // Account switches clear shared memory before advancing the epoch. Expiry
  // preserves it so the same account can recover the exact request on login.
  pending.value = savedPending()
  if (pending.value) mutationError.value = '登录状态已变化；未决请求保留在当前标签页内存，重新登录后可按原请求重试。'
}, { flush: 'sync' })
onMounted(() => { window.addEventListener('beforeunload', unload); restoreEditDraft() })
onBeforeUnmount(() => window.removeEventListener('beforeunload', unload))
</script>
<template>
  <div class="read-page history-page">
    <h1 class="archive-topline">历史报告</h1>
    <Teleport :to="sheetNotices ?? 'body'" :disabled="!sheetOpen || !sheetNotices">
    <div v-if="hasEditDraft && !pending" class="read-notice" role="status"><p v-if="restoredTarget">已恢复未提交更正草稿：{{ itemTitle(restoredTarget) }}。{{ data ? '已重新核对相同原件、类型及历史策略；请重新预览后确认。' : '正在重新核对原件、类型及历史策略；核对成功前不能预览或提交。' }}</p><p v-else>未提交更正草稿仅保存在当前标签页内存，离开页面或会话失效后可恢复。预览与确认信息不会随草稿保存。</p><button type="button" data-discard-draft :disabled="locked" @click="discardEditDraft">放弃更正草稿</button></div>
    <div v-if="pending" class="read-notice" role="status"><strong>提交结果尚未确认</strong><p>目标：{{ itemTitle(pending.selected) }}。原请求与幂等标识仅保留在当前标签页内存；在结果明确前暂停编辑、切换与刷新。请保持当前标签页。</p><button type="button" data-exact-retry :disabled="mutationBusy || api.state.authenticated === false" @click="submit(true)">使用原请求重试</button></div>
    <p v-if="message" role="status" class="read-notice">{{ message }}</p><p v-if="mutationError" role="alert" class="error-message">{{ mutationError }}</p>
    </Teleport>
    <div class="history-controls" role="group" aria-label="历史类别"><button v-for="item in [{ key: 'MONTHLY', title: '月度报告' }, { key: 'SEMIANNUAL', title: '半年度报告' }, { key: 'ANNUAL', title: '年度报告' }]" :key="item.key" type="button" :data-history-kind="item.key" :aria-pressed="category === item.key" :disabled="locked" @click="selectCategory(item.key)">{{ item.title }}</button></div>
    <ResourceFeedback :busy="catalog.busy.value" :error="catalog.error.value" :has-value="!!catalog.value.value" :received-at="catalog.receivedAt.value" @retry="refresh" />
    <section v-if="catalog.value.value" class="archive-index">
      <div v-if="category !== 'MONTHLY' && items.length" class="archive-period-picker">
        <select aria-label="报告期" :data-artifact="selected?.artifact_id" :value="selected?.artifact_id" :disabled="locked" @change="choosePeriod">
          <option v-for="item in items" :key="item.artifact_id" :value="item.artifact_id">{{ periodTitle(item) }}</option>
        </select>
        <button v-if="selected" type="button" @click="openSheet">查看报告</button>
      </div>
      <MonthlyIndex v-if="category === 'MONTHLY' && items.length" :items="items" :transport="client" :disabled="locked || detail.busy.value" @select="select"/>
      <p v-if="!items.length" class="read-empty">{{ catalog.value.value.pagination.count ? '当前索引页暂无此类记录，可翻页查看。' : '暂无历史记录。' }}</p>
      <div v-if="offset || catalog.value.value.pagination.count > 50" class="history-controls"><button type="button" aria-label="上一页历史索引" :disabled="locked || catalog.busy.value || offset === 0" @click="page(Math.max(0, offset - 50))">上一页</button><span>共 {{ catalog.value.value.pagination.count }} 份 · 当前偏移 {{ offset }}</span><button type="button" aria-label="下一页历史索引" :disabled="locked || catalog.busy.value || offset + 50 >= catalog.value.value.pagination.count" @click="page(offset + 50)">下一页</button></div>
    </section>
    <dialog v-if="selected" :key="draftKey(selected)" ref="sheet" class="report-host" aria-labelledby="history-report-title" @cancel.prevent="closeSheet" @close="sheetOpen = !!sheet?.open"
      @mousedown="startedOnBackdrop = $event.target === $event.currentTarget" @click.self="closeOnBackdrop">
      <div class="report-content" tabindex="-1" autofocus>
      <h2 v-if="!sheetOpen || data?.integrity_status !== 'VALID'" id="history-report-title" class="report-title">{{ reportTitle(selected) }}</h2>
      <div ref="sheetNotices"></div>
      <ResourceFeedback :busy="detail.busy.value" :error="detail.error.value" :has-value="!!data" :received-at="detail.receivedAt.value" @retry="refresh" />
      <template v-if="data">
        <template v-if="data.integrity_status === 'VALID'">
          <PeriodReport v-if="sheetOpen" :key="data.effective_hash ?? data.artifact_id" :detail="data">
            <template #title><h2 id="history-report-title" class="report-title">{{ reportTitle(selected) }}</h2></template>
          </PeriodReport>
        </template>
        <p v-else role="alert">原件或更正链未通过完整性验证，无法展示历史金融资料。</p>
        <details class="technical-details" :open="technicalOpen" @toggle="rememberDisclosure"><summary>原件与更正</summary>
        <div class="history-controls" role="group" aria-label="历史视图"><button v-for="viewMode in (['ORIGINAL', 'CURRENT_CORRECTED_VIEW'] as const)" :key="viewMode" type="button" :data-view-mode="viewMode" :aria-pressed="mode === viewMode" :disabled="locked || detail.busy.value" @click="selectMode(viewMode)">{{ viewMode === 'ORIGINAL' ? '原件' : '已更正视图' }}</button></div>
        <p v-if="mode === 'CURRENT_CORRECTED_VIEW'" class="read-note">{{ data.calculation_reproduced ? '已用冻结输入与更正事实重算估值。' : '原估值结果未重算。' }}</p>
        <section v-if="data.review && data.integrity_status === 'VALID'" class="common-card"><h2>{{ itemTitle(selected) }} · 分类资产变化</h2>
        <p>期初 {{ data.review.opening_date ?? data.review.opening_period + ' 原件缺失或无同月估值' }} · 期末 {{ data.review.closing_date ?? data.review.closing_period + ' 估值待核对' }}</p>
        <dl class="report-totals"><div v-for="(value,key) in data.review.totals" :key="key"><dt>{{ key === 'net' ? '期末净资产' : '期末总资产' }}</dt><dd>{{ amount(value.closing, 'CNY', 2) }}<small>较期初 <span class="asset-change" :class="changeTone(value.change)">{{ amount(value.change, 'CNY', 2) }}</span></small></dd></div></dl>
        <div class="table-scroll"><table class="asset-changes"><thead><tr><th>资产</th><th class="numeric">期初（元）</th><th class="numeric">期末（元）</th><th class="numeric">变动（元）</th><th>战略配置 / 目标</th><th>期末评价</th></tr></thead>
        <tbody><tr v-for="asset in data.review.assets" :key="asset.scope"><th>{{ assetNames[asset.scope] }}</th><td class="numeric">{{ amount(asset.opening, 'CNY', 2) }}</td><td class="numeric">{{ amount(asset.closing, 'CNY', 2) }}</td><td class="numeric asset-change" :class="changeTone(asset.change)">{{ amount(asset.change, 'CNY', 2) }}</td><td>{{ amount(asset.strategy_weight, 'fraction', 2) }} / {{ asset.target ? explain(asset.target, 'fraction', 2) : '未提供' }}</td><td>{{ label(asset.status) }}</td></tr></tbody></table></div>
        <details><summary>期末负债明细</summary><div v-if="data.review.liabilities?.length" class="table-scroll"><table><thead><tr><th>负债</th><th>未偿本金</th><th>首期还款日</th><th>已还 / 总期数</th></tr></thead><tbody><tr v-for="(debt,index) in data.review.liabilities" :key="index"><th>{{ debt.name }}</th><td>{{ amount(debt.principal,'CNY',2) }}</td><td>{{ debt.first_due }}</td><td>{{ debt.paid }} / {{ debt.periods }}</td></tr></tbody></table></div><p v-else>{{ data.review.liabilities ? '已确认无负债。' : '本期原件未确认负债。' }}</p></details>
        <h3>资金变动</h3><p class="read-note">从 {{ data.review.movement_after }} 日终至 {{ data.review.closing_date ?? '期末' }}，按已确认的现金流水汇总。</p>
        <ul v-if="data.review.cash_movements && Object.keys(data.review.cash_movements).length"><li v-for="(value,key) in data.review.cash_movements" :key="key">{{ movementNames[key] ?? key }} · {{ amount(value, 'CNY', 2) }}</li></ul><p v-else>{{ data.review.cash_movements ? '期间无已记录的实际收付。' : '当期缺少冻结流水。' }}</p><p>余额变动待核对差额 {{ amount(data.review.unexplained_cash_change, 'CNY', 2) }}</p>
      </section>
        <section class="common-card"><h2>{{ itemTitle(selected) }} · {{ mode === 'ORIGINAL' ? '原件' : '已更正视图' }}</h2>
        <dl class="fact-list"><dt>原件哈希</dt><dd>{{ data.original_hash }}</dd><dt>当前视图哈希</dt><dd data-effective-hash>{{ data.effective_hash ?? '不可用' }}</dd><dt>原件完整性</dt><dd>{{ data.integrity_status === 'VALID' ? '有效' : `异常：${data.integrity_reason}` }}</dd><dt>精确重放</dt><dd>{{ label(data.replay_availability) }}</dd><dt>证据文件</dt><dd>{{ data.evidence_availability === 'NOT_REQUIRED' ? '无需原始证据文件' : label(data.evidence_availability) }}</dd></dl>
        <p class="read-note">完整性、精确重放和证据文件可用性分别报告；证据不可用不等于历史原件失效。</p><p v-if="data.correction_scope" class="read-notice">{{ data.calculation_reproduced ? '估值指标已重算。' : '已应用明确可验证来源的更正。' }}</p>
        <details><summary>原始历史策略绑定</summary><dl v-for="(binding, period) in data.strategy_bindings" :key="period" class="fact-list"><dt>{{ period }} 历史策略</dt><dd>{{ binding?.id ?? '未绑定' }}<small>{{ binding?.content_hash }}</small><small>创建 {{ binding?.created_at ?? '未提供' }} · 生效 {{ binding?.effective_at ?? '未提供' }} · 激活 {{ binding?.activated_at ?? '未提供' }}</small></dd></dl></details>
      </section>
      <section v-if="data.integrity_status !== 'VALID'" class="common-card"><h2>历史内容不可用</h2><p role="alert">原件或更正链未通过完整性验证，无法作为可靠历史金融资料展示。</p></section>
      <template v-else><section v-if="report" class="common-card"><h2>报告覆盖与月度来源</h2><p>应有 {{ report.expected_snapshot_count }} 月，已保存 {{ report.present_snapshot_count }} 月。{{ report.coverage_status === 'COMPLETE' ? '覆盖完整' : '部分覆盖' }}</p><p>缺月：{{ report.missing_periods.join('、') || '无' }}</p><p>历史覆盖不足月份：{{ report.incomplete_snapshot_periods.join('、') || '无' }}</p><p>{{ report.reasons.map(reason).join('；') }}</p>
        <div class="table-scroll" tabindex="0" aria-label="月度原件来源"><table><caption>月度原件来源与明确更正</caption><thead><tr><th>月份</th><th>原快照 / 原哈希</th><th>采用的更正</th></tr></thead><tbody><tr v-for="month in report.expected_periods" :key="month"><th scope="row">{{ month }}</th><td>{{ report.periods[month]?.snapshot_id ?? '缺月' }}<small>{{ report.periods[month]?.snapshot_payload_hash }}</small></td><td>{{ report.periods[month]?.snapshot_amendment_id ?? '未采用更正' }}<small>{{ report.periods[month]?.snapshot_amendment_hash }}</small></td></tr></tbody></table></div></section>
        <section class="common-card"><h2>历史金融数据与风险</h2><template v-for="row in snapshots" :key="row.period"><HistorySnapshot v-if="row.snapshot" :snapshot="row.snapshot" /><p v-else class="read-notice">{{ row.period }}：缺月，无历史快照；图表保留空段。</p></template></section>
      </template>
      <section class="common-card"><h2>更正链</h2><p class="read-note">按链顺序保留更正时间、原因、前后哈希及更正运行来源。查看原件仍可追溯更正链。当前读取合同提供更正运行与来源清单哈希，未提供逐项更正输入的修订 ID；本次创建的来源可在确认前的预览中核对。</p><ol v-if="data.amendment_chain.length" :start="data.amendment_pagination.offset + 1"><li v-for="entry in data.amendment_chain" :key="entry.id"><strong>{{ entry.corrected_at }}</strong> · {{ entry.reason || '未填写原因' }}<dl class="fact-list"><dt>更正 ID</dt><dd>{{ entry.id }}</dd><dt>上次更正</dt><dd>{{ entry.previous_amendment_id ?? '从原件开始' }}</dd><dt>更正运行来源</dt><dd>{{ entry.correction_run_id }}</dd><dt>前值哈希</dt><dd>{{ entry.original_value_hash }}</dd><dt>更正值哈希</dt><dd>{{ entry.corrected_payload_hash }}</dd><dt>来源清单哈希</dt><dd>{{ entry.manifest_hash }}</dd></dl></li></ol><p v-else class="read-empty">当前链页暂无更正。</p>
        <div class="history-controls"><button type="button" aria-label="上一页更正链" :disabled="locked || detail.busy.value || chainOffset === 0" @click="chainPage(Math.max(0, chainOffset - 50))">上一页</button><span>共 {{ data.amendment_pagination.count }} 次 · 当前偏移 {{ chainOffset }}</span><button type="button" aria-label="下一页更正链" :disabled="locked || detail.busy.value || chainOffset + 50 >= data.amendment_pagination.count" @click="chainPage(chainOffset + 50)">下一页</button></div>
      </section>
      <section v-if="data.integrity_status === 'VALID'" class="common-card" aria-label="创建历史更正"><p class="read-note">先选择可验证来源并预览，再明确确认；保存创建新的更正记录。不会删除原件或使用当前策略重判。</p>
        <form @submit.prevent="makePreview"><fieldset :disabled="formLocked" :aria-label="selected.artifact_kind === 'SNAPSHOT' ? '已接受的历史账户事实修订' : '已保存的月度快照更正'">
          <template v-if="selected.artifact_kind === 'SNAPSHOT'"><p>输入已通过人工确认的修订 ID；修订必须属于相同账户、历史日期与业务上下文。服务端验证来源，无直接金额写入。</p><div v-for="(row, index) in correctionRows" :key="index" class="correction-row"><label>来源类型<select v-model="row.entity_type" :name="`entity-${index}`"><option value="cash_position">现金账户事实</option><option value="holding">基金持仓事实</option><option value="bond_holding">债券持仓事实</option><option value="dca_plan">定投计划事实</option></select></label><label>已接受修订 ID<input v-model="row.revision_id" :name="`revision-${index}`" placeholder="粘贴已接受的修订 UUID" maxlength="36" autocomplete="off" spellcheck="false" required /></label><label>更正字段<select v-model="row.field" :name="`field-${index}`"><option value="amount_minor">金额</option><option value="units_scaled">份额</option><option value="total_cost_minor">总成本</option><option value="face_amount_minor">债券面额</option></select></label><button type="button" :disabled="correctionRows.length === 1" @click="correctionRows.splice(index, 1)">移除来源 {{ index + 1 }}</button></div><button type="button" :disabled="correctionRows.length >= 32" @click="correctionRows.push({ entity_type: 'cash_position', revision_id: '', field: 'amount_minor' })">添加修订来源</button></template>
          <template v-else><p>仅引用已保存的月度快照更正 ID（最多十二份、同月一份）；这不会自动采用随后产生的其他更正。</p><label v-for="(_, index) in amendmentIds" :key="index">月度快照更正 ID {{ index + 1 }}<input v-model="amendmentIds[index]" :name="`snapshot-amendment-${index}`" placeholder="粘贴已保存的月度更正 UUID" maxlength="36" autocomplete="off" spellcheck="false" /></label><button type="button" :disabled="amendmentIds.length >= 12" @click="amendmentIds.push('')">添加月度更正来源</button><label><input v-model="includeNew" type="checkbox" name="include-new-snapshots" />明确纳入报告缺月中新到达的原始快照</label></template>
          <label>更正原因（选填，最多 512 字）<textarea v-model="correctionReason" name="correction-reason" placeholder="例如：补录已确认的月末持仓修订" maxlength="512" rows="2" /></label><label><input v-model="requiresRecompute" type="checkbox" name="requires-recompute" />用冻结的估值输入重算指标</label>
        </fieldset><button type="submit" data-preview :disabled="formLocked || !requestValid || detail.busy.value">{{ mutationBusy ? '正在处理…' : '预览更正' }}</button></form>
        <div v-if="preview" class="correction-preview"><h3>更正预览 · {{ preview.status === 'READY' ? '待明确确认' : '无法重算' }}</h3><p v-if="preview.status === 'RECOMPUTE_UNAVAILABLE'" role="alert">服务端无法重算历史，本预览不可提交。</p><p>{{ preview.calculation_reproduced ? '预览已用冻结输入与更正事实重算指标。' : '预览使用明确可验证的更正来源。' }}</p><dl class="fact-list"><dt>更正时间</dt><dd>{{ preview.corrected_at }}</dd><dt>来源</dt><dd v-if="previewRequest && 'corrections' in previewRequest"><span v-for="(row, index) in previewRequest.corrections" :key="index">已接受修订 {{ row.revision_id }} · {{ row.entity_type }} / {{ row.field }}</span></dd><dd v-else-if="previewRequest && 'snapshot_amendment_ids' in previewRequest">月度更正 {{ previewRequest.snapshot_amendment_ids.join('、') || '无' }} · 纳入缺月新原件：{{ previewRequest.include_new_snapshots ? '是' : '否' }}</dd><dt>原因</dt><dd>{{ preview.reason || '未填写' }}</dd><dt>基准更正</dt><dd>{{ preview.base_latest_amendment_id ?? '原件' }}</dd><dt>基准视图哈希</dt><dd>{{ preview.original_effective_view_hash }}</dd><dt>更正后哈希</dt><dd>{{ preview.corrected_payload_hash }}</dd><dt>预览有效至</dt><dd>{{ preview.challenge_expires_at }}</dd></dl>
          <details><summary>预览来源与历史版本依据</summary><p>预览哈希 {{ preview.preview_hash }}</p><p>来源清单哈希 {{ preview.manifest_hash }}</p><p>更正输入哈希 {{ preview.correction_input_hash }}</p><p>更正合同 {{ preview.correction_version }} / {{ preview.original_schema_version }}</p><p>原历史策略版本仍绑定于上方历史策略清单。</p></details>
          <label><input v-model="confirmed" type="checkbox" name="confirm-correction" :disabled="locked || preview.status !== 'READY'" />我已核对上述来源和影响，明确确认创建新更正记录</label><div class="history-controls"><button type="button" data-commit :disabled="locked || !confirmed || preview.status !== 'READY'" @click="submit(false)">确认保存更正</button><button type="button" :disabled="locked" @click="editPreview">返回编辑</button></div>
        </div>
      </section></details></template>
      </div>
    </dialog>
  </div>
</template>
<style scoped>
.report-totals { display:flex; gap:2rem; flex-wrap:wrap; }
.report-totals dd { margin:0; font-size:1.2rem; font-variant-numeric:tabular-nums; }
.report-totals small { font-size:.85rem; color:var(--pam-muted); }
.report-totals small .asset-change { display:inline; }
.asset-changes .numeric { text-align:right; font-variant-numeric:tabular-nums; }
.asset-change.positive { color:var(--pam-success); }
.asset-change.negative { color:var(--pam-danger); }
.history-controls { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-block: 12px; }
.history-controls:not([aria-label="历史类别"]) button[aria-pressed="true"] { background: var(--pam-accent-soft); color: var(--pam-link); border-color: var(--pam-accent-border); }
.history-page dd, .history-page p, .history-page li, small { overflow-wrap: anywhere; }
small, dd span { display: block; }
fieldset { border: 0; border-top: 1px solid var(--pam-border); padding: 14px 0; margin-bottom: 14px; min-width: 0; }
label { display: block; margin-block: 12px; }
input:not([type="checkbox"]), select, textarea { display: block; width: 100%; max-width: 640px; box-sizing: border-box; padding: 9px; border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); background: var(--pam-surface); color: var(--pam-text); font: inherit; }
input[type="checkbox"] { margin-right: 6px; }
:is(input, select, textarea):is(:focus, :focus-visible) {
  border-color: var(--pam-ink);
  outline: 1px solid var(--pam-ink);
  outline-offset: 0;
}
button:is([data-preview], [data-commit]) {
  background: var(--pam-ink);
  color: var(--pam-surface);
  border-color: var(--pam-ink);
}
.correction-row { display: grid; grid-template-columns: minmax(120px, 1fr) minmax(180px, 2fr) minmax(120px, 1fr) auto; align-items: center; gap: 12px; }
.correction-preview { margin-top: 18px; padding: 14px 0; border-top: 1px solid var(--pam-border); }
@media (max-width: 900px) { .correction-row { grid-template-columns: 1fr; gap: 0; } }
</style>
<style scoped>
.history-page { display:block; font:14px/1.55 "Microsoft YaHei","PingFang SC",sans-serif; }
.archive-topline { font-size:12px; font-weight:500;color:var(--pam-muted);margin:0 0 18px;padding:0 0 11px;border-bottom:1px solid var(--pam-border);line-height:18px; }
.history-controls[aria-label="历史类别"] { display:inline-flex;margin:0;gap:0; }
.archive-index { margin:18px 0 0;border-top:1px solid var(--pam-border);padding-top:15px; }
.archive-period-picker { display:flex;flex-wrap:wrap;gap:8px;align-items:center; }
.archive-period-picker :is(select,button) { width:auto;min-height:32px;font-size:12px;padding:5px 8px; }
.report-host {
  position:fixed;
  inset:0;
  margin:auto;
  width:min(960px, 92vw);
  max-width:none;
  max-height:calc(100dvh - 48px);
  padding:0;
  overflow:auto;
  overscroll-behavior:contain;
  background:color-mix(in srgb,var(--pam-surface) 84%,transparent);
  backdrop-filter:var(--pam-glass-blur);
  color:var(--pam-text);
  border:1px solid var(--pam-glass-border);
  border-radius:var(--pam-radius);
  box-shadow:var(--pam-dialog-shadow);
}
.report-host::backdrop { background:var(--pam-backdrop); }
.report-content { padding:clamp(14px, 3vw, 26px);outline:none; }
.report-title { margin:0;color:var(--pam-ink);font-size:clamp(18px,3vw,24px);font-weight:700;line-height:1.3; }
.technical-details { border-top:1px solid var(--pam-border);margin:18px 0 0;padding-top:14px; }
.technical-details>summary { font-size:14px;font-weight:600; }
@media(max-width:650px){
  .archive-topline{margin-bottom:12px}
  .report-host{width:100%;max-height:calc(100dvh - 32px);}
}
</style>
