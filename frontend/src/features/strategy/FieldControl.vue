<script setup lang="ts">
import { ref, watch } from 'vue'
import { choiceLabels, inputValue, parseInput, unitLabel } from './fields'
import type { FieldSpec, Value } from './fields'
const props = defineProps<{ name: string; spec: FieldSpec; value: Value; disabled?: boolean; error?: string }>()
const emit = defineEmits<{ change: [value: Value]; error: [message: string] }>()
const raw = ref(inputValue(props.value, props.spec))
watch(() => props.value, value => { raw.value = inputValue(value, props.spec) })
function text(event: Event) {
  raw.value = (event.target as HTMLInputElement).value
  try { const value = parseInput(raw.value, props.spec); emit('error', ''); emit('change', value) }
  catch (error) { emit('error', error instanceof Error ? error.message : '输入格式有误。') }
}
function multi(event: Event) {
  const values = Array.from((event.target as HTMLSelectElement).selectedOptions).map(option => option.value)
  emit('error', ''); emit('change', values.length ? values : null)
}
</script>

<template>
  <div class="strategy-field" :data-strategy-field="name">
    <label :for="'strategy-' + name">{{ spec.label }} <small>({{ unitLabel(spec) }})</small></label>
    <input v-if="spec.type === 'boolean'" :id="'strategy-' + name" type="checkbox" :checked="value === true" :disabled="disabled"
      :aria-invalid="!!error" :aria-describedby="'help-' + name"
      @change="emit('change', ($event.target as HTMLInputElement).checked)">
    <select v-else-if="spec.type === 'enum'" :id="'strategy-' + name" :value="value ?? ''" :disabled="disabled" :aria-invalid="!!error" :aria-describedby="'help-' + name" @change="text">
      <option v-if="spec.nullable" value="">未配置</option>
      <option v-for="choice in spec.choices" :key="choice" :value="choice">{{ choiceLabels[choice] ?? choice }}</option>
    </select>
    <select v-else-if="spec.type === 'enum_list'" :id="'strategy-' + name" multiple :disabled="disabled" :aria-invalid="!!error" :aria-describedby="'help-' + name" @change="multi">
      <option v-for="choice in spec.choices" :key="choice" :value="choice" :selected="Array.isArray(value) && value.some(item => item === choice)">{{ choiceLabels[choice] ?? choice }}</option>
    </select>
    <input v-else :id="'strategy-' + name" :value="raw" :type="spec.type === 'date' ? 'date' : 'text'"
      :inputmode="spec.type === 'decimal' ? 'decimal' : spec.type === 'integer' ? 'numeric' : 'text'"
      :disabled="disabled" autocomplete="off" :aria-invalid="!!error" :aria-describedby="'help-' + name" @input="text">
    <small :id="'help-' + name" class="field-help">
      <span v-if="value === null">未配置<span v-if="name.includes('tolerance')">；对应风险判断需显式配置容忍值</span>。 </span>
      <span v-if="spec.nullable">留空表示未配置。</span>
      <span v-if="error" class="field-error" role="alert">{{ error }}</span>
    </small>
  </div>
</template>
