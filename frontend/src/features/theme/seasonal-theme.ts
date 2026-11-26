import { computed, readonly, ref } from 'vue'

export type Theme = 'light' | 'dark'
export type Season = 'spring' | 'summer' | 'autumn' | 'winter'
export type SeasonMode = 'auto' | Season

export const seasonLabels = {
  auto: '自动', spring: '春', summer: '夏', autumn: '秋', winter: '冬',
} satisfies Record<SeasonMode, string>

const themeKey = 'pam-theme'
const seasonKey = 'pam-season-mode'
const shanghaiDate = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

function solarLongitude(jd: number): number {
  const T = (jd - 2451545.0) / 36525.0
  const L0 = (280.46646 + 36000.76983 * T + 0.0003032 * T * T) % 360
  const M = ((357.52911 + 35999.05029 * T - 0.0001537 * T * T) * Math.PI) / 180
  const C = (1.914602 - 0.004817 * T - 0.000014 * T * T) * Math.sin(M)
    + (0.019993 - 0.000101 * T) * Math.sin(2 * M)
    + 0.000289 * Math.sin(3 * M)
  const omega = ((125.04 - 1934.136 * T) * Math.PI) / 180
  return (((L0 + C - 0.00569 - 0.00478 * Math.sin(omega)) % 360) + 360) % 360
}

function solarTermKey(year: number, monthGuess: number, targetDeg: number): number {
  let jd = Date.UTC(year, monthGuess - 1, 5, 12, 0, 0) / 86400000 + 2440587.5
  for (let i = 0; i < 6; i++) {
    let diff = solarLongitude(jd) - targetDeg
    if (diff > 180) diff -= 360
    if (diff < -180) diff += 360
    jd -= (diff * 365.2422) / 360
  }
  const d = new Date((jd - 2440587.5) * 86400000 + 8 * 3600000)
  return (d.getUTCMonth() + 1) * 100 + d.getUTCDate()
}

export function resolveSeason(date = new Date()): Season {
  const [yearText = '2026', monthText = '1', dayText = '1'] = shanghaiDate.format(date).split('-')
  const year = Number(yearText)
  const md = Number(monthText) * 100 + Number(dayText)
  if (md < solarTermKey(year, 2, 315)) return 'winter'
  if (md < solarTermKey(year, 5, 45)) return 'spring'
  if (md < solarTermKey(year, 8, 135)) return 'summer'
  if (md < solarTermKey(year, 11, 225)) return 'autumn'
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
