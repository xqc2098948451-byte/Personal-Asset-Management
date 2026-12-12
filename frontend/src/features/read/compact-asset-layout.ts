import { computed, onMounted, onScopeDispose, ref, watch, type Ref } from 'vue'

// Preserve a single mounted table or card list, including pagination and focus.
export function useCompactAssetLayout(container?: Ref<HTMLElement | null>, threshold = 800) {
  const viewport = window.matchMedia?.(container ? '(max-width: 650px)' : '(max-width: 900px)')
  const compact = ref(viewport?.matches ?? false)
  const update = (event: MediaQueryListEvent) => { compact.value = event.matches }
  viewport?.addEventListener('change', update)
  onScopeDispose(() => viewport?.removeEventListener('change', update))
  const narrow = ref(false)
  const frame = container ?? ref<HTMLElement | null>(null)
  if (!container) onMounted(() => { frame.value = document.getElementById('main-content') })
  if (typeof ResizeObserver !== 'undefined') {
    watch(frame, (element, _, cleanup) => {
      if (!element) return
      const observer = new ResizeObserver(entries => {
        const width = entries[0]?.contentRect.width
        if (width) narrow.value = width <= threshold
      })
      observer.observe(element)
      cleanup(() => observer.disconnect())
    }, { immediate:true })
  }
  return computed(() => compact.value || narrow.value)
}
