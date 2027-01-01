<script setup lang="ts">
import { ref, watch } from 'vue'
import { choiceLabels, inputValue, parseInput, unitLabel } from './fields'
import type { FieldSpec, Value } from './fields'
const props = defineProps<{ name: string; spec: FieldSpec; value: Value; disabled?: boolean; error?: string; hideLabel?: boolean }>()
const emit = defineEmits<{ change: [value: Value]; error: [message: string]; commit: [] }>()
const raw = ref(inputValue(props.value, props.spec))
const focused = ref(false)
const invalid = ref(false)

watch(() => props.value, value => { if (!focused.value) raw.value = inputValue(value, props.spec) })
function finish() {
  focused.value = false
  if (invalid.value || props.error) return
  raw.value = inputValue(props.value, props.spec)
  emit('commit')
}
function escape() { invalid.value = false; emit('error', ''); raw.value = inputValue(props.value, props.spec) }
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
  <div class="strategy-field kv-row" :data-strategy-field="name">
    <label :class="{ 'visually-hidden': hideLabel }" :for="'strategy-' + name">{{ spec.label }} <small v-if="unitLabel(spec)">({{ unitLabel(spec) }})</small></label>
    <select v-if="spec.type === 'boolean'" :id="'strategy-' + name" :value="value === null ? '' : String(value)" :disabled="disabled" @change="emit('change', ($event.target as HTMLSelectElement).value === 'true'); emit('commit')">
      <option v-if="value === null" disabled value="">未配置</option><option value="false">否</option><option value="true">是</option>
    </select>
    <select v-else-if="spec.type === 'enum'" :id="'strategy-' + name" :value="value ?? ''" :disabled="disabled" :aria-invalid="!!error" :aria-describedby="'help-' + name" @change="text($event); emit('commit')">
      <option v-if="typeof value === 'string' && !spec.choices.includes(value)" :value="value" disabled>{{ choiceLabels[value] ?? '旧设置' }}</option>
      <option v-if="spec.nullable" value="">未配置</option>
      <option v-for="choice in spec.choices" :key="choice" :value="choice">{{ choiceLabels[choice] ?? choice }}</option>
    </select>
    <select v-else-if="spec.type === 'enum_list'" :id="'strategy-' + name" multiple :disabled="disabled" :aria-invalid="!!error" :aria-describedby="'help-' + name" @change="multi">
      <option v-for="choice in spec.choices" :key="choice" :value="choice" :selected="Array.isArray(value) && value.some(item => item === choice)">{{ choiceLabels[choice] ?? choice }}</option>
    </select>
    <input v-else :id="'strategy-' + name" :value="raw" :type="spec.type === 'date' ? 'date' : 'text'"
      :inputmode="spec.type === 'decimal' ? 'decimal' : spec.type === 'integer' ? 'numeric' : 'text'"
      :placeholder="name.includes('tolerance') ? '未设置' : '未配置'" :disabled="disabled" autocomplete="off" :aria-invalid="!!error" :aria-describedby="'help-' + name" @focus="focused = true" @input="text" @blur="finish" @keydown.enter.prevent="($event.currentTarget as HTMLInputElement).blur()" @keydown.escape.prevent="escape">
    <small v-if="focused || error" :id="'help-' + name" class="field-help">
      <span v-if="value === null">未配置<span v-if="name.includes('tolerance')">；对应风险判断需显式配置容忍值</span>。 </span>
      <span v-if="spec.nullable">留空表示未配置。</span>
      <span v-if="error" class="field-error" role="alert">{{ error }}</span>
    </small>
  </div>
</template>

<style scoped>
.strategy-field, .field-help, input, select {
  scroll-margin-top: calc(124px + var(--pam-safe-top));
  scroll-margin-bottom: calc(96px + var(--pam-safe-bottom));
}
.strategy-field { position: relative; min-width: 0; }
label { display: block; margin-bottom: 5px; color: var(--pam-muted); font-size: 12px; }
:is(input, select) {
  width: 100%;
  min-width: 0;
  min-height: 40px;
  padding: 6px 9px;
  border: 1px solid var(--pam-border);
  border-radius: var(--pam-control-radius);
  background: var(--pam-input-bg);
  color: var(--pam-ink);
  font-variant-numeric: tabular-nums;
}
:is(input, select)[aria-invalid="true"] { border-color: var(--pam-danger); }
:is(input, select):focus { border-color: var(--pam-focus); outline: 2px solid var(--pam-focus); outline-offset: 2px; }
:is(input, select):disabled { background: var(--pam-paper); color: var(--pam-muted); }
.field-help { display: block; margin-top: 4px; color: var(--pam-muted); font-size: 12px; overflow-wrap: anywhere; }
.field-error { color: var(--pam-danger); }
.visually-hidden { position: absolute; left: 0; top: 0; clip-path: inset(50%); }
@media (max-width: 650px) { :is(input, select) { min-height: 44px; font-size: 16px; } }
@media (pointer: coarse) { .strategy-field :is(input, select) { min-height: 44px; } }
</style>
