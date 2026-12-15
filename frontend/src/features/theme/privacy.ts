import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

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

// Reveal state belongs to the mounted section only, never to its saved draft.
export function useAmountReveal() {
  const revealed = ref(false)
  const masked = computed(() => privacyMode.value && !revealed.value)
  const hide = () => { revealed.value = false }
  function leave(event: FocusEvent) {
    if (!(event.relatedTarget instanceof Node && (event.currentTarget as Element).contains(event.relatedTarget))) hide()
  }
  watch(privacyMode, hide, { flush: 'sync' })
  onMounted(() => window.addEventListener('blur', hide))
  onBeforeUnmount(() => window.removeEventListener('blur', hide))
  const displayMoney = (value: string) => masked.value ? '****' : value
  return { masked, revealed, hide, leave, displayMoney }
}
