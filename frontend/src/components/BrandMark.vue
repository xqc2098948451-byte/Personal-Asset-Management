<script setup lang="ts">
const props = defineProps<{
  size?: number
  variant?: 'mark' | 'hero' | 'monochrome'
}>()
</script>

<template>
  <svg class="ledger-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false"
    :width="props.size ?? (variant === 'hero' ? 62 : 24)"
    :height="props.size ?? (variant === 'hero' ? 62 : 24)">
    <path v-if="variant === 'monochrome'" fill="currentColor" fill-rule="evenodd"
      d="M4 6Q4 2 8 2H24Q28 2 28 6V26Q28 30 24 30H8Q4 30 4 26ZM8 5H10V21H8ZM9 23H26V25H9Q7 25 7 26Q7 27 9 27H25V28.5H9Q5.5 28.5 5.5 26Q5.5 23 9 23ZM17.5 3.5H23.5V12L20.5 10L17.5 12Z" />
    <g v-else>
      <path fill="var(--ledger-cover)" d="M4 6Q4 2 8 2H24Q28 2 28 6V26Q28 30 24 30H8Q4 30 4 26Z" />
      <path fill="var(--ledger-sheet)" d="M8 5H10V21H8ZM9 23H26V25H9Q7 25 7 26Q7 27 9 27H25V28.5H9Q5.5 28.5 5.5 26Q5.5 23 9 23ZM16 2H25V15L20.5 12L16 15Z" />
      <path fill="var(--ledger-ribbon)" d="M17.5 2H23.5V12L20.5 10L17.5 12Z" />
    </g>
  </svg>
</template>

<style scoped>
.ledger-mark { flex: none; --ledger-cover: #344B60; --ledger-sheet: #FCFAF5; --ledger-ribbon: #285996; }
:global(html[data-theme="dark"] .ledger-mark) { --ledger-cover: #AAC7FF; --ledger-sheet: #0D1017; --ledger-ribbon: #5F84B8; }
</style>
