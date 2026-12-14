import { ref, watch } from 'vue'

const key = 'pam-privacy-mode'
function initial() {
  try { return localStorage.getItem(key) === 'on' } catch { return false }
}
export const privacyMode = ref(initial())
watch(privacyMode, enabled => {
  if (typeof document !== 'undefined') document.documentElement.dataset.pamPrivacy = enabled ? 'on' : 'off'
}, { immediate: true, flush: 'sync' })
export function togglePrivacy() {
  privacyMode.value = !privacyMode.value
  try { localStorage.setItem(key, privacyMode.value ? 'on' : 'off') } catch { /* 当前页面仍生效 */ }
}
export const maskMoney = (value: string) => privacyMode.value ? '****' : value
