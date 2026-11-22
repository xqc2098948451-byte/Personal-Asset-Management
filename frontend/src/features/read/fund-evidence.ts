import { computed, onBeforeUnmount, ref } from 'vue'
import type { Ref } from 'vue'
import { useResource } from './resource'
import type { ReadTransport } from './resource'
import { readEnvelope, sameRun } from './contracts'
import type { Envelope } from './contracts'
import { snapshotCurrent, snapshotMetadata } from './display-snapshot'
import type { DisplaySnapshot } from './display-snapshot'
import { chinaToday } from './format'
import { currentData } from '../risk/contracts'
import { readSystem } from '../settings/contracts'
import { fundChecksData } from '../settings/fund-checks'

const checksPath = '/api/v1/system/fund-checks/', riskPath = '/api/v1/risk/'
export function useFundEvidence(client: ReadTransport, assessment: Ref<Envelope<unknown> | null>) {
  const now = ref(Date.now())
  const timer = setInterval(() => { now.value = Date.now() }, 1000)
  onBeforeUnmount(() => clearInterval(timer))
  async function read<T>(path: string, decode: (raw: unknown) => T) {
    const raw = await client.request(path)
    now.value = Date.now()
    const midnight = Date.parse(chinaToday() + 'T00:00:00+08:00') + 86_400_000
    return { data: decode(raw), snapshot: snapshotMetadata(raw), legacyUntil: Math.min(now.value + 60_000, midnight) }
  }
  function current(result: { snapshot: DisplaySnapshot | null; legacyUntil: number }) {
    return result.snapshot ? snapshotCurrent(result.snapshot, now.value) : result.legacyUntil > now.value
  }
  const checks = useResource(() => read(checksPath, raw => readSystem(raw, fundChecksData)),
    { key: 'funds:checks', transport: client, freshForMs: 0 })
  const risk = useResource(() => read(riskPath, raw => readEnvelope(raw, 'risk-goal-read-v1', currentData)),
    { key: 'funds:purchase-risk', transport: client, freshForMs: 0 })
  const checksError = computed(() => checks.error.value ||
    (checks.value.value && !current(checks.value.value) ? '校对与定投安排的展示资料已过期，请重新读取。' : ''))
  const riskError = computed(() => {
    if (risk.error.value) return '基金申购依据读取失败。' + risk.error.value
    if (!risk.value.value || !assessment.value) return ''
    if (!current(risk.value.value)) return '基金申购依据的展示资料已过期，请重新读取。'
    try { sameRun(assessment.value, risk.value.value.data) }
    catch { return '申购依据与当前资产估值批次不一致，请重新读取。' }
    return ''
  })
  const purchaseGaps = computed(() => {
    const scopes = new Set<string>()
    if (!assessment.value || !risk.value.value || riskError.value) return scopes
    const data = risk.value.value.data.data
    function add(rule: { module: string; rule_id: string; scope: string }) {
      if (rule.module === 'EXECUTION' && rule.rule_id === 'purchase_execution' && /^holding_[0-9a-f]{32}$/.test(rule.scope)) scopes.add(rule.scope)
    }
    for (const issue of data.data_issues) {
      if (issue.dependency_id === 'current' && issue.reason === 'PURCHASE_CONSTRAINT_MISSING' && !issue.reliable_for_rule) {
        issue.affected_rule_keys.forEach(add)
      }
    }
    for (const rule of data.unknown_rules) {
      if (rule.missing_dependency_ids.includes('current') && rule.reason?.split(';').some(part =>
        ['current:PURCHASE_CONSTRAINT_MISSING', 'PURCHASE_CONSTRAINT_MISSING'].includes(part.trim()))) add(rule.definition)
    }
    return scopes
  })
  const checkView = computed(() => ({ data: checks.value.value?.data, busy: checks.busy.value, error: checksError.value, receivedAt: checks.receivedAt.value }))
  return { checkView, riskError, purchaseGaps, riskBusy: risk.busy, refreshChecks: checks.refresh,
    refresh: () => Promise.all([checks.refresh(), risk.refresh()]) }
}
export function missingPurchaseEvidence(scopes: ReadonlySet<string> | undefined, holdingId: string | null) {
  return !!holdingId && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(holdingId)
    && !!scopes?.has('holding_' + holdingId.replaceAll('-', ''))
}
export type CheckView = ReturnType<typeof useFundEvidence>['checkView']['value']
