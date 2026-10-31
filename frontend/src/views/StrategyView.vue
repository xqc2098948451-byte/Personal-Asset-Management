<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import type { ApiClient } from '../api/client'
import FieldControl from '../features/strategy/FieldControl.vue'
import { displayValue, parameterFields, goalFields } from '../features/strategy/fields'
import type { FieldSpec, Value } from '../features/strategy/fields'
import { createStrategyModel } from '../features/strategy/model'
const props = defineProps<{ client?: ApiClient }>()
const model = createStrategyModel(props.client ?? api), state = model.state
const groups = [...new Set(Object.values(parameterFields).map(field => field.group))]
const groupFields = (group: string) => Object.entries(parameterFields).filter(([, field]) => field.group === group)
const canPreview = computed(() => !!state.draft && !state.recovery && !state.pending)
const strategyForm = ref<HTMLFormElement | null>(null)
const fieldErrors = computed(() => ({ ...state.validationErrors, ...Object.fromEntries(Object.entries(state.fieldErrors).filter(([, message]) => !!message)) }))
const validationEntries = computed(() => Object.entries(state.validationErrors))
const specFor = (path: string): FieldSpec => (path.startsWith('goal.') ? goalFields[path.slice(5)] : parameterFields[path])!
const changeValue = (path: string, value: Value) => displayValue(value, specFor(path))
function control(path: string) {
  return strategyForm.value?.querySelector<HTMLElement>(`[data-strategy-field="${path}"]`)
}
function focusField(path: string) {
  const field = control(path), group = field?.closest('details')
  if (group) group.open = true
  field?.querySelector<HTMLElement>('input, select')?.focus()
  field?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
}
async function previewChanges() {
  await model.previewChanges(); await nextTick()
  for (const [path] of validationEntries.value) {
    const group = control(path)?.closest('details')
    if (group) group.open = true
  }
  const first = validationEntries.value[0]
  if (first) focusField(first[0])
}
onMounted(() => model.load())
useAutoRefresh(() => model.load(true, state.offset), () => state.pending || !!state.preview || state.recovery
  || state.error.startsWith('服务端校验未通过') || !!Object.keys(fieldErrors.value).length)
</script>

