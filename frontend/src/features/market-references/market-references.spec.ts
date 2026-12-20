import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import { ApiError } from '../../api/client'
import { fixtureTransport } from '../../../tests/fixtures/read'

for (const [route, View] of Object.entries({ equity: EquityView, gold: GoldView })) {
  it.each([true, false])(route + ' omits retired quotes with valuation availability %s', async available => {
    const path = '/api/v1/' + route + '/'
    const transport = fixtureTransport(available ? {} : { [path]: new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE') })
    const wrapper = mount(View, { props: { transport }, global: { stubs: { ManualControls: true, FundPool: true, GoldFundPool: true } } })
    await flushPromises()
    const paths = transport.calls.map(call => call.path.split('?')[0])
    expect(paths).toContain(path)
    expect(paths).not.toContain('/api/v1/market-references/')
    expect(paths).not.toContain('/api/v1/market/references/')
    expect(wrapper.find('[aria-label="参考行情"]').exists()).toBe(false)
    wrapper.unmount()
  })
}
