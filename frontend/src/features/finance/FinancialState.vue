<script setup lang="ts">
import type { ReadTransport } from '../read/resource'
import IncomeAssumptions from './IncomeAssumptions.vue'
import LiabilityFinancialState from './LiabilityFinancialState.vue'

withDefaults(defineProps<{transport:ReadTransport;section?:'assumptions'|'liabilities'}>(),{section:'liabilities'})
const emit=defineEmits<{saved:[generation?:number];assumptionStatus:[status:string]}>()
</script>

<template>
  <IncomeAssumptions v-if="section==='assumptions'" :transport="transport" @saved="emit('saved',$event)" @assumption-status="emit('assumptionStatus',$event)" />
  <LiabilityFinancialState v-else :transport="transport" @saved="emit('saved',$event)" />
</template>
