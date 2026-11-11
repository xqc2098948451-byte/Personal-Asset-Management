import { describe, expect, it } from 'vitest'
import { snapshotCurrent, snapshotMetadata } from './display-snapshot'

describe('persisted projection freshness', () => {
  const raw = { display_snapshot: { schema_version: 1, scope: 'SYSTEM', state: 'CURRENT',
    generated_at: '2026-11-10T10:00:00Z', valid_until: '2026-11-10T10:00:30Z', version: 'v1', reason: null } }
  it('does not turn a successful HTTP read into proof of a current healthy system', () => {
    expect(snapshotCurrent(snapshotMetadata(raw), Date.parse('2026-11-10T10:00:10Z'))).toBe(true)
    expect(snapshotCurrent(snapshotMetadata(raw), Date.parse('2026-11-10T10:00:30Z'))).toBe(false)
    expect(snapshotCurrent(snapshotMetadata({ display_snapshot: { ...raw.display_snapshot, state: 'ERROR' } }), 0)).toBe(false)
  })
  it('keeps legacy responses compatible but rejects malformed new metadata', () => {
    expect(snapshotCurrent(snapshotMetadata({}), Date.now())).toBe(true)
    expect(() => snapshotMetadata({ display_snapshot: { state: 'CURRENT' } })).toThrow()
  })
})
