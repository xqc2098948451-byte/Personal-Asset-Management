import { computed, inject, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch, type Ref } from 'vue'
import { onBeforeRouteLeave, routerKey } from 'vue-router'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { problem, type ReadTransport } from '../read/resource'
import { readCommit, readDetail, readPreview, validId } from './contracts'
import type { Correction, CorrectionRequest, Detail, HistoryItem, Mode, Preview } from './contracts'

interface CorrectionContext {
  client: ReadTransport
  selected: Ref<HistoryItem | null>
  mode: Ref<Mode>
  category: Ref<string>
  offset: Ref<number>
  chainOffset: Ref<number>
  technicalOpen: Ref<boolean>
  data: Readonly<Ref<Detail | null>>
  detail: { ensure(): void | Promise<void>; refresh(): Promise<void> }
  route: (item: HistoryItem) => string
}

export function useHistoryCorrections({
  client, selected, mode, category, offset, chainOffset, technicalOpen, data, detail, route
}: CorrectionContext) {
  const fieldOptions = {
    cash_position: { amount_minor: '账户余额' },
    holding: { units_scaled: '基金份额', total_cost_minor: '基金总成本' },
    bond_holding: { face_amount_minor: '债券面额', total_cost_minor: '债券总成本' },
    dca_plan: { amount_minor: '每期定投金额' },
  }
  function changeEntity(row: Correction) {
    row.field = Object.keys(fieldOptions[row.entity_type])[0] as Correction['field']
    row.revision_id = ''
    editPreview()
  }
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
  // A cleared account invalidates even edits still waiting for the debounce.
  const dirtyKey = 'history-edit-pending'
  const owner = Symbol()
  let timer: ReturnType<typeof setTimeout> | undefined
  function cancelEditDraft() {
    clearTimeout(timer)
    timer = undefined
    if (draftMemory.get(dirtyKey) === owner) draftMemory.delete(dirtyKey)
  }
  function scheduleEditDraft() {
    if (suppressDraftSave || !selected.value || pending.value) return
    if (timer === undefined) draftMemory.set(dirtyKey, owner)
    hasEditDraft.value = true
    clearTimeout(timer)
    timer = setTimeout(flushEditDraft, 300)
  }
  function flushEditDraft() {
    if (timer === undefined) return
    const active = draftMemory.get(dirtyKey) === owner
    cancelEditDraft()
    if (!active) return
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
  watch([correctionRows, amendmentIds, correctionReason, requiresRecompute, includeNew], scheduleEditDraft, { deep: true, flush: 'sync' })
  const locked = computed(() => mutationBusy.value || pending.value !== null)
  const formLocked = computed(() => locked.value || preview.value !== null)
  const requestValid = computed(() => !!data.value && data.value.integrity_status === 'VALID' && (selected.value?.artifact_kind === 'SNAPSHOT'
    ? correctionRows.length > 0 && correctionRows.every(row => validId(row.revision_id) && row.field in fieldOptions[row.entity_type])
    : (includeNew.value || amendmentIds.value.some(id => id !== '')) && amendmentIds.value.filter(Boolean).every(validId) && new Set(amendmentIds.value.filter(Boolean)).size === amendmentIds.value.filter(Boolean).length))
  function clearForm() {
    cancelEditDraft()
    suppressDraftSave = true
    preview.value = null; previewRequest.value = null; confirmed.value = false; mutationError.value = ''; message.value = ''
    correctionRows.splice(0, correctionRows.length, { entity_type: 'cash_position', revision_id: '', field: 'amount_minor' })
    amendmentIds.value = ['']; correctionReason.value = ''; requiresRecompute.value = false; includeNew.value = false
    hasEditDraft.value = false; restoredTarget.value = null; suppressDraftSave = false
  }
  function discardEditDraft() { if (locked.value) return; forgetEditDraft(); clearForm(); message.value = '已明确放弃未提交更正草稿。' }

  function bindTarget(item: HistoryItem, explicit = true) {
    technicalOpen.value = false
    selected.value = item
    mode.value = item.has_corrections ? 'CURRENT_CORRECTED_VIEW' : 'ORIGINAL'
    chainOffset.value = 0
    clearForm()
    const edits = savedEdits()
    // Opening the default report must not revive a draft from an abandoned target.
    const draft = explicit || edits?.last === draftKey(item) ? edits?.byTarget.get(draftKey(item)) : undefined
    if (edits) edits.last = draft ? draftKey(item) : null
    if (draft) {
      selected.value = draft.selected // Revalidate against the original draft binding.
      applyEditDraft(draft)
    }
  }
  function deselect() {
    flushEditDraft()
    selected.value = null
    const edits = savedEdits()
    if (edits) edits.last = null
    clearForm()
  }
  function switchMode(next: Mode) {
    flushEditDraft()
    mode.value = next
    chainOffset.value = 0
    editPreview()
    const draft = selected.value && savedEdits()?.byTarget.get(draftKey(selected.value))
    if (draft) draft.mode = next
  }

  function mutationProblem(error: unknown) {
    if (error instanceof ApiError) {
      const explanations: Record<string, string> = { PREVIEW_EXPIRED: '预览已过期，请重新读取并预览。', AMENDMENT_CHAIN_CONFLICT: '更正链已变化，请重新读取最新历史后预览。', IDEMPOTENCY_CONFLICT: '幂等请求冲突，服务端未接受本次不同内容。', RECOMPUTE_UNAVAILABLE: '当前无法重算历史，不能提交。', INVALID_PREVIEW: '预览校验未通过，请重新预览。', INVALID_REQUEST: '更正来源未被接受，请检查来源修订、日期与字段。' }
      return `${explanations[error.code] ?? problem(error)}（${error.code}）`
    }
    return problem(error)
  }
  async function makePreview() {
    flushEditDraft()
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
    flushEditDraft()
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
  if (hasRouter) onBeforeRouteLeave(to => {
    flushEditDraft()
    if (pending.value && to.name !== 'login') {
      mutationError.value = '提交结果尚未确认，请先使用原请求重试，避免丢失未决操作。'
      return false
    }
  })
  watch(() => api.state.sessionEpoch, () => {
    flushEditDraft()
    selected.value = null; category.value = 'MONTHLY'; mode.value = 'ORIGINAL'; offset.value = 0; chainOffset.value = 0
    technicalOpen.value = false; mutationBusy.value = false; clearForm()
    // Account switches clear shared memory before advancing the epoch. Expiry
    // preserves it so the same account can recover the exact request on login.
    pending.value = savedPending()
    if (pending.value) mutationError.value = '登录状态已变化；未决请求保留在当前标签页内存，重新登录后可按原请求重试。'
  }, { flush: 'sync' })
  onMounted(() => { window.addEventListener('beforeunload', unload); restoreEditDraft() })
  onBeforeUnmount(() => { flushEditDraft(); window.removeEventListener('beforeunload', unload) })

  return {
    fieldOptions, changeEntity, correctionRows, amendmentIds, correctionReason, requiresRecompute, includeNew, confirmed,
    preview, previewRequest, mutationBusy, mutationError, message, pending, locked, formLocked,
    requestValid, hasEditDraft, restoredTarget, discardEditDraft, draftKey, makePreview, submit,
    editPreview, deselect, bindTarget, switchMode, flushEditDraft,
  }
}
