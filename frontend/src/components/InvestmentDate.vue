<script setup lang="ts">
defineProps<{ date?: string }>()
</script>

<template>
  <div class="investment-date">估值业务日 <time v-if="date" :datetime="date">{{ date }}</time><span v-else>未提供</span></div>
</template>

<style src="../features/read/investment.css"></style>
