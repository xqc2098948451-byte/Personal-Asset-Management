import { reactive } from 'vue'
import { ApiClient, ApiError, draftMemory } from '../../api/client'
import { parameterFields, goalFields } from './fields'
import type { FieldSpec, Value } from './fields'

export interface Entry { type: string; unit: string; value: Value }
export interface Candidate { schema_version: 1; parameters: Record<string, Entry>; goal: Record<string, Value> }
export interface Change { path: string; old: Value; new: Value; type: string; unit: string }
export interface Version {
  id: string; content_hash: string; created_at: string; effective_at: string; parent_version: string | null
  configuration: Candidate; source: string; change_summary: { kind: string; changes?: Change[] }
}
interface Preview {
  preview_id: string; content_hash: string; candidate: Candidate; base_version: string
  base_generation: number; expires_at: number; challenge: string; change_summary: { kind: string; changes: Change[] }
}
const ROOT = '/api/v1/strategies/'
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
const HASH = /^[0-9a-f]{64}$/
const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value))
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new ApiError(0, 'INVALID_RESPONSE')
  return value as Record<string, unknown>
}
function assert(condition: unknown): asserts condition { if (!condition) throw new ApiError(0, 'INVALID_RESPONSE') }
function exact(value: Record<string, unknown>, keys: string[]) {
  assert(Object.keys(value).sort().join('\0') === keys.sort().join('\0'))
}
function generation(value: unknown): number { assert(Number.isSafeInteger(value) && Number(value) >= 0); return Number(value) }
function validValue(value: unknown, spec: FieldSpec) {
  if (value === null) { assert(spec.nullable); return }
  if (spec.type === 'decimal') {
    assert(typeof value === 'string' && /^-?(?:0|[1-9]\d*)(?:\.\d*[1-9])?$/.test(value) && value.length <= 128
      && (value.split('.')[1]?.length ?? 0) <= (spec.scale ?? 0)); return
  }
  if (spec.type === 'boolean') { assert(typeof value === 'boolean'); return }
  if (spec.type === 'integer') { generation(value); return }
  if (spec.type === 'integer_list' || spec.type === 'enum_list') {
    assert(Array.isArray(value) && value.length > 0 && value.length <= 12 && new Set(value).size === value.length)
    for (const item of value) spec.type === 'integer_list' ? generation(item) : assert(spec.choices.includes(item))
    return
  }
  assert(typeof value === 'string')
  if (spec.type === 'enum') assert(spec.choices.includes(value))
  if (spec.type === 'currency') assert(/^[A-Z]{3}$/.test(value))
  if (spec.type === 'date') assert(/^\d{4}-\d{2}-\d{2}$/.test(value))
}
export function parseCandidate(value: unknown): Candidate {
  const data = object(value); exact(data, ['schema_version', 'parameters', 'goal']); assert(data.schema_version === 1)
  const parameters = object(data.parameters), goal = object(data.goal)
  exact(parameters, Object.keys(parameterFields)); exact(goal, Object.keys(goalFields))
  for (const [key, spec] of Object.entries(parameterFields)) {
    const entry = object(parameters[key]); exact(entry, ['type', 'unit', 'value'])
    assert(entry.type === spec.type && entry.unit === spec.unit); validValue(entry.value, spec)
  }
  for (const [key, spec] of Object.entries(goalFields)) validValue(goal[key], spec)
  return copy(data) as unknown as Candidate
}
export function parseVersion(value: unknown): Version {
  const data = object(value)
  assert(typeof data.id === 'string' && UUID.test(data.id) && data.schema_version === 1
    && typeof data.content_hash === 'string' && HASH.test(data.content_hash))
  assert(typeof data.created_at === 'string' && typeof data.effective_at === 'string'
    && Number.isFinite(Date.parse(data.created_at)) && Number.isFinite(Date.parse(data.effective_at)))
  assert(data.parent_version === null || typeof data.parent_version === 'string' && UUID.test(data.parent_version))
  assert(typeof data.source === 'string'); object(data.change_summary)
  return { ...data, configuration: parseCandidate(data.configuration) } as unknown as Version
}
function parsePreview(value: unknown): Preview {
  const data = object(value)
  assert(typeof data.preview_id === 'string' && UUID.test(data.preview_id) && typeof data.content_hash === 'string' && HASH.test(data.content_hash)
    && typeof data.base_version === 'string' && UUID.test(data.base_version) && typeof data.challenge === 'string'
    && data.challenge.length > 0 && data.challenge.length <= 2048)
  generation(data.base_generation); generation(data.expires_at)
  const summary = object(data.change_summary); assert(summary.kind === 'USER_CHANGE' && Array.isArray(summary.changes))
  for (const raw of summary.changes) {
    const change = object(raw); assert(typeof change.path === 'string')
    const field = change.path.startsWith('goal.') ? goalFields[change.path.slice(5)] : parameterFields[change.path]
    assert(field && change.type === field.type && change.unit === (field.unit === 'currency' ? 'CNY' : field.unit))
    validValue(change.old, field); validValue(change.new, field)
  }
  return { ...data, candidate: parseCandidate(data.candidate) } as unknown as Preview
}
function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409) return `版本、数据或预览已失效（${error.code}），草稿已保留，请重新预览。`
    if (error.code === 'INVALID_STRATEGY_SCHEMA') return '配置校验失败：请检查上下界、合计可行性、单位、YTM 模式及日期配对。'
    if (error.code === 'INVALID_RESPONSE') return '响应缺少有效策略字段，未接受该响应。'
    if (error.status === 403) return '登录或 CSRF 验证失效，草稿已保留；重新登录后重新预览。'
    return `请求未成功（${error.code}）；保存结果须查询当前版本确认，不会自动重试写入。`
  }
  return '网络请求未完成；保存结果未知，请查询当前版本，不会自动重复提交。'
}
interface Draft { candidate: Candidate; base_version: string }
export function createStrategyModel(client: ApiClient, options: { now?: () => number; key?: () => string } = {}) {
  const now = options.now ?? Date.now, key = options.key ?? (() => crypto.randomUUID())
  const state = reactive({ current: null as Version | null, draft: null as Candidate | null,
    generation: 0, activationDate: '', lastReadAt: '', history: [] as Version[], detail: null as Version | null,
    count: 0, offset: 0, pending: false, preview: null as Preview | null, confirmed: false,
    saved: null as Version | null, error: '', notice: '', fieldErrors: {} as Record<string, string> })
  let signature = '', idempotencyKey = ''
  const remember = () => {
    if (state.draft && state.current) draftMemory.set('strategy', copy({ candidate: state.draft, base_version: state.current.id }))
  }
  const invalidate = () => { state.preview = null; state.confirmed = false; state.saved = null; signature = ''; idempotencyKey = '' }
  async function currentRead(preserve: boolean) {
    const envelope = object(await client.request(ROOT + 'current/')), version = parseVersion(envelope.data)
    assert(envelope.strategy_version_id === version.id)
    const currentGeneration = generation(envelope.data_generation), activation = object(envelope.activation)
    assert(activation.strategy_version_id === version.id && typeof activation.effective_at === 'string')
    const retained = draftMemory.get('strategy') as Draft | undefined
    state.current = version; state.generation = currentGeneration; state.activationDate = String(activation.effective_at)
    state.lastReadAt = new Date(now()).toISOString()
    if (!preserve || !state.draft) {
      state.draft = retained ? parseCandidate(retained.candidate) : copy(version.configuration)
      if (retained) state.notice = '当前内存草稿已保留，请与最新版本比较后重新预览。'
    }
    remember()
  }
  async function historyRead(offset: number) {
    const envelope = object(await client.request(ROOT + `?limit=20&offset=${offset}`))
    assert(Array.isArray(envelope.data)); const versions = envelope.data.map(parseVersion)
    const pagination = object(envelope.pagination); generation(pagination.count)
    assert(pagination.offset === offset && pagination.limit === 20)
    state.history = versions; state.offset = offset; state.count = Number(pagination.count)
  }
  async function load(preserve = false) {
    if (state.pending) return
    state.pending = true; state.error = ''; invalidate()
    try { await currentRead(preserve); await historyRead(0) } catch (error) { state.error = errorText(error) }
    finally { state.pending = false }
  }
  async function loadHistory(offset: number) {
    if (state.pending || !Number.isSafeInteger(offset) || offset < 0) return
    state.pending = true
    try { await historyRead(offset) } catch (error) { state.error = errorText(error) }
    finally { state.pending = false }
  }
  async function showVersion(id: string) {
    if (state.pending || !UUID.test(id)) return
    state.pending = true; state.detail = null
    try { const data = parseVersion(object(await client.request(ROOT + id + '/')).data); assert(data.id === id); state.detail = data }
    catch (error) { state.error = errorText(error) } finally { state.pending = false }
  }
  function setParameter(name: string, value: Value) {
    if (!state.draft || !parameterFields[name]) return
    invalidate(); state.draft.parameters[name]!.value = value; remember()
  }
  function setGoal(name: string, value: Value) {
    if (!state.draft || !goalFields[name]) return
    invalidate(); state.draft.goal[name] = value; remember()
  }
  function fieldError(name: string, message: string) {
    invalidate(); state.fieldErrors[name] = message
  }
  async function previewChanges() {
    if (state.pending || !state.current || !state.draft || Object.values(state.fieldErrors).some(Boolean)) return
    invalidate(); state.pending = true; state.error = ''; state.notice = ''
    const captured = JSON.stringify(state.draft), base = state.current.id, baseGeneration = state.generation
    try {
      const envelope = object(await client.request(ROOT + 'preview/', { method: 'POST',
        body: { candidate: copy(state.draft), base_version: base, base_generation: baseGeneration } }))
      const preview = parsePreview(envelope.data)
      assert(preview.base_version === base && preview.base_generation === baseGeneration)
      if (JSON.stringify(state.draft) !== captured) { state.notice = '草稿已改变，请重新预览。'; return }
      state.preview = preview; signature = captured; idempotencyKey = key(); remember()
    } catch (error) {
      state.error = errorText(error)
      if (error instanceof ApiError && error.status === 409) {
        try { await currentRead(true) } catch { /* Preserve the draft and original failure. */ }
      }
    } finally { state.pending = false }
  }
  async function save() {
    if (state.pending || !state.preview || !state.confirmed || !state.draft) return
    if (JSON.stringify(state.draft) !== signature || now() >= state.preview.expires_at * 1000) {
      invalidate(); state.error = '内容或预览已失效，请重新预览。'; remember(); return
    }
    state.pending = true; state.error = ''; state.saved = null
    const preview = copy(state.preview), operationKey = idempotencyKey
    try {
      const envelope = object(await client.request(ROOT, { method: 'POST', idempotencyKey: operationKey,
        body: { candidate: preview.candidate, base_version: preview.base_version, base_generation: preview.base_generation,
          preview_id: preview.preview_id, content_hash: preview.content_hash, challenge: preview.challenge } }))
      const saved = parseVersion(envelope.data)
      assert(saved.content_hash === preview.content_hash && saved.parent_version === preview.base_version)
      invalidate(); state.saved = saved; draftMemory.delete('strategy'); state.draft = copy(saved.configuration)
      try { await currentRead(false); draftMemory.delete('strategy'); await historyRead(0) }
      catch { state.notice = '版本已保存，列表刷新未完成；可查询当前版本。' }
    } catch (error) {
      invalidate(); state.error = errorText(error); remember()
      if (error instanceof ApiError && error.status === 409) {
        try { await currentRead(true) } catch { /* No write retry and no draft overwrite. */ }
      }
    } finally { state.pending = false }
  }
  return { state, load, loadHistory, showVersion, setParameter, setGoal, fieldError, previewChanges, save }
}
