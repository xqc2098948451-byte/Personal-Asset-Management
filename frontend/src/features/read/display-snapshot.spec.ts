import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SnapshotWarning from './SnapshotWarning.vue'
import { snapshotCurrent, snapshotMetadata } from './display-snapshot'

describe('persisted projection freshness', () => {
  const raw = { display_snapshot: { schema_version: 1, scope: 'SYSTEM', state: 'CURRENT',
    generated_at: '2026-11-10T10:00:00Z', valid_until: '2026-11-10T10:00:30Z', version: 'v1', reason: null } }
  const expired = snapshotMetadata({ display_snapshot: { ...raw.display_snapshot, state: 'STALE' } })
  it('does not turn a successful HTTP read into proof of a current healthy system', () => {
    expect(snapshotCurrent(snapshotMetadata(raw), Date.parse('2026-11-10T10:00:10Z'))).toBe(true)
    expect(snapshotCurrent(snapshotMetadata(raw), Date.parse('2026-11-10T10:00:30Z'))).toBe(false)
    expect(snapshotCurrent(snapshotMetadata({ display_snapshot: { ...raw.display_snapshot, state: 'ERROR' } }), 0)).toBe(false)
  })
  it('keeps legacy responses compatible but rejects malformed new metadata', () => {
    expect(snapshotCurrent(snapshotMetadata({}), Date.now())).toBe(true)
    expect(() => snapshotMetadata({ display_snapshot: { state: 'CURRENT' } })).toThrow()
  })

  it('keeps a single source in a plain notice with its Beijing timestamp', () => {
    const wrapper = mount(SnapshotWarning, { props: { sources: [
      { label: '现金估值', snapshot: expired },
    ] } })
    try {
      expect(wrapper.find('details').exists()).toBe(false)
      expect(wrapper.get('[role=status]').text()).toContain('现金估值已过期，显示上次结果。')
      expect(wrapper.get('time').text()).toContain('18:00:00')
    } finally {
      wrapper.unmount()
    }
  })

  it('groups stale and failed sources into one collapsed notice with individual timestamps', () => {
    const failedAt = '2026-11-10T11:30:00Z'
    const failed = snapshotMetadata({ display_snapshot: { ...raw.display_snapshot, state: 'ERROR', generated_at: failedAt,
      valid_until: '2026-11-10T11:30:30Z' } })
    const wrapper = mount(SnapshotWarning, { props: { sources: [
      { label: '估值与风险', snapshot: expired },
      { label: '长期目标', snapshot: failed },
      { label: '现金配置', snapshot: null },
    ] } })
    try {
      const details = wrapper.get('details')
      expect(details.attributes('open')).toBeUndefined()
      expect(details.get('summary').text()).toContain('2 项')
      expect(details.get('summary').text()).toContain('估值与风险、长期目标')
      expect(details.findAll('li').map(item => item.text())).toEqual([
        expect.stringContaining('估值与风险已过期'),
        expect.stringContaining('长期目标更新失败'),
      ])
      expect(details.findAll('time').map(time => time.attributes('datetime')))
        .toEqual([raw.display_snapshot.generated_at, failedAt])
      expect(details.findAll('time').map(time => time.text())).toEqual([
        expect.stringContaining('18:00:00'), expect.stringContaining('19:30:00'),
      ])
    } finally {
      wrapper.unmount()
    }
  })
})
