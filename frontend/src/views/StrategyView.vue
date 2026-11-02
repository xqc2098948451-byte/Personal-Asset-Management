<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import type { ApiClient } from '../api/client'
import FieldControl from '../features/strategy/FieldControl.vue'
import { displayValue, parameterFields, goalFields, groupSwitchFields } from '../features/strategy/fields'
import type { FieldSpec } from '../features/strategy/fields'
import { createStrategyModel } from '../features/strategy/model'
const props = defineProps<{ client?: ApiClient }>()
const model = createStrategyModel(props.client ?? api), state = model.state
const groups = ['顶层配置区间', '股票子类区间', '债券控制', '现金口径', '再平衡']
const groupNames: Record<string, string> = { '再平衡': '再平衡检查' }
const groupSwitches: Record<string, string> = {
  '顶层配置区间': 'settings.allocation.enabled', '股票子类区间': 'settings.equity.enabled',
  '债券控制': 'settings.bond.enabled', '现金口径': 'settings.cash.enabled',
  '再平衡': 'settings.rebalance.enabled', '目标与规划假设': 'goal.enabled',
}
const groupDescriptions: Record<string, string> = {
  '顶层配置区间': '股票、债券、黄金与投资现金的目标范围',
  '股票子类区间': '标普500、纳斯达克100、中国低波红利',
  '债券控制': '修正久期与到期收益率 YTM', '现金口径': '应急现金是否计入战略分母',
  '再平衡': '检查间隔与对应月份', '目标与规划假设': '目标资产、时间与投入假设',
}
const topRows = Object.entries({ equity: '股票', bond: '债券', gold: '黄金', investment_cash: '主动投资现金' })
const topColumns = Object.entries({ lower: '目标下限', upper: '目标上限', lower_tolerance: '下限容忍', upper_tolerance: '上限容忍' })
const groupFields = (group: string) => Object.entries(parameterFields).filter(([, field]) => field.group === group)
const groupEnabled = (group: string) => group === '目标与规划假设' ? state.draft?.goal.enabled === true
  : state.draft?.parameters[groupSwitches[group]!]?.value !== false
const strategyForm = ref<HTMLFormElement | null>(null)
const fieldErrors = computed(() => ({ ...state.validationErrors, ...Object.fromEntries(Object.entries(state.fieldErrors).filter(([, message]) => !!message)) }))
const validationEntries = computed(() => Object.entries(state.validationErrors))
const specFor = (path: string): FieldSpec => (path.startsWith('goal.') ? goalFields[path.slice(5)] : parameterFields[path] ?? groupSwitchFields[path])!
function control(path: string) { return strategyForm.value?.querySelector<HTMLElement>(`[data-strategy-field="${path}"]`) }
function focusField(path: string) {
  const field = control(path), group = field?.closest('details')
  if (group) group.open = true
  field?.querySelector<HTMLElement>('button, input, select')?.focus()
  field?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
}
async function toggle(group: string, enabled: boolean) {
  if (group === '目标与规划假设') model.setGoal('enabled', enabled)
  else model.setGroup(groupSwitches[group]!, enabled)
  await model.autoApply()
}
watch(validationEntries, async entries => {
  if (!entries.length) return
  await nextTick()
  focusField(entries[0]![0])
})
onMounted(() => model.load())
useAutoRefresh(() => model.load(true, state.offset), () => state.pending || !!state.preview || state.recovery
  || state.error.startsWith('服务端校验未通过') || !!Object.keys(fieldErrors.value).length)
</script>

