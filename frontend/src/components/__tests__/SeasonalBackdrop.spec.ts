import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import SeasonalBackdrop from '../SeasonalBackdrop.vue'
import { setSeasonMode, theme, toggleTheme } from '../../features/theme/seasonal-theme'

describe('SeasonalBackdrop', () => {
  let matchesMobile = false
  let listeners: Array<(event: MediaQueryListEvent) => void> = []
  const originalMatchMedia = window.matchMedia
  const originalImage = window.Image

  beforeEach(() => {
    matchesMobile = false
    listeners = []
    setSeasonMode('spring')
    if (theme.value === 'dark') toggleTheme()

    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: matchesMobile,
      media: query,
      onchange: null,
      addEventListener: (_: string, cb: (event: MediaQueryListEvent) => void) => {
        listeners.push(cb)
      },
      removeEventListener: (_: string, cb: (event: MediaQueryListEvent) => void) => {
        listeners = listeners.filter((item) => item !== cb)
      },
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })) as unknown as typeof window.matchMedia

    class MockImage {
      src = ''
      decode() {
        return Promise.resolve()
      }
    }
    window.Image = MockImage as unknown as typeof window.Image
  })

  afterEach(() => {
    window.matchMedia = originalMatchMedia
    window.Image = originalImage
    setSeasonMode('auto')
    if (theme.value === 'dark') toggleTheme()
  })

  it('uses desktop landscape painting on desktop viewports', () => {
    matchesMobile = false
    const wrapper = mount(SeasonalBackdrop)
    const style = wrapper.find('.seasonal-painting').attributes('style') || ''
    expect(style).toContain('spring-light.webp')
    expect(style).not.toContain('-mobile.webp')
    wrapper.unmount()
  })

  it('uses mobile portrait painting on mobile portrait viewports', () => {
    matchesMobile = true
    setSeasonMode('autumn')
    toggleTheme()
    const wrapper = mount(SeasonalBackdrop)
    const style = wrapper.find('.seasonal-painting').attributes('style') || ''
    expect(style).toContain('autumn-dark-mobile.webp')
    wrapper.unmount()
  })

  it('switches between desktop and mobile portrait paintings on viewport change', async () => {
    matchesMobile = false
    setSeasonMode('winter')
    const wrapper = mount(SeasonalBackdrop)
    expect(wrapper.find('.seasonal-painting').attributes('style')).toContain('winter-light.webp')

    listeners.forEach((cb) => cb({ matches: true } as MediaQueryListEvent))
    await nextTick()
    await Promise.resolve()
    await nextTick()

    expect(wrapper.find('.seasonal-painting').attributes('style')).toContain('winter-light-mobile.webp')
    wrapper.unmount()
  })
})
