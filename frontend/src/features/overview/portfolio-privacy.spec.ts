import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { expect, it } from 'vitest'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import PortfolioHoldingsOverview from './PortfolioHoldingsOverview.vue'
import { privacyMode, togglePrivacy } from '../theme/privacy'
import { amount } from '../read/format'

it('展开后才请求持仓，隐私切换保留百分比', async () => {
  const client = fixtureTransport()
  const wrapper = mount(PortfolioHoldingsOverview, { props: { client, snapshot: wire.assets.overview } })
  expect(client.calls).toHaveLength(0)
  const details = wrapper.get('details')
  details.element.open = true
  await details.trigger('toggle')
  await flushPromises()
  expect(client.calls.map(c => c.path)).toEqual(expect.arrayContaining(['/api/v1/equity/', '/api/v1/gold/', '/api/v1/bonds/']))
  expect(wrapper.find('tbody tr').exists()).toBe(true)
  const previous = privacyMode.value
  try {
    if (!previous) togglePrivacy()
    await nextTick()
    expect(localStorage.getItem('pam-privacy-mode')).toBe('on')
    expect(document.documentElement.dataset.pamPrivacy).toBe('on')
    expect(wrapper.text()).toContain('****')
    expect(amount('1234.56')).toBe('****')
    expect(amount('0.25', 'fraction')).toContain('25')
    togglePrivacy()
    await nextTick()
    expect(wrapper.text()).not.toContain('****')
  } finally {
    if (privacyMode.value !== previous) togglePrivacy()
    wrapper.unmount()
  }
})
