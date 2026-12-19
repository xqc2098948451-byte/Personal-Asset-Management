<script setup lang="ts">
import { computed, ref } from 'vue'
import { privacyMode } from '../theme/privacy'

const amount = defineModel<string>({ required: true })
const editing = ref(false)
// Only substitute the displayed value. Empty required fields must stay empty.
const display = computed({
  get: () => privacyMode.value && !editing.value && amount.value ? '****' : amount.value,
  set: (value: string) => { amount.value = value },
})
</script>

<template>
  <input v-model="display" type="text" inputmode="decimal" autocomplete="off"
    @focus="editing = true" @blur="editing = false">
</template>