<template>
  <section class="strategy-page">
    <p v-if="state.pending" role="status">正在校验并保存策略…</p>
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
      <h2>当前生效版本</h2><div class="version-line"><strong data-current-version>版本 {{ state.current.id }}</strong>
        <span>生效 {{ state.activationDate }}</span><span v-if="state.saved" class="apply-status">✓ 最近修改已自动应用</span>
        <a href="#strategy-history">查看版本历史</a></div>
      <p>有效的参数修改将在结束编辑后自动保存并应用。</p>
    </div>
    <div v-if="state.draft" ref="strategyForm">
      <section class="common-card switches-card"><h2>启用设置</h2>
        <p class="read-note">按组选择参与策略评估的内容。开关切换后自动保存；关闭后保留已填写的参数。</p>
        <div class="toggle-grid"><div v-for="group in [...groups, '目标与规划假设']" :key="group" class="toggle-row">
          <div><h3>{{ groupNames[group] ?? group }}</h3><p>{{ groupDescriptions[group] }}</p></div>
          <label><input type="checkbox" :checked="groupEnabled(group)" :disabled="state.pending || state.recovery"
            @change="toggle(group, ($event.target as HTMLInputElement).checked)">启用</label>
        </div></div>
      </section>
      <details class="common-card strategy-group top-group" open>
        <summary><h2>顶层配置区间</h2></summary>
        <div class="group-content"><p class="read-note">点击数值即可修改；完整有效的配置会自动应用。</p>
          <div class="table-scroll"><table><thead><tr><th>资产类别</th><th v-for="[side, label] in topColumns" :key="side">{{ label }}</th></tr></thead>
            <tbody><tr v-for="[bucket, label] in topRows" :key="bucket"><th scope="row">{{ label }}</th>
              <td v-for="[side] in topColumns" :key="side"><FieldControl :name="`allocation.${bucket}.${side}`"
                :spec="parameterFields[`allocation.${bucket}.${side}`]!" :value="state.draft.parameters[`allocation.${bucket}.${side}`]!.value"
                :error="fieldErrors[`allocation.${bucket}.${side}`]" :disabled="state.pending || state.recovery || !groupEnabled('顶层配置区间')" hide-label
                @change="model.setParameter(`allocation.${bucket}.${side}`, $event)" @error="model.fieldError(`allocation.${bucket}.${side}`, $event)"
                @commit="model.autoApply()" /></td></tr></tbody></table></div>
        </div>
      </details>
      <div class="compact-cards"><details v-for="group in groups.slice(1)" :key="group" class="common-card strategy-group"
        :class="{ 'disabled-section': !groupEnabled(group) }">
        <summary><h2>{{ groupNames[group] ?? group }}</h2></summary>
        <div class="group-content"><p class="read-note">{{ groupDescriptions[group] }}</p>
          <div class="strategy-fields"><FieldControl v-for="[name, field] in groupFields(group)" :key="name" :name="name" :spec="field"
            :value="state.draft.parameters[name]!.value" :disabled="state.pending || state.recovery || !groupEnabled(group)" :error="fieldErrors[name]"
            @change="model.setParameter(name, $event)" @error="model.fieldError(name, $event)" @commit="model.autoApply()" /></div>
        </div>
      </details></div>
      <details class="common-card strategy-group goal-group" :class="{ 'disabled-section': !groupEnabled('目标与规划假设') }">
        <summary><h2>目标与规划假设</h2></summary>
        <div class="group-content"><p class="read-note">年龄基准与基准日期成对填写，或使用目标日期。</p>
          <div class="strategy-fields"><FieldControl v-for="[name, field] in Object.entries(goalFields).filter(([name]) => name !== 'enabled')" :key="name"
            :name="'goal.' + name" :spec="field" :value="state.draft.goal[name]!" :disabled="state.pending || state.recovery || !groupEnabled('目标与规划假设')"
            :error="fieldErrors['goal.' + name]" @change="model.setGoal(name, $event)" @error="model.fieldError('goal.' + name, $event)"
            @commit="model.autoApply()" /></div>
        </div>
      </details>
      <p class="history-note">字段校验失败或相关字段尚未填完整时，输入保留在页面，待配置有效后再应用。数据新鲜度仍按后台现有规则判断。</p>
    </div>
    <details v-if="state.current" id="strategy-history" class="common-card history-card"><summary><h2>策略版本历史（只读）</h2></summary><div class="group-content">
      <p v-if="!state.history.length">尚无版本记录。</p>
      <ul><li v-for="version in state.history" :key="version.id"><button type="button" data-view-version :disabled="state.pending" @click="model.showVersion(version.id)">查看版本 {{ version.id }}</button>
        <span> 生效 {{ version.effective_at }}</span></li></ul>
      <div class="strategy-actions"><button :disabled="state.pending || state.offset === 0" @click="model.loadHistory(state.offset - 20)">上一页</button>
        <span>{{ state.count }} 个版本</span><button :disabled="state.pending || state.offset + 20 >= state.count" @click="model.loadHistory(state.offset + 20)">下一页</button></div>
      <section v-if="state.detail" data-history-detail><h3>旧版本只读详情</h3>
        <dl><dt>版本</dt><dd>{{ state.detail.id }}</dd><dt>创建日期（UTC）</dt><dd>{{ state.detail.created_at }}</dd>
          <dt>生效日期（UTC）</dt><dd>{{ state.detail.effective_at }}</dd><dt>内容 hash</dt><dd>{{ state.detail.content_hash }}</dd><dt>来源</dt><dd>{{ state.detail.source }}</dd></dl>
        <div class="table-scroll"><table><thead><tr><th>字段</th><th>版本记录值（只读）</th></tr></thead><tbody>
          <tr v-for="[name, field] in Object.entries({ ...parameterFields, ...groupSwitchFields })" :key="name"><td>{{ field.label }}</td><td>{{ displayValue(groupSwitchFields[name] ? state.detail.configuration.parameters[name]?.value ?? true : state.detail.configuration.parameters[name]!.value, field) }}</td></tr>
          <tr v-for="[name, field] in Object.entries(goalFields)" :key="name"><td>{{ field.label }}</td><td>{{ displayValue(state.detail.configuration.goal[name]!, field) }}</td></tr>
        </tbody></table></div>
      </section>
    </div></details>
  </section>
