<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElDrawer } from 'element-plus/es/components/drawer/index.mjs'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<{
  mode?: 'drawer' | 'sheet' | 'inline'; as?: 'div' | 'section' | 'details'; modelValue?: boolean;
  title?: string; busy?: boolean; backdropClass?: string; initialFocus?: string;
  beforeClose?: (done: () => void) => void;
}>(), { mode: 'drawer', as: 'div' })
const emit = defineEmits<{ close: []; closed: [] }>()
const backdrop = ref<HTMLElement>(), dialog = ref<HTMLElement>()
const background = new Map<HTMLElement, string | null>()
let opener: HTMLElement | null = null
let pointerStartedOutside = false

function close() { if (!props.busy) emit('close') }
function backdropClick(event: MouseEvent) {
  const outside = pointerStartedOutside || event.detail === 0
  pointerStartedOutside = false
  if (outside) close()
}
function focusable() {
  return Array.from(dialog.value?.querySelectorAll<HTMLElement>('button,input,select,textarea,a[href],summary,[tabindex]') ?? [])
    .filter(element => (element.tabIndex >= 0 || element.matches('summary')) && !element.matches(':disabled')
      && !element.closest('[inert],[hidden]') && (!element.closest('details:not([open])') || element.matches('summary'))
      && element.getAttribute('type') !== 'hidden')
}
function trapFocus(event: FocusEvent) {
  if (dialog.value?.isConnected && !dialog.value.contains(event.target as Node)) (focusable()[0] ?? dialog.value).focus()
}
function handleKey(event: KeyboardEvent) {
  if (!dialog.value?.isConnected) return
  if (event.key === 'Escape') {
    event.preventDefault(); event.stopPropagation(); close(); return
  }
  if (event.key !== 'Tab') return
  const fields = focusable(), first = fields[0], last = fields.at(-1), active = document.activeElement as HTMLElement
  if (!first) { event.preventDefault(); dialog.value.focus() }
  else if (event.shiftKey && (active === first || !fields.includes(active))) { event.preventDefault(); last?.focus() }
  else if (!event.shiftKey && (active === last || !fields.includes(active))) { event.preventDefault(); first.focus() }
}
onMounted(() => {
  if (props.mode !== 'sheet') return
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  for (let branch = backdrop.value; branch?.parentElement; branch = branch.parentElement) {
    for (const sibling of branch.parentElement.children) {
      if (sibling !== branch && sibling instanceof HTMLElement) {
        background.set(sibling, sibling.getAttribute('inert'))
        sibling.setAttribute('inert', '')
      }
    }
    if (branch.parentElement === document.body) break
  }
  document.addEventListener('keydown', handleKey, true)
  document.addEventListener('focusin', trapFocus, true)
  void nextTick(() => {
    if (!dialog.value?.isConnected) return
    const fields = focusable()
    const initial = props.initialFocus && dialog.value.querySelector<HTMLElement>(props.initialFocus)
    const target = initial && fields.includes(initial) ? initial : fields[0] ?? dialog.value
    target.focus()
  })
})
onBeforeUnmount(() => {
  if (props.mode !== 'sheet') return
  document.removeEventListener('keydown', handleKey, true)
  document.removeEventListener('focusin', trapFocus, true)
  for (const [element, value] of background) {
    if (value === null) element.removeAttribute('inert')
    else element.setAttribute('inert', value)
  }
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <ElDrawer v-if="mode === 'drawer'" v-bind="$attrs" :model-value="modelValue" :title="title"
    :before-close="beforeClose" @close="emit('close')" @closed="emit('closed')"><slot /></ElDrawer>
  <div v-else-if="mode === 'sheet'" ref="backdrop" :class="backdropClass"
    @mousedown="pointerStartedOutside = $event.target === $event.currentTarget" @click.self="backdropClick">
    <section ref="dialog" v-bind="$attrs" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1"><slot /></section>
  </div>
  <component :is="as" v-else v-bind="$attrs"><slot /></component>
</template>
