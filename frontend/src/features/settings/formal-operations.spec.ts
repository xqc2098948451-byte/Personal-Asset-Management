import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { wire } from '../../../tests/fixtures/read'
import { adminHealthData, adminSettingsData, settingsData } from './contracts'
import FormalOperations from './FormalOperations.vue'

const settings = wire.assets.settings.data
const occurredAt = '2026-11-26T13:09:00Z'
const release = { ...settings.software_release, status: 'HEALTHY', reason: null, event: 'RELEASE',
  release_ref: 'be23a92170fc5e1fef912e7483f1e80b436c1ce0', occurred_at: occurredAt }

describe('formal operations severity', () => {
  it.each([
    [0, 'danger'], [1, 'warn'], [2 * 86_400_000, 'warn'], [2 * 86_400_000 + 1, 'normal'],
  ])('marks TLS with %i ms remaining as %s', (milliseconds, level) => {
    const now = Date.parse(occurredAt)
    const health = adminHealthData({
      ...wire.assets.health.data,
      formal_runtime: {
        status: 'HEALTHY', reason: null, sampled_at: null, https_reachable: true,
        tls_not_after: new Date(now + milliseconds).toISOString(),
        memory_available_bytes: 25, memory_total_bytes: 100, disk_free_bytes: 10, disk_total_bytes: 100,
        storage_guard: null, stop_requested: null, units: {},
      },
      formal_business: { accounts: 4, assessed: 3, bond_duration: 1, bond_ytm: 0, purchase_execution: 2,
        snapshot_period: '2026-10', snapshot_due: true, snapshot_missing: 3 },
    })
    const wrapper = mount(FormalOperations, { props: { health, settings: null, now } })
    expect(wrapper.get('.tls-expiry').attributes('data-level')).toBe(level)
    expect(wrapper.findAll('progress').map(bar => bar.attributes('data-level'))).toEqual(['warn', 'danger'])
    expect(wrapper.findAll('.business-gap').map(gap => gap.text())).toEqual(['1 个账户', '2 个账户', '3 个账户'])
    wrapper.unmount()
  })
})

describe('formal software release', () => {
  it.each([
    { fields: { ...release, app_version: 'v1.6.0' }, primary: 'v1.6.0', trace: 'be23a921', time: occurredAt },
    { fields: { ...release, app_version: null }, primary: release.release_ref, trace: null, time: occurredAt },
    { fields: release, primary: release.release_ref, trace: null, time: occurredAt },
    { fields: settings.software_release, primary: '暂无正式记录', trace: null, time: null },
    { fields: { ...settings.software_release, app_version: 'v1.0.0' }, primary: 'v1.0.0', trace: null, time: null },
  ])('shows $primary as the main release value', ({ fields, primary, trace, time }) => {
    const wrapper = mount(FormalOperations, { props: {
      health: null, settings: adminSettingsData({ ...settings, software_release: fields }), now: Date.parse(occurredAt),
    } })
    const row = wrapper.findAll('#formal-maintenance ~ dl > div').find(item => item.get('dt').text() === '最近发布')!
    expect(row.get('dd > span').text()).toBe(primary)
    if (trace) expect(row.get('.release-trace').attributes('title')).toBe(release.release_ref)
    expect(row.findAll('dd > small').map(item => item.text())).toEqual([
      ...(trace ? [trace] : []), ...(time ? ['2026-11-26 21:09:00（北京时间）'] : []), '最近维护或恢复 未提供',
    ])
    expect(row.element.querySelector('time')?.getAttribute('datetime') ?? null).toBe(time)
    wrapper.unmount()
  })

  it.each([adminSettingsData, settingsData])('decodes only a valid optional software version', decode => {
    expect(decode(settings).software_release.app_version).toBeNull()
    expect(decode({ ...settings, software_release: { ...release, app_version: 'v1.0.0' } }).software_release.app_version).toBe('v1.0.0')
    expect(() => decode({ ...settings, software_release: { ...release, app_version: 'D:/private/VERSION' } })).toThrow()
  })

  it.each([
    ['3', 'v3'], ['v3', 'v3'], ['UDR004-v1', 'UDR004-v1'],
    ['FORMAL-PUBLIC-COLLECTION-V1', '正式公共采集留存策略 v1'],
  ])('displays retention version %s as %s', (version, expected) => {
    const policy = settings.retention_policy
    const wrapper = mount(FormalOperations, { props: {
      health: null, settings: adminSettingsData({ ...settings, retention_policy: { ...policy, config: { ...policy.config, version } } }),
      now: Date.parse(occurredAt),
    } })
    const row = wrapper.findAll('#formal-maintenance ~ dl > div').find(item => item.get('dt').text() === '留存策略')!
    expect(row.get('dd > span').text()).toBe(expected)
    expect(row.get('dd > span').attributes('title')).toBe(version)
    expect(row.get('small').text()).toBe('尚未触发清理')
    wrapper.unmount()
  })
})

it('explains suppressed cohort counts once and distinguishes a snapshot that is not due', () => {
  const health = adminHealthData({
    ...wire.assets.health.data,
    formal_business: { accounts: 2, assessed: 2, bond_duration: null, bond_ytm: null, purchase_execution: null,
      snapshot_period: '2026-10', snapshot_due: false, snapshot_missing: null },
  })
  const wrapper = mount(FormalOperations, { props: { health, settings: null, now: Date.parse(occurredAt) } })
  const summary = wrapper.get('[aria-labelledby="formal-business"]')
  expect(summary.text()).toContain('纳入汇总的启用账户数或分组人数低于阈值（隐私保护暂不汇总）')
  expect(summary.text()).toContain('尚未到月末快照窗口，或本期作业尚无成功回执')
  expect(summary.text()).not.toContain('汇总样本不足')
  wrapper.unmount()
})
