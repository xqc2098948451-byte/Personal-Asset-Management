<script setup lang="ts">
defineProps<{ label: string; options: readonly { value: string; name: string }[] }>()
const selected = defineModel<string>({ required: true })
</script>

<template>
  <div class="read-actions filter-choices bond-filter-row pam-chips" role="group" :aria-label="label">
    <button class="pam-chip" v-for="option in options" :key="option.value" type="button"
      :aria-pressed="selected === option.value" @click="selected = option.value">{{ option.name }}</button>
  </div>
</template>

<style scoped>
.bond-filter-row { min-width: 0; max-width: 100%; flex-wrap: nowrap; overflow-x: auto; padding: 2px; }
.bond-filter-row > button { flex: none; white-space: nowrap; }
.bond-filter-row > button:focus-visible { outline-offset: -2px; }
</style>
