import { readonly, ref } from 'vue'

// Legacy module name. Only the saved light/dark preference controls the palette.
export type Theme = 'light' | 'dark'

const themeKey = 'pam-theme'

function readTheme(): Theme {
  try {
    return window.localStorage.getItem(themeKey) === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

const activeTheme = ref(readTheme())
export const theme = readonly(activeTheme)

export function applyTheme() {
  document.documentElement.dataset.theme = theme.value
}

export function toggleTheme() {
  activeTheme.value = theme.value === 'light' ? 'dark' : 'light'
  try {
    if (theme.value === 'dark') window.localStorage.setItem(themeKey, theme.value)
    else window.localStorage.removeItem(themeKey)
  } catch {
    // Keep the live preference when browser storage is unavailable.
  }
}
