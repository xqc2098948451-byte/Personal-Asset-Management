import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

beforeEach(() => {
  vi.resetModules()
  localStorage.clear()
})

afterEach(() => {
  delete document.documentElement.dataset.theme
  delete document.documentElement.dataset.season
})

describe('theme preferences', () => {
  it('defaults to light and ignores existing season preferences without rewriting storage', async () => {
    localStorage.setItem('pam-season-mode', 'winter')
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const removeItem = vi.spyOn(Storage.prototype, 'removeItem')
    const preferences = await import('./seasonal-theme')
    preferences.applyTheme()

    expect(document.documentElement.dataset.theme).toBe('light')
    expect(document.documentElement.dataset.season).toBeUndefined()
    expect(localStorage.getItem('pam-season-mode')).toBe('winter')
    expect(setItem).not.toHaveBeenCalled()
    expect(removeItem).not.toHaveBeenCalled()
  })

  it('restores the existing dark preference and removes it when returning to light', async () => {
    const preferences = await import('./seasonal-theme')
    preferences.toggleTheme()
    expect(localStorage.getItem('pam-theme')).toBe('dark')

    vi.resetModules()
    const restored = await import('./seasonal-theme')
    restored.applyTheme()
    expect(document.documentElement.dataset.theme).toBe('dark')

    restored.toggleTheme()
    restored.applyTheme()
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('pam-theme')).toBeNull()
  })
})
