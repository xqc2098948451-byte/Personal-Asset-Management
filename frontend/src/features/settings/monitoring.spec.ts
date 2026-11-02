import { describe, expect, it } from 'vitest'
import { clone, wire } from '../../../tests/fixtures/read'
import { readSystem, healthData } from './contracts'
import { checkDay, currentIssues, groupIssues } from './monitoring'

describe('current monitoring issues', () => {
  it('keeps only current problems, excludes disabled sources, and groups by check day', () => {
    const raw = clone(wire.assets.health)
    Object.assign(raw.data.scheduler, { status: 'DEGRADED', reason: 'LEASE_EXPIRED', observed_at: '2026-11-02T00:00:00+08:00' })
    Object.assign(raw.data.collectors.sources[0], { status: 'FAILED', last_attempt_at: '2026-11-01T23:00:00+08:00' })
    const health = readSystem(raw, healthData)
    const issues = currentIssues(health, null, '2026-11-02T12:00:00+08:00')
    expect(issues.some(row => row.id === 'database')).toBe(false)
    expect(issues.find(row => row.id === 'scheduler')?.status).toBe('异常')
    expect(issues.find(row => row.id.startsWith('source:'))?.businessDate).toBe('2026-10-12')
    const groups = groupIssues(issues)
    expect(groups[0]?.day).toBe('2026-11-02')
    expect(groups.some(group => group.categories.some(category => category.name === '数据源'))).toBe(true)
  })
  it('treats absent check dates and unreadable health as unknown, never healthy', () => {
    expect(checkDay(null)).toBe('检查日期未知')
    expect(currentIssues(null, null, null)).toEqual([])
  })
  it('summarizes repeated risk data failures by affected module', () => {
    const issues = currentIssues(null, wire.assets.risk.data as never, '2026-11-02T12:00:00+08:00')
    expect(issues.length).toBeLessThan(wire.assets.risk.data.data_issues.length)
    expect(issues.some(item => item.source.includes('项规则'))).toBe(true)
    expect(issues.every(item => item.source !== 'current')).toBe(true)
  })
})
