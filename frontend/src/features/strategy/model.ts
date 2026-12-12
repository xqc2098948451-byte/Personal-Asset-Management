import { computed, reactive } from 'vue'
import { record as object } from '../read/decode'
import { ApiClient, ApiError, draftMemory } from '../../api/client'
import { copyDraft as copy, sendCommand } from '../commands/intent'
import type { CommandIntent } from '../commands/intent'
import { allFields, versionFields, goalFields, groupSwitchFields, benchmarkFields, legacyWeights } from './fields'
import type { FieldSpec, Value } from './fields'
import { crossFieldErrors, fieldValueHint } from './validation'

export interface Entry { type: string; unit: string; value: Value }
export interface Candidate { schema_version: 1 | 2 | 3 | 4; parameters: Record<string, Entry>; goal: Record<string, Value> }
export interface Change { path: string; old: Value; new: Value; type: string; unit: string }
export interface Version {
  id: string; schema_version: 1 | 2 | 3 | 4; content_hash: string; created_at: string; effective_at: string; parent_version: string | null
  configuration: Candidate; source: string; change_summary: { kind: string; changes?: Change[] }
}
interface Preview {
  preview_id: string; content_hash: string; candidate: Candidate; base_version: string
  base_generation: number; expires_at: number; challenge: string; change_summary: { kind: string; changes: Change[] }
}
export const ROOT = '/api/v1/strategies/'
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
const HASH = /^[0-9a-f]{64}$/
function assert(condition: unknown): asserts condition { if (!condition) throw new ApiError(0, 'INVALID_RESPONSE') }
function exact(value: Record<string, unknown>, keys: string[]) {
  assert(Object.keys(value).sort().join('\0') === keys.sort().join('\0'))
}
function generation(value: unknown): number { assert(Number.isSafeInteger(value) && Number(value) >= 0); return Number(value) }
function calendarDate(value: unknown) {
  assert(typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value))
  const [year, month, day] = value.split('-').map(Number) as [number, number, number]
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
  assert(year >= 1 && month >= 1 && month <= 12 && day >= 1 && day <= days[month - 1]!)
}
function utcTimestamp(value: unknown) {
  assert(typeof value === 'string')
  const match = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,6})?Z$/.exec(value)
  assert(match); calendarDate(match[1])
  assert(Number(match[2]) < 24 && Number(match[3]) < 60 && Number(match[4]) < 60)
}
function previewEpoch(value: unknown) {
  const seconds = generation(value); assert(seconds > 0)
  const timestamp = new Date(seconds * 1000)
  assert(Number.isFinite(timestamp.getTime())); utcTimestamp(timestamp.toISOString())
}
function integerValue(value: unknown, spec: FieldSpec) {
  generation(value)
  assert((spec.minimum === null || Number(value) >= spec.minimum) && (spec.maximum === null || Number(value) <= spec.maximum))
}
function validValue(value: unknown, spec: FieldSpec) {
  if (value === null) { assert(spec.nullable); return }
  if (spec.type === 'decimal') {
    assert(typeof value === 'string' && value !== '-0' && /^-?(?:0|[1-9]\d*)(?:\.\d*[1-9])?$/.test(value) && value.length <= 128
      && (value.split('.')[1]?.length ?? 0) <= (spec.scale ?? 0))
    const scaled = BigInt(value.replace('.', '')) * 10n ** BigInt((spec.scale ?? 0) - (value.split('.')[1]?.length ?? 0))
    assert(scaled >= -(2n ** 63n) && scaled <= 2n ** 63n - 1n
      && (spec.minimum === null || scaled >= BigInt(spec.minimum)) && (spec.maximum === null || scaled <= BigInt(spec.maximum)))
    return
  }
  if (spec.type === 'boolean') { assert(typeof value === 'boolean'); return }
  if (spec.type === 'integer') { integerValue(value, spec); return }
  if (spec.type === 'integer_list' || spec.type === 'enum_list') {
    assert(Array.isArray(value) && value.length > 0 && value.length <= 12 && new Set(value).size === value.length)
    for (const item of value) spec.type === 'integer_list' ? integerValue(item, spec) : assert(spec.choices.includes(item))
    return
  }
  assert(typeof value === 'string')
  if (spec.type === 'enum') assert(spec.choices.includes(value))
  if (spec.type === 'currency') assert(/^[A-Z]{3}$/.test(value))
  if (spec.type === 'date') calendarDate(value)
  if (spec.type === 'identifier') assert(/^[a-z][a-z0-9_]{0,63}$/.test(value))
}
export function parseCandidate(value: unknown): Candidate {
  const data = object(value); exact(data, ['schema_version', 'parameters', 'goal']); assert(typeof data.schema_version === 'number' && [1,2,3,4].includes(data.schema_version))
  const parameters = object(data.parameters), goal = object(data.goal)
  const specs = versionFields(data.schema_version)
  exact(parameters, Object.keys(specs)); exact(goal, Object.keys(goalFields))
  for (const [key, spec] of Object.entries(specs)) {
    const entry = object(parameters[key]); exact(entry, ['type', 'unit', 'value'])
    assert(entry.type === spec.type && entry.unit === spec.unit)
    const readSpec = key === 'bond.ytm.mode' && entry.value === 'MARKET_MEDIAN'
      ? { ...spec, choices: [...spec.choices, 'MARKET_MEDIAN'] } : spec
    validValue(entry.value, readSpec)
  }
  for (const [key, spec] of Object.entries(goalFields)) validValue(goal[key], spec)
  return copy(data) as unknown as Candidate
}
function sameCandidate(a: Candidate, b: Candidate, sortLists = false) {
  const equal = (left: Value, right: Value) => JSON.stringify(left) === JSON.stringify(right)
  const order = (value: Value) => Array.isArray(value) ? [...value].sort((a, b) => a < b ? -1 : a > b ? 1 : 0) : value
  return Object.keys(allFields).every(name => {
    const left = groupSwitchFields[name] ? a.parameters[name]?.value ?? true : a.parameters[name]?.value ?? null
    const right = groupSwitchFields[name] ? b.parameters[name]?.value ?? true : b.parameters[name]?.value ?? null
    return equal(sortLists ? order(left) as Value : left, sortLists ? order(right) as Value : right)
  })
    && Object.keys(goalFields).every(name => equal(a.goal[name]!, b.goal[name]!))
}
export function parseVersion(value: unknown): Version {
  const data = object(value)
  assert(typeof data.id === 'string' && UUID.test(data.id) && (typeof data.schema_version === 'number' && [1,2,3,4].includes(data.schema_version))
    && typeof data.content_hash === 'string' && HASH.test(data.content_hash))
  utcTimestamp(data.created_at); utcTimestamp(data.effective_at)
  assert(data.parent_version === null || typeof data.parent_version === 'string' && UUID.test(data.parent_version))
  assert(typeof data.source === 'string'); object(data.change_summary)
  const configuration = parseCandidate(data.configuration)
  assert(configuration.schema_version === data.schema_version)
  return { ...data, configuration } as unknown as Version
}
function parsePreview(value: unknown, before: Candidate, requested: Candidate): Preview {
  const data = object(value)
  assert(typeof data.preview_id === 'string' && UUID.test(data.preview_id) && typeof data.content_hash === 'string' && HASH.test(data.content_hash)
    && typeof data.base_version === 'string' && UUID.test(data.base_version) && typeof data.challenge === 'string'
    && data.challenge.length > 0 && data.challenge.length <= 2048)
  generation(data.base_generation); previewEpoch(data.expires_at)
  const candidate = parseCandidate(data.candidate), expected = new Map<string, { old: Value; new: Value; spec: FieldSpec }>()
  assert(sameCandidate(candidate, parseCandidate(requested), true))
  const equal = (a: Value, b: Value) => JSON.stringify(a) === JSON.stringify(b)
  for (const [name, spec] of Object.entries(allFields)) {
    const old = groupSwitchFields[name] ? before.parameters[name]?.value ?? true : before.parameters[name]?.value ?? null
    const next = groupSwitchFields[name] ? candidate.parameters[name]?.value ?? true : candidate.parameters[name]?.value ?? null
    if (!equal(old, next)) expected.set(name, { old, new: next, spec })
  }
  for (const [name, spec] of Object.entries(goalFields)) {
    const old = before.goal[name]!, next = candidate.goal[name]!
    if (!equal(old, next)) expected.set('goal.' + name, { old, new: next, spec })
  }
  const summary = object(data.change_summary); exact(summary, ['kind', 'changes'])
  assert(summary.kind === 'USER_CHANGE' && Array.isArray(summary.changes) && summary.changes.length === expected.size)
  for (const raw of summary.changes) {
    const change = object(raw); exact(change, ['path', 'old', 'new', 'type', 'unit']); assert(typeof change.path === 'string')
    const entry = expected.get(change.path); assert(entry)
    assert(change.type === entry.spec.type && change.unit === (entry.spec.unit === 'currency' ? 'CNY' : entry.spec.unit))
    assert(equal(change.old as Value, entry.old) && equal(change.new as Value, entry.new))
    expected.delete(change.path)
  }
  assert(expected.size === 0)
  return { ...data, candidate } as unknown as Preview
}
function errorText(error: unknown): string {
  if (error instanceof ApiError && error.code === 'YTM_MODE_RETIRED') return '旧版YTM控制模式已停用，请选择加权基准、固定区间或禁用。'
  if (error instanceof ApiError && error.code === 'YTM_REFERENCE_RETIRED') return '旧参考参数已停用，请清除后重新保存。'
  if (error instanceof ApiError) {
    if (error.status === 409) return `版本、数据或预览已失效（${error.code}），草稿已保留，请重新预览。`
    if (error.code === 'INVALID_STRATEGY_SCHEMA') {
      const request = error.requestId && /^[A-Za-z0-9_-]{1,128}$/.test(error.requestId) ? ` 请求编号：${error.requestId}。` : ''
      return '服务端校验未通过，未返回具体字段；草稿已保留，未保存。可重新预览；若仍失败，请反馈此提示及请求编号。' + request
    }
    if (error.code === 'INVALID_RESPONSE') return '响应缺少有效策略字段，未接受该响应。'
    if (error.status === 403) return '登录或 CSRF 验证失效，草稿已保留；重新登录后重新预览。'
    return `请求未成功（${error.code}）；保存结果须查询当前版本确认，不会自动重试写入。`
  }
  return '网络请求未完成；保存结果未知，请查询当前版本，不会自动重复提交。'
}
interface Draft { candidate: Candidate; base_version: string; conflicts?: Record<string,string>; fieldErrors?: Record<string,string> }
type OriginalIntent = CommandIntent<Pick<Preview, 'candidate' | 'base_version' | 'base_generation' | 'preview_id' | 'content_hash' | 'challenge'>>
export function createStrategyModel(client: ApiClient, options: { now?: () => number; key?: () => string; onSaved?: (baseGeneration: number) => void } = {}) {
  const now = options.now ?? Date.now, key = options.key ?? (() => crypto.randomUUID())
  let originalIntent = copy(draftMemory.get('strategy-original-intent') ?? null) as OriginalIntent | null
  const state = reactive({ current: null as Version | null, draft: null as Candidate | null,
    generation: 0, activationDate: '', lastReadAt: '', history: [] as Version[], detail: null as Version | null,
    count: 0, offset: 0, pending: false, preview: null as Preview | null, confirmed: false,
    saved: null as Version | null, error: '', notice: '', fieldErrors: {} as Record<string, string>,
    validationErrors: {} as Record<string, string>, conflicts: {} as Record<string, string>,
    recovery: originalIntent !== null, recoveryReady: false })
  function differences(before: Candidate, after: Candidate) {
    const changed: string[] = []
    for (const name of Object.keys(allFields)) {
      const old = groupSwitchFields[name] ? before.parameters[name]?.value ?? true : before.parameters[name]?.value ?? null
      const next = groupSwitchFields[name] ? after.parameters[name]?.value ?? true : after.parameters[name]?.value ?? null
      if (benchmarkFields[name] && !before.parameters[name] && next === legacyWeights[name]) continue
      if (JSON.stringify(old) !== JSON.stringify(next)) changed.push(name)
    }
    for (const name of Object.keys(goalFields))
      if (JSON.stringify(before.goal[name]) !== JSON.stringify(after.goal[name])) changed.push('goal.' + name)
    return changed
  }
  const changedPaths = computed(() => state.current && state.draft ? differences(state.current.configuration, state.draft) : [])
  const dirtyCount = computed(() => changedPaths.value.length)
  let signature = '', idempotencyKey = '', previewRevision = 0
  let validationAttempted = false
  let timer: ReturnType<typeof setTimeout> | undefined
  let disposed = false
  function schedule() {
    clearTimeout(timer)
    if (disposed || state.recovery || !dirtyCount.value) return
    timer = setTimeout(async () => {
      if (state.pending || state.recovery || disposed) return
      await applyChanges()
    }, 900)
  }
  function dispose() { disposed = true; clearTimeout(timer) }
  function validateDraft() {
    if (!state.draft) return
    const invalid = {...state.conflicts, ...Object.fromEntries(Object.entries(state.fieldErrors).filter(([, message]) => !!message))}
    for (const [name, spec] of Object.entries(versionFields(state.draft.schema_version))) {
      try { validValue(state.draft.parameters[name]!.value, spec) }
      catch { if (!invalid[name]) invalid[name] = fieldValueHint(spec) }
    }
    for (const [name, spec] of Object.entries(goalFields)) {
      try { validValue(state.draft.goal[name], spec) }
      catch { if (!invalid['goal.' + name]) invalid['goal.' + name] = fieldValueHint(spec) }
    }
    state.validationErrors = crossFieldErrors(state.draft, invalid)
    if (state.error.startsWith('配置校验未通过')) state.error = Object.keys(state.validationErrors).length
      ? `配置校验未通过：有 ${Object.keys(state.validationErrors).length} 个字段需要修改。点击下方提示可定位；草稿已保留，未保存。` : ''
  }
  const remember = () => {
    if (state.draft && state.current) draftMemory.set('strategy', copy({ candidate: state.draft, base_version: state.current.id, conflicts:state.conflicts, fieldErrors:state.fieldErrors }))
  }
  const invalidate = () => { previewRevision++; state.preview = null; state.confirmed = false; state.saved = null; signature = ''; idempotencyKey = '' }
  const clearIntent = () => {
    originalIntent = null; state.recovery = false; state.recoveryReady = false; draftMemory.delete('strategy-original-intent')
  }
  async function currentRead(preserve: boolean) {
    const envelope = object(await client.request(ROOT + 'current/')), version = parseVersion(envelope.data)
    assert(envelope.strategy_version_id === version.id)
    const currentGeneration = generation(envelope.data_generation), activation = object(envelope.activation)
    assert(activation.strategy_version_id === version.id); utcTimestamp(activation.effective_at)
    const retained = draftMemory.get('strategy') as Draft | undefined
    if(!state.current && retained?.conflicts) state.conflicts={...retained.conflicts}
    if(!state.current && retained?.fieldErrors) state.fieldErrors={...retained.fieldErrors}
    const local = state.draft ?? (retained ? parseCandidate(retained.candidate) : null)
    const previous = state.current?.configuration ?? version.configuration
    const paths = local ? differences(previous, local) : []
    const unknownBase = !state.current && retained && retained.base_version !== version.id
    if(state.recovery && !state.draft) state.draft=local ?? copy(originalIntent?.body.candidate ?? version.configuration)
    if (!state.recovery) {
      let next = copy(version.configuration)
      const keep = local && (preserve || !state.draft && retained)
      if (keep && paths.length) {
        if (local.schema_version !== next.schema_version && (local.schema_version === 4 || next.schema_version === 4)) {
          next = copy(local)
          if (unknownBase || (state.current && state.current.id !== version.id))
            state.conflicts.schema = '其他窗口已切换策略版本，请重新选择预设或放弃草稿。'
        } else if(local.schema_version === 3 && next.schema_version !== 3) {
          next.schema_version = 3
          for(const name of Object.keys(groupSwitchFields)) next.parameters[name] ??= {type:'boolean',unit:'boolean',value:true}
          for(const [name,value] of Object.entries(legacyWeights)) next.parameters[name] ??= {type:'decimal',unit:'fraction',value}
        }
        const readValue = (c:Candidate,path:string) => path.startsWith('goal.') && !allFields[path] ? c.goal[path.slice(5)] : c.parameters[path]?.value ?? (groupSwitchFields[path] ? true : benchmarkFields[path] ? legacyWeights[path] : null)
        for(const path of paths) {
          const remote = readValue(version.configuration,path), desired = readValue(local,path)
          if(JSON.stringify(remote)===JSON.stringify(desired)) delete state.conflicts[path]
          if(JSON.stringify(remote)!==JSON.stringify(desired) && (unknownBase || JSON.stringify(remote)!==JSON.stringify(readValue(previous,path))))
            state.conflicts[path]='其他窗口已修改此项，请重新输入要保留的值。'
          if(path.startsWith('goal.') && !allFields[path]) next.goal[path.slice(5)]=local.goal[path.slice(5)]!
          else if (local.parameters[path]) next.parameters[path]=copy(local.parameters[path]!)
        }
      }
      for(const path of Object.keys(state.conflicts)) if(path !== 'schema' && !paths.includes(path)) delete state.conflicts[path]
      state.draft = next
      if(retained && !state.current && paths.length) state.notice = '当前内存草稿已保留；冲突项需要重新输入。'
    }
    state.current = version; state.generation = currentGeneration; state.activationDate = String(activation.effective_at)
    state.lastReadAt = new Date(now()).toISOString()
    if(Object.keys(state.conflicts).length) validateDraft()
    remember()
  }
  async function historyRead(offset: number) {
    const envelope = object(await client.request(ROOT + `?limit=20&offset=${offset}`))
    assert(Array.isArray(envelope.data)); const versions = envelope.data.map(parseVersion)
    const pagination = object(envelope.pagination); generation(pagination.count)
    assert(pagination.offset === offset && pagination.limit === 20)
    state.history = versions; state.offset = offset; state.count = Number(pagination.count)
  }
  async function load(preserve = false, offset = 0) {
    if (state.pending) return
    state.pending = true; state.error = ''; state.recoveryReady = false; invalidate()
    try { await currentRead(preserve); await historyRead(offset); state.recoveryReady = state.recovery }
    catch (error) { state.error = errorText(error) }
    finally { state.pending = false; if(!state.error && !state.recovery) schedule() }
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
    if (state.recovery || !state.draft || groupSwitchFields[name]) return
    if (!state.draft.parameters[name] && !(state.draft.schema_version < 3 && benchmarkFields[name])) return
    if(state.conflicts[name]) { delete state.conflicts[name]; validateDraft(); remember(); schedule() }
    if (JSON.stringify(state.draft.parameters[name]?.value) === JSON.stringify(value)) return
    invalidate(); promote(); state.draft.parameters[name]!.value = value; remember(); schedule()
    if (validationAttempted) validateDraft()
  }
  function setGoal(name: string, value: Value) {
    if (state.recovery || !state.draft || !goalFields[name]) return
    if(state.conflicts['goal.'+name]) { delete state.conflicts['goal.'+name]; validateDraft(); remember(); schedule() }
    if (JSON.stringify(state.draft.goal[name]) === JSON.stringify(value)) return
    invalidate(); promote(); state.draft.goal[name] = value; remember(); schedule()
    if (validationAttempted) validateDraft()
  }
  function fieldError(name: string, message: string) {
    if ((state.fieldErrors[name] ?? '') === message) return
    invalidate(); state.fieldErrors[name] = message; remember(); schedule()
    if (validationAttempted) validateDraft()
  }
  function promote() {
    if (!state.draft || state.draft.schema_version >= 3) return
    state.draft.schema_version = 3
    for (const name of Object.keys(groupSwitchFields))
      state.draft.parameters[name] ??= { type: 'boolean', unit: 'boolean', value: true }
    for (const [name, value] of Object.entries(legacyWeights))
      state.draft.parameters[name] = { type: 'decimal', unit: 'fraction', value }
  }
  function setGroup(name: string, enabled: boolean) {
    if (state.recovery || !state.draft || !groupSwitchFields[name] || (state.draft.schema_version === 4 && !state.draft.parameters[name])) return
    if(state.conflicts[name]) { delete state.conflicts[name]; validateDraft(); remember(); schedule() }
    if (state.draft.parameters[name]?.value === enabled) return
    invalidate(); promote(); state.draft.parameters[name]!.value = enabled; remember(); schedule()
  }
  function applyPreset(preset: Candidate) {
    if (!state.draft || state.pending || state.recovery || preset.schema_version !== 4) return
    const next = parseCandidate(preset)
    next.goal = copy(state.draft.goal)
    invalidate()
    state.draft = next
    state.fieldErrors = Object.fromEntries(Object.entries(state.fieldErrors).filter(([path]) =>
      path.startsWith('goal.') && !allFields[path]))
    state.conflicts = {}; state.error = ''; state.notice = ''
    validateDraft(); remember(); schedule()
  }
  function discardDraft() {
    if (state.pending || state.recovery || !state.current) return
    invalidate(); state.draft = copy(state.current.configuration)
    state.fieldErrors = {}; state.validationErrors = {}; state.conflicts = {}; state.error = ''; state.notice = ''
    validationAttempted = false
    draftMemory.delete('strategy')
  }
  async function applyChanges() {
    if (state.pending || state.recovery || !state.current || !state.draft ||
        !dirtyCount.value) return
    await previewChanges()
    if (state.preview && !state.error && !state.recovery) {
      state.confirmed = true
      await save()
    }
  }
  async function previewChanges() {
    if (disposed || state.recovery || state.pending || !state.current || !state.draft) return
    invalidate(); validationAttempted = true; validateDraft()
    if (Object.keys(state.validationErrors).length) {
      state.error = `配置校验未通过：有 ${Object.keys(state.validationErrors).length} 个字段需要修改。点击下方提示可定位；草稿已保留，未保存。`
      remember(); return
    }
    state.pending = true; state.error = ''; state.notice = ''
    const revision = previewRevision
    const requested = copy(state.draft), captured = JSON.stringify(requested), base = state.current.id, baseGeneration = state.generation, before = copy(state.current.configuration)
    try {
      const envelope = object(await client.request(ROOT + 'preview/', { method: 'POST',
        body: { candidate: copy(requested), base_version: base, base_generation: baseGeneration } }))
      if (disposed || revision !== previewRevision) return
      const preview = parsePreview(envelope.data, before, requested)
      assert(preview.base_version === base && preview.base_generation === baseGeneration)
      if (JSON.stringify(state.draft) !== captured) { state.notice = '草稿已改变，请重新预览。'; return }
      state.preview = preview; signature = captured; idempotencyKey = key(); remember()
    } catch (error) {
      if (disposed || revision !== previewRevision) return
      state.error = errorText(error)
      if (error instanceof ApiError && error.status === 409) {
        try { await currentRead(true) } catch { /* Preserve the draft and original failure. */ }
      }
    } finally { state.pending = false; if (!state.preview && !state.error) schedule() }
  }
  async function sendOriginal() {
    assert(originalIntent)
    const operation = copy(originalIntent)
    state.pending = true; state.error = ''; state.saved = null
    state.recoveryReady = false
    try {
      const envelope = object(await sendCommand(client, ROOT, operation))
      const saved = parseVersion(envelope.data)
      assert(saved.content_hash === operation.body.content_hash && saved.parent_version === operation.body.base_version
        && sameCandidate(saved.configuration, operation.body.candidate))
      clearIntent()
      const newerDraft = !sameCandidate(state.draft!, operation.body.candidate) || Object.values(state.fieldErrors).some(Boolean)
      invalidate(); state.saved = saved; state.current = saved
      if (!newerDraft) { draftMemory.delete('strategy'); state.draft = copy(saved.configuration) }
      options.onSaved?.(operation.body.base_generation)
      try { await currentRead(true); if (!dirtyCount.value && !Object.values(state.fieldErrors).some(Boolean)) draftMemory.delete('strategy') }
      catch { state.notice = '版本已保存，列表刷新未完成；可查询当前版本。' }
    } catch (error) {
      invalidate(); state.error = errorText(error); remember()
      const unknown = !(error instanceof ApiError) || error.status === 0 || error.status >= 500 || error.code === 'INVALID_RESPONSE'
      if (unknown) {
        state.recovery = true; draftMemory.set('strategy-original-intent', copy(operation))
        state.error += ' 保存结果未知；原请求已保留，请先查询当前版本，再决定按原请求重发。'
      } else clearIntent()
      if (error instanceof ApiError && error.status === 409) {
        try { await currentRead(true) } catch { /* No write retry and no draft overwrite. */ }
      }
    } finally { state.pending = false; if (!state.error) schedule() }
  }
  async function save() {
    if (disposed || state.recovery || state.pending || !state.preview || !state.confirmed || !state.draft) return
    validateDraft()
    if (Object.keys(state.validationErrors).length) { invalidate(); remember(); return }
    if (JSON.stringify(state.draft) !== signature || now() >= state.preview.expires_at * 1000) {
      invalidate(); state.error = '内容或预览已失效，请重新预览。'; remember(); return
    }
    const preview = copy(state.preview)
    originalIntent = { key: idempotencyKey, body: { candidate: preview.candidate, base_version: preview.base_version,
      base_generation: preview.base_generation, preview_id: preview.preview_id, content_hash: preview.content_hash, challenge: preview.challenge } }
    draftMemory.set('strategy-original-intent', copy(originalIntent))
    await sendOriginal()
  }
  async function retryOriginal() {
    if (state.pending || !state.recovery || !state.recoveryReady || !originalIntent) return
    await sendOriginal()
  }
  return { state, dirtyCount, changedPaths, load, loadHistory, showVersion, setParameter, setGoal, setGroup, fieldError,
    previewChanges, save, applyChanges, applyPreset, discardDraft, retryOriginal, dispose }
}
