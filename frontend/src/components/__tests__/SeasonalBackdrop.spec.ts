import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import SeasonalBackdrop from '../SeasonalBackdrop.vue'

describe('ambient backdrop', () => {
  it('renders one decorative canvas without loading painting assets', () => {
    const wrapper = mount(SeasonalBackdrop)

    expect(wrapper.attributes('aria-hidden')).toBe('true')
    expect(wrapper.element.children).toHaveLength(0)
    expect(wrapper.attributes('style')).toBeUndefined()
    wrapper.unmount()
  })
})
