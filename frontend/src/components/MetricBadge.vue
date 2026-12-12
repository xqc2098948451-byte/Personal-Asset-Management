<script setup lang="ts">
import LineIcon from './LineIcon.vue'

defineProps<{ name: 'scale' | 'vault' | 'liability' | 'shield' | 'calendar' }>()
</script>

<template>
  <span class="category-badge tone-neutral" aria-hidden="true">
    <LineIcon :name="name" />
  </span>
</template>
