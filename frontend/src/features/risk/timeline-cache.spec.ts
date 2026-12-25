import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import RiskTimeline from './RiskTimeline.vue'

it('removes only legacy risk markers and does not restore previous run findings', async () => {
  const client = fixtureTransport({ '/api/v1/risk/?current_or_resolved=current': wire.assets.risk })
  localStorage.setItem('pam:risk:last-seen:1', 'old')
  localStorage.setItem('pam:risk:last-seen:2', 'old')
  localStorage.setItem('pam:risk:test-other', 'keep')
  const view = mount(RiskTimeline, { props: { client, open: true, runId: 'first' } })
  await flushPromises()
  expect(localStorage.getItem('pam:risk:last-seen:1')).toBeNull()
  expect(localStorage.getItem('pam:risk:last-seen:2')).toBeNull()
  expect(localStorage.getItem('pam:risk:test-other')).toBe('keep')
  localStorage.removeItem('pam:risk:test-other')
  expect(view.find('details').exists()).toBe(true)
  await view.setProps({ runId: 'second' })
  expect(view.find('details').exists()).toBe(false)
  view.unmount()
})