<template>
  <section class="strategy-page">
    <p v-if="state.pending" role="status">正在读取或验证策略…</p>
    <div v-if="state.error || validationEntries.length" class="error-message" role="alert">
      <p>{{ state.error || '请修改下列字段；草稿已保留。' }}</p>
      <ul v-if="validationEntries.length" data-validation-summary>
        <li v-for="[path, message] in validationEntries" :key="path">
          <button type="button" :data-error-field="path" @click="focusField(path)">{{ specFor(path).label }}：{{ message }}</button>
        </li>
      </ul>
    </div>
    <p v-if="state.notice" class="session-message" role="status">{{ state.notice }}</p>
    <div v-if="state.recovery" class="strategy-actions"><button type="button" :disabled="state.pending" @click="model.load(true)">查询当前版本并保留草稿</button></div>
    <button v-else-if="state.error" type="button" :disabled="state.pending" @click="model.load(true, state.offset)">重试读取</button>
    <section v-if="state.recovery" class="common-card preview-card" aria-label="上次保存结果待确认">
      <h2>上次保存结果待确认</h2><p>原确认内容已保留在当前内存。先查询当前版本，再决定是否重发原请求；恢复前暂不创建另一份预览。</p>
      <button type="button" :disabled="state.pending || !state.recoveryReady" @click="model.retryOriginal()">按原确认内容重发请求</button>
      <p v-if="!state.recoveryReady" class="field-help">请先完成上方查询；查询失败时不能重发。</p>
    </section>
    <div v-if="state.current" class="common-card version-card">
      <h2>当前生效版本</h2><dl><dt>版本</dt><dd data-current-version>{{ state.current.id }}</dd>
        <dt>当前生效日期（UTC）</dt><dd>{{ state.activationDate }}</dd>
        <dt>版本创建日期（UTC）</dt><dd>{{ state.current.created_at }}</dd>
        <dt>上次成功读取（UTC）</dt><dd>{{ state.lastReadAt }}</dd>
        <dt>内容 hash</dt><dd>{{ state.current.content_hash }}</dd></dl>
      <p>百分比表示 fraction；容忍值使用百分点。未配置的容忍或假设不会被填入示例目标。DCA 计划不属于策略目标。</p>
    </div>
    <form v-if="state.draft" ref="strategyForm" novalidate @submit.prevent="previewChanges()">
      <details v-for="group in groups" :key="group" class="common-card strategy-group collapsible-section">
        <summary><h2>{{ group }}</h2><span v-if="groupFields(group).some(([name]) => !!fieldErrors[name])" class="section-error" role="status">有字段需核对</span></summary>
        <fieldset :disabled="state.pending || state.recovery"><legend class="visually-hidden">{{ group }}</legend>
        <p v-if="group === '债券控制'" class="field-help">久期选目标或区间。YTM 市场中位数模式不填固定上下限；固定区间模式不填参考样本字段；禁用模式须清空 YTM 控制值。</p>
        <p v-if="group === '数据新鲜度'" class="field-help">交易日口径可指定日历版本；自然日口径不填交易日历。QDII 按披露规则配置，不使用固定日数。</p>
        <div class="strategy-fields"><FieldControl v-for="[name, field] in groupFields(group)" :key="name" :name="name" :spec="field"
          :value="state.draft.parameters[name]!.value" :disabled="state.pending" :error="fieldErrors[name]"
          @change="model.setParameter(name, $event)" @error="model.fieldError(name, $event)" /></div>
        </fieldset>
      </details>
      <details class="common-card strategy-group collapsible-section">
        <summary><h2>目标与规划假设</h2><span v-if="Object.keys(goalFields).some(name => !!fieldErrors['goal.' + name])" class="section-error" role="status">有字段需核对</span></summary>
        <fieldset :disabled="state.pending || state.recovery"><legend class="visually-hidden">目标与规划假设</legend>
        <p class="field-help">年龄基准与基准日期成对填写，或使用目标日期；无需精确出生日期。目标随策略版本保存，不覆盖历史定义。</p>
        <div class="strategy-fields"><FieldControl v-for="[name, field] in Object.entries(goalFields)" :key="name" :name="'goal.' + name" :spec="field"
          :value="state.draft.goal[name]!" :disabled="state.pending" :error="fieldErrors['goal.' + name]"
          @change="model.setGoal(name, $event)" @error="model.fieldError('goal.' + name, $event)" /></div>
        </fieldset>
      </details>
      <button type="submit" :disabled="!canPreview">预览变更</button>
      <p class="field-help">服务端校验上下界、合计可行性及完整配置；页面校验不能替代服务端。</p>
    </form>
    <section v-if="state.preview" class="common-card preview-card" aria-label="变更摘要">
      <h2>变更摘要</h2><p v-if="!state.preview.change_summary.changes.length">候选内容与当前版本一致。</p>
      <div v-else class="table-scroll"><table><thead><tr><th>字段</th><th>旧值</th><th>新值</th></tr></thead><tbody>
        <tr v-for="change in state.preview.change_summary.changes" :key="change.path"><td>{{ specFor(change.path).label }}</td>
          <td>{{ changeValue(change.path, change.old) }}</td><td>{{ changeValue(change.path, change.new) }}</td></tr>
      </tbody></table></div>
      <dl><dt>基准版本</dt><dd>{{ state.preview.base_version }}</dd><dt>内容 hash</dt><dd data-preview-hash>{{ state.preview.content_hash }}</dd>
        <dt>有效期至（UTC）</dt><dd>{{ new Date(state.preview.expires_at * 1000).toISOString() }}</dd></dl>
      <label class="confirm-label"><input v-model="state.confirmed" type="checkbox" :disabled="state.pending">我已核对变更摘要，确认创建新的不可变版本</label>
      <button type="button" :disabled="!state.confirmed || state.pending" @click="model.save()">确认并保存新版本</button>
    </section>
    <p v-if="state.saved" role="status" class="saved-message">新版本已保存：{{ state.saved.id }}；生效日期（UTC）：{{ state.saved.effective_at }}</p>
    <section v-if="state.current" class="common-card history-card"><h2>策略版本历史（只读）</h2>
      <p v-if="!state.history.length">尚无版本记录。</p>
      <ul><li v-for="version in state.history" :key="version.id"><button type="button" data-view-version :disabled="state.pending" @click="model.showVersion(version.id)">查看版本 {{ version.id }}</button>
        <span> 生效 {{ version.effective_at }}</span></li></ul>
      <div class="strategy-actions"><button :disabled="state.pending || state.offset === 0" @click="model.loadHistory(state.offset - 20)">上一页</button>
        <span>{{ state.count }} 个版本</span><button :disabled="state.pending || state.offset + 20 >= state.count" @click="model.loadHistory(state.offset + 20)">下一页</button></div>
      <section v-if="state.detail" data-history-detail><h3>旧版本只读详情</h3>
        <dl><dt>版本</dt><dd>{{ state.detail.id }}</dd><dt>创建日期（UTC）</dt><dd>{{ state.detail.created_at }}</dd>
          <dt>生效日期（UTC）</dt><dd>{{ state.detail.effective_at }}</dd><dt>内容 hash</dt><dd>{{ state.detail.content_hash }}</dd><dt>来源</dt><dd>{{ state.detail.source }}</dd></dl>
        <div class="table-scroll"><table><thead><tr><th>字段</th><th>版本记录值（只读）</th></tr></thead><tbody>
          <tr v-for="[name, field] in Object.entries(parameterFields)" :key="name"><td>{{ field.label }}</td><td>{{ displayValue(state.detail.configuration.parameters[name]!.value, field) }}</td></tr>
          <tr v-for="[name, field] in Object.entries(goalFields)" :key="name"><td>{{ field.label }}</td><td>{{ displayValue(state.detail.configuration.goal[name]!, field) }}</td></tr>
        </tbody></table></div>
      </section>
    </section>
  </section>