</template>

<style scoped>
.strategy-page { min-width: 0; }
.version-card { margin-top: 0; }
.switches-card, .strategy-group, .history-card { margin-top: 23px; }
.strategy-page h2 { font-size: 18px; margin: 0 0 13px; }
.strategy-page h3 { font-size: 15px; margin: 0; }
.version-line { display: flex; flex-wrap: wrap; gap: 12px 30px; align-items: center; font-size: 13px; }
.version-line strong { overflow-wrap: anywhere; }
.version-line a { margin-left: auto; }
.apply-status { color: var(--pam-success); font-weight: 600; }
.read-note, .history-note { color: var(--pam-muted); font-size: 13px; margin: 0 0 18px; }
.toggle-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 32px; }
.toggle-row { display: flex; justify-content: space-between; align-items: center; gap: 20px; min-height: 71px; border-bottom: 1px solid var(--pam-border-soft); }
.toggle-row p { color: var(--pam-muted); font-size: 12px; margin: 4px 0 0; }
.toggle-row label { display: flex; align-items: center; gap: 7px; white-space: nowrap; font-size: 13px; }
.toggle-row input { width: 17px; height: 17px; margin: 0; }
.strategy-group { min-width: 0; padding: 0; }
.strategy-group summary, .history-card summary { display: flex; align-items: center; justify-content: space-between; cursor: pointer; list-style: none; padding: 22px 30px; }
.strategy-group summary::-webkit-details-marker, .history-card summary::-webkit-details-marker { display: none; }
.strategy-group summary::after, .history-card summary::after { content: '⌄'; color: var(--pam-muted); font-size: 20px; }
.strategy-group[open] summary::after, .history-card[open] summary::after { content: '⌃'; }
.strategy-group summary h2, .history-card summary h2 { margin: 0; }
.group-content { padding: 0 30px 25px; }
.compact-cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px; margin-top: 23px; }
.compact-cards .strategy-group { margin: 0; }
.disabled-section { opacity: .72; }
.strategy-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px 24px; }
:deep(.strategy-field) { min-width: 0; }
:deep(.strategy-field label) { display: block; font-size: 13px; font-weight: 600; margin-bottom: 5px; }
:deep(.strategy-field .strategy-value) { display: inline; width: auto; max-width: 100%; padding: 2px 0; border: 0; background: transparent; color: var(--pam-ink); text-align: left; font: inherit; cursor: text; overflow-wrap: anywhere; }
:deep(.strategy-field .strategy-value:disabled) { color: var(--pam-muted); cursor: default; }
:deep(.strategy-field input:not([type=checkbox])), :deep(.strategy-field select) { max-width: 100%; min-width: 0; border: 0; border-bottom: 1px solid var(--pam-accent); padding: 3px 2px; background: transparent; color: var(--pam-text); font: inherit; }
:deep(.strategy-field input[aria-invalid=true]), :deep(.strategy-field select[aria-invalid=true]) { border-color: var(--pam-danger); }
:deep(.strategy-field label.visually-hidden) { position: absolute; width: 1px; height: 1px; clip: rect(0,0,0,0); overflow: hidden; }
.table-scroll { overflow-x: auto; }
.top-group table { min-width: 670px; }
.top-group tbody th { white-space: nowrap; }
.error-message p { margin: 0; }
.error-message ul { margin: 8px 0 0; padding-left: 20px; }
.error-message button { color: inherit; background: transparent; border: 0; padding: 4px 0; text-align: left; text-decoration: underline; font: inherit; cursor: pointer; }
:deep(.field-help), .field-help { display: block; color: var(--pam-muted); font-size: 12px; margin: 6px 0 0; }
:deep(.field-error) { color: var(--pam-danger); display: block; }
.strategy-actions { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 16px; }
dl { display: grid; grid-template-columns: 170px minmax(0, 1fr); gap: 8px 12px; font-size: 12px; }
dt { color: var(--pam-muted); } dd { margin: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.version-card p { font-size: 12px; color: var(--pam-muted); }
table { width: 100%; border-collapse: collapse; font-size: 13px; } th, td { text-align: left; padding: 10px; border-bottom: 1px solid var(--pam-border-soft); }
.history-note { margin: 17px 0 0; }
.history-card ul { padding: 0; list-style: none; } .history-card li { margin: 10px 0; font-size: 12px; overflow-wrap: anywhere; }
.history-card li button { overflow-wrap: anywhere; max-width: 100%; text-align: left; }
@media (max-width: 800px) { .toggle-grid, .compact-cards, .strategy-fields { grid-template-columns: 1fr; } .version-line a { margin-left: 0; } dl { grid-template-columns: 1fr; gap: 4px; } dd { margin-bottom: 9px; } }
</style>
