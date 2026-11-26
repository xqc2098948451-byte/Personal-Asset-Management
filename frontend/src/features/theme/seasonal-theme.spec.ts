import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

beforeEach(() => {
  vi.resetModules()
  localStorage.clear()
  sessionStorage.clear()
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-11-26T00:00:00Z'))
})

afterEach(() => {
  vi.useRealTimers()
  delete document.documentElement.dataset.theme
  delete document.documentElement.dataset.season
})

describe('seasonal theme', () => {
  it.each([
    ['2025-02-02T15:59:59Z', 'winter'], ['2025-02-02T16:00:00Z', 'spring'],
    ['2026-02-03T15:59:59Z', 'winter'], ['2026-02-03T16:00:00Z', 'spring'],
    ['2026-05-04T15:59:59Z', 'spring'], ['2026-05-04T16:00:00Z', 'summer'],
    ['2026-08-06T15:59:59Z', 'summer'], ['2026-08-06T16:00:00Z', 'autumn'],
    ['2026-11-06T15:59:59Z', 'autumn'], ['2026-11-06T16:00:00Z', 'winter'],
  ])('resolves %s in Asia/Shanghai solar terms as %s', async (date, expected) => {
    const { resolveSeason } = await import('./seasonal-theme')
    expect(resolveSeason(new Date(date))).toBe(expected)
  })

  it('initializes light and auto without writing or removing storage keys', async () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const removeItem = vi.spyOn(Storage.prototype, 'removeItem')
    const clear = vi.spyOn(Storage.prototype, 'clear')
    const preferences = await import('./seasonal-theme')
    preferences.applySeasonalTheme()

    expect(preferences.theme.value).toBe('light')
    expect(preferences.seasonMode.value).toBe('auto')
    expect(document.documentElement.dataset).toMatchObject({ theme: 'light', season: 'winter' })
    expect([localStorage.length, sessionStorage.length]).toEqual([0, 0])
    expect(setItem).not.toHaveBeenCalled()
    expect(removeItem).not.toHaveBeenCalled()
    expect(clear).not.toHaveBeenCalled()
  })

  it('persists explicit preferences, restores them, and removes keys on reset', async () => {
    const preferences = await import('./seasonal-theme')
    preferences.toggleTheme()
    preferences.setSeasonMode('spring')
    expect(localStorage.getItem('pam-theme')).toBe('dark')
    expect(localStorage.getItem('pam-season-mode')).toBe('spring')

    vi.resetModules()
    const restored = await import('./seasonal-theme')
    restored.applySeasonalTheme()
    expect(document.documentElement.dataset).toMatchObject({ theme: 'dark', season: 'spring' })
    vi.setSystemTime(new Date('2026-11-30T16:00:00Z'))
    restored.refreshCalendarSeason()
    expect(restored.season.value).toBe('spring')

    restored.toggleTheme()
    restored.setSeasonMode('auto')
    restored.applySeasonalTheme()
    expect(document.documentElement.dataset).toMatchObject({ theme: 'light', season: 'winter' })
    expect([localStorage.length, sessionStorage.length]).toEqual([0, 0])
  })
})
