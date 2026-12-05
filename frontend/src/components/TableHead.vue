<script setup lang="ts">
defineProps<{ columns: readonly { label: string; class?: string }[]; explicitRoles?: boolean }>()
</script>

<template>
  <thead :role="explicitRoles ? 'rowgroup' : undefined"><tr :role="explicitRoles ? 'row' : undefined">
    <th v-for="column in columns" :key="column.label" scope="col"
      :role="explicitRoles ? 'columnheader' : undefined" :class="column.class">{{ column.label }}</th>
  </tr></thead>
</template>
