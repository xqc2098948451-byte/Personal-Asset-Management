import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import { useFundEvidence } from './fund-evidence'

const checksPath = '/api/v1/system/fund-checks/'
const riskPath = '/api/v1/risk/'
const checksBody = { schema_version: 'system-read-v1',
  data: { rule_status: 'USER_RULE_UNVERIFIED', rows: [], upcoming: [] } }
const start = '2026-11-27T01:00:00Z'
const snapshot = { schema_version: 1, scope: 'ACCOUNT', state: 'CURRENT', version: '1', reason: null,
  generated_at: start, valid_until: '2026-11-27T01:00:01Z' }

function mountEvidence(transport: ReturnType<typeof fixtureTransport>) {
  let evidence!: ReturnType<typeof useFundEvidence>
  const wrapper = mount(defineComponent({
    setup() {
      evidence = useFundEvidence(transport, ref(wire.assets.equity))
      return () => h('div')
    },
  }))
  return { wrapper, evidence }
}

it('refreshes expired snapshots on visibility and throttles repeated stale responses', async () => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date(start))
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  const transport = fixtureTransport({
    [checksPath]: { ...checksBody, display_snapshot: snapshot },
    [riskPath]: { ...wire.assets.risk, display_snapshot: snapshot },
  })
  const { wrapper, evidence } = mountEvidence(transport)
  const counts = () => [checksPath, riskPath].map(path => transport.calls.filter(call => call.path === path).length)
  try {
    await vi.advanceTimersByTimeAsync(0)
    expect(counts()).toEqual([1, 1])
    visibility.mockReturnValue('hidden')
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(1_000)
    expect(counts()).toEqual([1, 1])
    expect(evidence.checkView.value.error).toBe('')
    expect(evidence.riskError.value).toBe('')
    visibility.mockReturnValue('visible')
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(counts()).toEqual([2, 2])
    await vi.advanceTimersByTimeAsync(4_000)
    expect(counts()).toEqual([2, 2])
    await vi.advanceTimersByTimeAsync(1_000)
    expect(counts()).toEqual([3, 3])
  } finally {
    wrapper.unmount()
    vi.useRealTimers()
  }
})

it('reports actual read errors and incompatible runs even when the risk snapshot is expired', async () => {
  const { wrapper, evidence } = mountEvidence(fixtureTransport({
    [checksPath]: new Error('network failure'),
    [riskPath]: { ...wire.assets.risk, run_id: 'other-run', display_snapshot: snapshot },
  }))
  try {
    await flushPromises()
    expect(evidence.checkView.value.error).toContain('网络或数据读取失败')
    expect(evidence.riskError.value).toContain('估值批次不一致')
  } finally {
    wrapper.unmount()
  }
  const failed = mountEvidence(fixtureTransport({ [riskPath]: new Error('network failure') }))
  try {
    await flushPromises()
    expect(failed.evidence.riskError.value).toContain('基金申购依据读取失败。网络或数据读取失败')
  } finally {
    failed.wrapper.unmount()
  }
})
