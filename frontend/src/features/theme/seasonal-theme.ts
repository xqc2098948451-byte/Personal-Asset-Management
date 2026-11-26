import { computed, readonly, ref } from 'vue'

export type Theme = 'light' | 'dark'
export type Season = 'spring' | 'summer' | 'autumn' | 'winter'
export type SeasonMode = 'auto' | Season

export const seasonLabels = {
  auto: '自动', spring: '春', summer: '夏', autumn: '秋', winter: '冬',
} satisfies Record<SeasonMode, string>

const themeKey = 'pam-theme'
const seasonKey = 'pam-season-mode'
const shanghaiMonth = new Intl.DateTimeFormat('en', { timeZone: 'Asia/Shanghai', month: 'numeric' })

export function resolveSeason(date = new Date()): Season {
  const month = Number(shanghaiMonth.format(date))
  if (month >= 3 && month <= 5) return 'spring'
  if (month >= 6 && month <= 8) return 'summer'
  if (month >= 9 && month <= 11) return 'autumn'
  return 'winter'
}

function readPreference(key: string) {
  try { return window.localStorage.getItem(key) }
  catch { return null }
}

function savePreference(key: string, value: string, defaultValue: string) {
  try {
    if (value === defaultValue) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, value)
  } catch {
    // The current page still honors the preference when browser storage is unavailable.
  }
}

const activeTheme = ref<Theme>(readPreference(themeKey) === 'dark' ? 'dark' : 'light')
const savedSeason = readPreference(seasonKey)
const activeSeasonMode = ref<SeasonMode>(
  savedSeason && Object.hasOwn(seasonLabels, savedSeason) ? savedSeason as SeasonMode : 'auto',
)
const calendarSeason = ref(resolveSeason())

export const theme = readonly(activeTheme)
export const seasonMode = readonly(activeSeasonMode)
export const season = computed(() => seasonMode.value === 'auto' ? calendarSeason.value : seasonMode.value)

export function applySeasonalTheme() {
  document.documentElement.dataset.theme = theme.value
  document.documentElement.dataset.season = season.value
}

export function refreshCalendarSeason() {
  calendarSeason.value = resolveSeason()
}

export function toggleTheme() {
  activeTheme.value = theme.value === 'light' ? 'dark' : 'light'
  savePreference(themeKey, theme.value, 'light')
}

export function setSeasonMode(mode: SeasonMode) {
  if (mode === 'auto') refreshCalendarSeason()
  activeSeasonMode.value = mode
  savePreference(seasonKey, mode, 'auto')
}
