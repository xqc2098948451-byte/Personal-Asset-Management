<script setup lang="ts">
import { ref, watch } from 'vue'
import { choiceLabels, displayValue, inputValue, parseInput, unitLabel } from './fields'
import type { FieldSpec, Value } from './fields'
const props = defineProps<{ name: string; spec: FieldSpec; value: Value; disabled?: boolean; error?: string; hideLabel?: boolean }>()
const emit = defineEmits<{ change: [value: Value]; error: [message: string]; commit: [] }>()
const raw = ref(inputValue(props.value, props.spec))
const editing = ref(false)
const invalid = ref(false)
const input = ref<HTMLInputElement | HTMLSelectElement | null>(null)
watch(() => props.value, value => { if (!editing.value) raw.value = inputValue(value, props.spec) })
function begin() { if (props.disabled) return; editing.value = true; setTimeout(() => input.value?.focus(), 0) }
function finish() { if (invalid.value || props.error) return; editing.value = false; emit('commit') }
function escape() { invalid.value = false; emit('error', ''); editing.value = false; raw.value = inputValue(props.value, props.spec) }
function text(event: Event) {
  raw.value = (event.target as HTMLInputElement).value
  try { const value = parseInput(raw.value, props.spec); invalid.value = false; emit('error', ''); emit('change', value) }
  catch (error) { invalid.value = true; emit('error', error instanceof Error ? error.message : '输入格式有误。') }
}
function multi(event: Event) {
  const values = Array.from((event.target as HTMLSelectElement).selectedOptions).map(option => option.value)
  emit('error', ''); emit('change', values.length ? values : null); emit('commit')
}
</script>

<template>
  <div class="strategy-field" :data-strategy-field="name">
    <label :class="{ 'visually-hidden': hideLabel }" :for="'strategy-' + name">{{ spec.label }} <small v-if="unitLabel(spec)">({{ unitLabel(spec) }})</small></label>
    <button v-if="!editing" type="button" class="strategy-value" :disabled="disabled" :aria-label="'修改' + spec.label" @click="begin">{{ hideLabel && value !== null ? inputValue(value, spec) : displayValue(value, spec) }}</button>
    <input v-else-if="spec.type === 'boolean'" :id="'strategy-' + name" ref="input" type="checkbox" :checked="value === true" :disabled="disabled"
      :aria-invalid="!!error" :aria-describedby="'help-' + name"
      @change="emit('change', ($event.target as HTMLInputElement).checked); emit('commit'); editing = false">
    <select v-else-if="spec.type === 'enum'" :id="'strategy-' + name" ref="input" :value="value ?? ''" :disabled="disabled" :aria-invalid="!!error" :aria-describedby="'help-' + name" @change="text($event); finish()" @blur="finish()">
      <option v-if="spec.nullable" value="">未配置</option>
      <option v-for="choice in spec.choices" :key="choice" :value="choice">{{ choiceLabels[choice] ?? choice }}</option>
    </select>
    <select v-else-if="spec.type === 'enum_list'" :id="'strategy-' + name" ref="input" multiple :disabled="disabled" :aria-invalid="!!error" :aria-describedby="'help-' + name" @change="multi" @blur="finish()">
      <option v-for="choice in spec.choices" :key="choice" :value="choice" :selected="Array.isArray(value) && value.some(item => item === choice)">{{ choiceLabels[choice] ?? choice }}</option>
    </select>
    <input v-else :id="'strategy-' + name" ref="input" :value="raw" :type="spec.type === 'date' ? 'date' : 'text'"
      :inputmode="spec.type === 'decimal' ? 'decimal' : spec.type === 'integer' ? 'numeric' : 'text'"
      :disabled="disabled" autocomplete="off" :aria-invalid="!!error" :aria-describedby="'help-' + name" @input="text" @blur="finish" @keydown.enter.prevent="finish" @keydown.escape.prevent="escape">
    <small v-if="editing || error" :id="'help-' + name" class="field-help">
      <span v-if="value === null">未配置<span v-if="name.includes('tolerance')">；对应风险判断需显式配置容忍值</span>。 </span>
      <span v-if="spec.nullable">留空表示未配置。</span>
      <span v-if="error" class="field-error" role="alert">{{ error }}</span>
    </small>
  </div>
</template>

<style scoped>
.strategy-field { position: relative; min-width: 0; }
.visually-hidden { position: absolute; left: 0; top: 0; clip-path: inset(50%); }
</style>
