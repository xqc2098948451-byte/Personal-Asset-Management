import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { readTimeline } from './contracts'
import { bucketLabel } from './monitor-series'
import InspectionWindows from './InspectionWindows.vue'

const start = '2026-12-01T00:00:00Z'
function sample() {
  const buckets = Array.from({ length: 288 }, (_, i) => ({
    at: new Date(Date.parse(start) + i * 300000).toISOString(), n: 1, small_sample: true, p50_ms: 42, p95_ms: 42,
    succeeded: 0, failed: 1, skipped: 0, retries: 0, coalesced_slots: 0,
  }))
  return { schema_version: 'system-monitor-v1', data: {
    start, end: '2026-12-02T00:00:00Z', window: '24h', entity_type: 'all', entity_id: null,
    bucket_seconds: 300, buckets, truncated: false, annotations: [{ at: start, event: 'RECOVERY' }],
    segments: [{ index: 0, entity: 'job:calendar-refresh', status: 'FAILED' }],
  } }
}

it('keeps failure, skipped, empty and successful windows distinct across the timeline', () => {
  const timeline = readTimeline(sample())
  for (const [index, bucket] of timeline.buckets.entries()) {
    if (index >= 24) Object.assign(bucket, { failed: 0, succeeded: 1 })
    if (index === 47) Object.assign(bucket, { succeeded: 0, skipped: 1 })
    if (index >= 48 && index < 72) Object.assign(bucket, { n: 0, succeeded: 0 })
  }
  const view = mount(InspectionWindows, { props: { timeline } })
  const cells = view.findAll('.tl-cell')
  expect(cells).toHaveLength(12)
  expect(cells.slice(0, 4).map(cell => cell.attributes('data-state'))).toEqual(['失败', '需核对', '无记录', '成功'])
  expect(cells[11].attributes('aria-label')).toContain(bucketLabel(timeline.end))
  view.unmount()
})
