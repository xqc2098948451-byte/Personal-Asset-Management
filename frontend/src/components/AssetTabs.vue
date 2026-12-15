<script setup lang="ts">
defineProps<{ idPrefix?: string; modelValue: string; items: readonly { value: string; name: string }[] }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
function move(event: KeyboardEvent, items: readonly { value: string }[], current: string) {
  const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
  if (!delta) return
  event.preventDefault()
  const index = (items.findIndex(x => x.value === current) + delta + items.length) % items.length
  emit('update:modelValue', items[index]!.value)
  ;(event.currentTarget as HTMLElement).querySelectorAll<HTMLButtonElement>('button')[index]?.focus()
}
</script>
<template><div role="tablist" aria-label="资产内容" class="asset-tabs" @keydown="move($event, items, modelValue)">
<button v-for="item in items" :key="item.value" type="button" role="tab"
  :id="idPrefix ? idPrefix + '-tab-' + item.value : undefined"
  :aria-controls="idPrefix ? idPrefix + '-panel-' + item.value : undefined"
  :data-tab="item.value" :aria-selected="item.value === modelValue" :tabindex="item.value === modelValue ? 0 : -1" @click="$emit('update:modelValue', item.value)">{{ item.name }}</button>
</div></template>
