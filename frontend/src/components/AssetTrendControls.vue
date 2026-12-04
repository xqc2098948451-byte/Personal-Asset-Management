<script setup lang="ts">
import { assetCategories } from '../features/overview/trend'
import type { AssetCategory } from '../features/read/daily-assets'

const category = defineModel<AssetCategory>({ required: true })
</script>

<template>
  <div class="trend-periods asset-trend-controls" role="group" aria-label="资产类别">
    <button v-for="(asset, key) in assetCategories" :key="key" type="button" :aria-pressed="category === key" @click="category = key">{{ asset.label }}</button>
  </div>
</template>

<style scoped>
.asset-trend-controls { flex-wrap: wrap; }
</style>
