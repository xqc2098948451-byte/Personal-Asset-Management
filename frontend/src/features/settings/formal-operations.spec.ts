import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { wire } from '../../../tests/fixtures/read'
import { adminSettingsData, settingsData } from './contracts'
import FormalOperations from './FormalOperations.vue'

const settings = wire.assets.settings.data
const occurredAt = '2026-11-26T13:09:00Z'
const release = { ...settings.software_release, status: 'HEALTHY', reason: null, event: 'RELEASE',
  release_ref: 'be23a92170fc5e1fef912e7483f1e80b436c1ce0', occurred_at: occurredAt }

describe('formal software release', () => {
  it.each([
    { fields: { ...release, app_version: 'v1.0.0' }, primary: 'v1.0.0', trace: 'be23a921', time: occurredAt },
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

  it.each([['3', 'v3'], ['v3', 'v3'], ['UDR004-v1', 'UDR004-v1']])('displays retention version %s as %s', (version, expected) => {
    const policy = settings.retention_policy
    const wrapper = mount(FormalOperations, { props: {
      health: null, settings: adminSettingsData({ ...settings, retention_policy: { ...policy, config: { ...policy.config, version } } }),
      now: Date.parse(occurredAt),
    } })
    const row = wrapper.findAll('#formal-maintenance ~ dl > div').find(item => item.get('dt').text() === '留存策略')!
    expect(row.get('dd').element.firstChild?.textContent?.trim()).toBe(expected)
    wrapper.unmount()
  })
})