</template>

<style scoped>
.strategy-page { min-width: 0; }
.version-card, .strategy-group, .preview-card, .history-card { margin-top: 24px; }
.strategy-group { min-width: 0; }
.strategy-group > fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
legend { padding: 0 10px; font-size: 17px; font-weight: 600; color: var(--pam-ink); }
.strategy-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px 28px; }
:deep(.strategy-field label) { display: block; font-size: 13px; font-weight: 600; margin-bottom: 5px; }
:deep(.strategy-field input:not([type=checkbox])), :deep(.strategy-field select) { width: 100%; min-width: 0; border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); padding: 8px 10px; background: var(--pam-paper); color: var(--pam-text); font: inherit; }
:deep(.strategy-field input[aria-invalid=true]) { border-color: var(--pam-danger); }
:deep(.strategy-field select[aria-invalid=true]) { border-color: var(--pam-danger); }
.error-message p { margin: 0; }
.error-message ul { margin: 8px 0 0; padding-left: 20px; }
.error-message button { color: inherit; background: transparent; border: 0; padding: 4px 0; text-align: left; text-decoration: underline; font: inherit; cursor: pointer; }
:deep(.field-help), .field-help { display: block; color: var(--pam-muted); font-size: 12px; margin: 6px 0 0; }
:deep(.field-error) { color: var(--pam-danger); display: block; }
form > button { margin-top: 24px; background: var(--pam-ink); color: white; }
.strategy-actions { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 16px; }
dl { display: grid; grid-template-columns: 170px minmax(0, 1fr); gap: 8px 12px; font-size: 12px; }
dt { color: var(--pam-muted); } dd { margin: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.version-card p { font-size: 12px; color: var(--pam-muted); }
table { width: 100%; border-collapse: collapse; font-size: 13px; } th, td { text-align: left; padding: 10px; border-bottom: 1px solid var(--pam-border-soft); }
.confirm-label { display: block; margin: 22px 0 14px; font-size: 13px; }
.saved-message { color: var(--pam-success); background: var(--pam-success-soft); padding: 15px; overflow-wrap: anywhere; }
.history-card ul { padding: 0; list-style: none; } .history-card li { margin: 10px 0; font-size: 12px; overflow-wrap: anywhere; }
.history-card li button { overflow-wrap: anywhere; max-width: 100%; text-align: left; }
@media (max-width: 800px) { .strategy-fields { grid-template-columns: 1fr; } dl { grid-template-columns: 1fr; gap: 4px; } dd { margin-bottom: 9px; } }
</style>
