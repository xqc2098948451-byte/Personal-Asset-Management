<script setup lang="ts">
import { ref } from 'vue'
import FundFeeBody from './FundFeeBody.vue'
import type { ReadTransport } from '../features/read/resource'
defineProps<{code:string;transport?:ReadTransport}>()
const open=ref(false)
</script>
<template><div class="fund-fee-details"><button type="button" :aria-expanded="open" @click="open=!open">{{open?'收起费率':'查看费率'}}</button>
  <FundFeeBody v-if="open" :key="code" :code="code" :transport="transport" />
</div></template>
