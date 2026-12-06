import { onScopeDispose, ref } from 'vue'

// Keep the card views on the same breakpoint as the app shell and asset CSS.
export function useCompactAssetLayout() {
  const viewport = window.matchMedia?.('(max-width: 650px)')
  const compact = ref(viewport?.matches ?? false)
  const update = (event: MediaQueryListEvent) => { compact.value = event.matches }
  viewport?.addEventListener('change', update)
  onScopeDispose(() => viewport?.removeEventListener('change', update))
  return compact
}
