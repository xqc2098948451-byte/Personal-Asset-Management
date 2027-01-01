<script setup lang="ts">
import { defineAsyncComponent, h, nextTick, onActivated, onDeactivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { registerOverlay } from '../mobile/android'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<{
  mode?: 'drawer' | 'sheet' | 'inline'; as?: 'div' | 'section' | 'details'; modelValue?: boolean;
  title?: string; busy?: boolean; backdropClass?: string; initialFocus?: string;
  beforeClose?: (done: () => void) => void;
}>(), { mode: 'drawer', as: 'div' })
const emit = defineEmits<{ close: []; closed: [] }>()
const backdrop = ref<HTMLElement>(), dialog = ref<HTMLElement>()
const background = new Map<HTMLElement, string | null>()
let layer: ReturnType<typeof registerOverlay> | undefined
function requestClose() {
  if (props.beforeClose) props.beforeClose(close)
  else close()
}
const ElDrawer = defineAsyncComponent({
  loader: async () => {
    const [component] = await Promise.all([
      import('element-plus/es/components/drawer/index.mjs'),
      import('element-plus/theme-chalk/base.css'),
      import('element-plus/theme-chalk/el-overlay.css'),
      import('element-plus/theme-chalk/el-drawer.css'),
    ])
    return component.ElDrawer
  },
  errorComponent: {
    inheritAttrs: false,
    setup() {
      watch(() => props.modelValue, open => { if (!open) emit('closed') }, { flush: 'post' })
      return () => props.modelValue
        ? h('div', { role: 'alert' }, [h('button', { type: 'button', onClick: requestClose }, '抽屉加载失败，关闭')])
        : null
    },
  },
  onError(_error, _retry, fail) { fail() },
})
const visited = ref(false)
watch(() => props.modelValue, open => { if (open) visited.value = true }, { immediate: true })
const active = ref(true)
watch(() => active.value && props.modelValue, open => {
  if (props.mode !== 'drawer') return
  if (open) layer = registerOverlay(requestClose)
  else { layer?.remove(); layer = undefined }
}, { immediate: true, flush: 'sync' })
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
  if (layer?.active() && dialog.value?.isConnected && !dialog.value.contains(event.target as Node)) (focusable()[0] ?? dialog.value).focus()
}
function handleKey(event: KeyboardEvent) {
  if (!layer?.active() || !dialog.value?.isConnected) return
  if (event.key !== 'Tab') return
  const fields = focusable(), first = fields[0], last = fields.at(-1), active = document.activeElement as HTMLElement
  if (!first) { event.preventDefault(); dialog.value.focus() }
  else if (event.shiftKey && (active === first || !fields.includes(active))) { event.preventDefault(); last?.focus() }
  else if (!event.shiftKey && (active === last || !fields.includes(active))) { event.preventDefault(); first.focus() }
}
function activate() {
  active.value = true
  if (props.mode !== 'sheet' || layer) return
  layer = registerOverlay(close)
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
    if (!layer?.active() || !dialog.value?.isConnected) return
    const fields = focusable()
    const initial = props.initialFocus && dialog.value.querySelector<HTMLElement>(props.initialFocus)
    const target = initial && fields.includes(initial) ? initial : fields[0] ?? dialog.value
    target.focus()
  })
}
function deactivate() {
  active.value = false
  pointerStartedOutside = false
  if (props.mode !== 'sheet') return
  document.removeEventListener('keydown', handleKey, true)
  document.removeEventListener('focusin', trapFocus, true)
  for (const [element, value] of background) {
    if (value === null) element.removeAttribute('inert')
    else element.setAttribute('inert', value)
  }
  background.clear()
  layer?.remove()
  layer = undefined
}
onMounted(activate)
onActivated(activate)
onDeactivated(deactivate)
onBeforeUnmount(deactivate)
</script>

<template>
  <ElDrawer v-if="visited && active && mode === 'drawer'" class="pam-overlay" v-bind="$attrs" :model-value="modelValue" :title="title"
    :close-on-press-escape="false" :before-close="beforeClose" @close="emit('close')" @closed="emit('closed')"><slot /></ElDrawer>
  <div v-else-if="mode === 'sheet'" ref="backdrop" class="pam-overlay-backdrop" :class="backdropClass"
    @mousedown="pointerStartedOutside = $event.target === $event.currentTarget" @click.self="backdropClick">
    <section ref="dialog" class="pam-overlay" v-bind="$attrs" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1"><slot /></section>
  </div>
  <component :is="as" v-else-if="mode === 'inline'" v-bind="$attrs"><slot /></component>
</template>
