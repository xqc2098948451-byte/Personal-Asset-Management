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
  '债券控制': '修正久期与到期收益率 YTM', '现金口径': '现金余额是否计入战略分母',
  '再平衡': '检查间隔与对应月份', '目标与规划假设': '目标资产、时间与投入假设',
}
const topRows = Object.entries({ equity: '股票', bond: '债券', gold: '黄金', investment_cash: '主动投资现金' })
const topColumns = Object.entries({ lower: '目标下限', upper: '目标上限', lower_tolerance: '下限容忍', upper_tolerance: '上限容忍' })
const equityRows = Object.entries({ sp500: '标普 500', nasdaq100: '纳斯达克 100', china_low_vol_dividend: '中国低波红利' })
const bondDurationFields = ['target', 'lower', 'upper', 'lower_tolerance', 'upper_tolerance'].map(name => `bond.duration.${name}`)
const bondReferenceFields = ['currency', 'bond_types', 'maturity_lower', 'maturity_upper', 'minimum_sample_size'].map(name => `bond.ytm.reference.${name}`)
const weightedYtm = computed(() => state.draft?.parameters['bond.ytm.mode']?.value === 'WEIGHTED_BENCHMARK')
const hasFixedYtm = computed(() => ['bond.ytm.lower', 'bond.ytm.upper'].some(name => state.draft?.parameters[name]?.value != null))
const hasLegacyReference = computed(() => bondReferenceFields.some(name => state.draft?.parameters[name]?.value != null))
const bondYtmFields = computed(() => ['mode', ...(!weightedYtm.value || hasFixedYtm.value ? ['lower', 'upper'] : []),
  'lower_tolerance', 'upper_tolerance'].map(name => `bond.ytm.${name}`))
const groupFields = (group: string) => Object.entries(parameterFields).filter(([, field]) => field.group === group)
const groupEnabled = (group: string) => group === '目标与规划假设' ? state.draft?.goal.enabled === true
  : state.draft?.parameters[groupSwitches[group]!]?.value !== false
const strategyForm = ref<HTMLElement | null>(null)
const draftRevision = ref(0)
const dirtyCount = model.dirtyCount, changedPaths = model.changedPaths
const fieldErrors = computed(() => ({ ...state.validationErrors, ...Object.fromEntries(Object.entries(state.fieldErrors).filter(([, message]) => !!message)) }))
const validationEntries = computed(() => Object.entries(state.validationErrors))
const specFor = (path: string): FieldSpec => (path.startsWith('goal.') ? goalFields[path.slice(5)] : parameterFields[path] ?? groupSwitchFields[path])!
function control(path: string) { return strategyForm.value?.querySelector<HTMLElement>(`[data-strategy-field="${path}"]`) }
async function focusField(path: string) {
  const field = control(path)
  for (let parent = field?.parentElement; parent; parent = parent.parentElement) {
    if (parent.tagName === 'DETAILS') (parent as HTMLDetailsElement).open = true
  }
  field?.querySelector<HTMLButtonElement>('button.strategy-value:not(:disabled)')?.click()
  await nextTick()
  field?.querySelector<HTMLElement>('input, select, button')?.focus()
  field?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
}
function toggle(group: string, enabled: boolean) {
  if (group === '目标与规划假设') model.setGoal('enabled', enabled)
  else model.setGroup(groupSwitches[group]!, enabled)
}
function discardDraft() {
  model.discardDraft()
  draftRevision.value++
}
watch(validationEntries, async (entries, previous) => {
  if (!entries.length || previous?.length) return
  await nextTick()
  focusField(entries[0]![0])
})
onMounted(() => model.load())
useAutoRefresh(() => model.load(true, state.offset), () => state.pending || model.dirtyCount.value > 0 || !!state.preview || state.recovery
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
      <div class="version-line"><span class="version-caption">当前生效版本</span><strong data-current-version>策略版本 {{ state.current.id.slice(0, 8) }}…{{ state.current.id.slice(-4) }}</strong>
        <span>生效 {{ state.activationDate.slice(0, 10) }}</span><span v-if="dirtyCount" class="draft-status">● 草稿中 · {{ dirtyCount }} 项未保存</span>
        <span v-else-if="state.saved" class="apply-status">✓ 最近修改已应用</span>
        <a href="#strategy-history">查看版本历史</a></div>
      <p>可连续修改多个参数，保存前不会改变当前生效版本。</p>
    </div>
    <div v-if="state.draft" :key="draftRevision" ref="strategyForm">
      <section class="common-card switches-card"><h2>启用设置</h2>
        <p class="read-note">按组选择参与策略评估的内容。开关修改将在统一保存后应用；关闭后保留已填写的参数。</p>
        <div class="toggle-grid"><div v-for="group in [...groups, '目标与规划假设']" :key="group" class="toggle-row">
          <div><h3>{{ groupNames[group] ?? group }}</h3><p>{{ groupDescriptions[group] }}</p></div>
          <label><input type="checkbox" :checked="groupEnabled(group)" :disabled="state.pending || state.recovery"
            @change="toggle(group, ($event.target as HTMLInputElement).checked)">启用</label>
        </div></div>
      </section>
      <details class="common-card strategy-group top-group" :class="{ 'disabled-section': !groupEnabled('顶层配置区间') }">
        <summary><div><h2>资产配置目标</h2><p>按资产类别设置目标比例与容忍区间</p></div></summary>
        <div class="group-content">
          <div class="table-scroll"><table><thead><tr><th>资产类别</th><th v-for="[side, label] in topColumns" :key="side">{{ label }}</th></tr></thead>
            <tbody><tr v-for="[bucket, label] in topRows" :key="bucket"><th scope="row">{{ label }}</th>
              <td v-for="[side] in topColumns" :key="side" :class="{ 'draft-changed': changedPaths.includes(`allocation.${bucket}.${side}`) }"><FieldControl :name="`allocation.${bucket}.${side}`"
                :spec="parameterFields[`allocation.${bucket}.${side}`]!" :value="state.draft.parameters[`allocation.${bucket}.${side}`]!.value"
                :error="fieldErrors[`allocation.${bucket}.${side}`]" :disabled="state.pending || state.recovery || !groupEnabled('顶层配置区间')" hide-label
                @change="model.setParameter(`allocation.${bucket}.${side}`, $event)" @error="model.fieldError(`allocation.${bucket}.${side}`, $event)" /></td></tr></tbody></table></div>
        </div>
      </details>
      <details class="common-card strategy-group equity-group" :class="{ 'disabled-section': !groupEnabled('股票子类区间') }">
        <summary><div><h2>股票子类配置</h2><p>按指数方向分别设置占股票资产的比例</p></div></summary>
        <div class="group-content"><div class="table-scroll"><table><thead><tr><th>策略桶</th><th v-for="[side, label] in topColumns" :key="side">{{ label }}</th></tr></thead>
          <tbody><tr v-for="[bucket, label] in equityRows" :key="bucket"><th scope="row">{{ label }}</th>
            <td v-for="[side] in topColumns" :key="side" :class="{ 'draft-changed': changedPaths.includes(`equity.${bucket}.${side}`) }"><FieldControl
              :name="`equity.${bucket}.${side}`" :spec="parameterFields[`equity.${bucket}.${side}`]!" :value="state.draft.parameters[`equity.${bucket}.${side}`]!.value"
              :error="fieldErrors[`equity.${bucket}.${side}`]" :disabled="state.pending || state.recovery || !groupEnabled('股票子类区间')" hide-label
              @change="model.setParameter(`equity.${bucket}.${side}`, $event)" @error="model.fieldError(`equity.${bucket}.${side}`, $event)" /></td>
          </tr></tbody></table></div></div>
      </details>
      <details class="common-card strategy-group bond-group" :class="{ 'disabled-section': !groupEnabled('债券控制') }">
        <summary><div><h2>债券控制</h2><p>修正久期与到期收益率 YTM</p></div></summary>
        <div class="group-content bond-panels">
          <section class="bond-panel"><h3>修正久期</h3><p>单位：年</p><div class="bond-fields">
            <FieldControl v-for="name in bondDurationFields" :key="name" :name="name" :spec="parameterFields[name]!" :value="state.draft.parameters[name]!.value"
              :class="{ 'draft-changed': changedPaths.includes(name) }" :error="fieldErrors[name]" :disabled="state.pending || state.recovery || !groupEnabled('债券控制')"
              @change="model.setParameter(name, $event)" @error="model.fieldError(name, $event)" />
          </div><p class="field-help">配置久期上下限后，目标久期取其中点；上下限未设置时不自动生成。</p></section>
          <section class="bond-panel"><h3>到期收益率 YTM</h3><p>收益率上下限与市场参考口径</p><div class="bond-fields ytm-fields">
            <FieldControl v-for="name in bondYtmFields" :key="name" :name="name" :spec="parameterFields[name]!" :value="state.draft.parameters[name]!.value"
              :class="{ 'draft-changed': changedPaths.includes(name) }" :error="fieldErrors[name]" :disabled="state.pending || state.recovery || !groupEnabled('债券控制')"
              @change="model.setParameter(name, $event)" @error="model.fieldError(name, $event)" />
          </div>
          <div v-if="weightedYtm" class="read-note weighted-reference">
            <p>加权基准采用中国货币网收盘到期收益率曲线：国债40%、国开债25%、农发行债10%、进出口行债10%、地方政府债AAA15%。</p>
            <p>期限为10年及以内：3个月、6个月、1年、2年、3年、5年、7年、10年，对应权重5%、5%、15%、15%、25%、20%、10%、5%。</p>
            <p>五类曲线须同一业务日期且完整；缺失不补零或重新分配权重。容忍值未设置时，对应风险判断保持无法评估。</p>
            <p v-if="hasFixedYtm || hasLegacyReference">旧控制参数仍保留在草稿中，请清空后保存加权基准模式。</p>
          </div>
          <details v-if="!weightedYtm || hasLegacyReference" class="bond-reference"><summary>{{ weightedYtm ? '待清理的旧参考参数' : '市场中位数参考条件' }}</summary><div class="strategy-fields">
            <FieldControl v-for="name in bondReferenceFields" :key="name" :name="name" :spec="parameterFields[name]!" :value="state.draft.parameters[name]!.value"
              :class="{ 'draft-changed': changedPaths.includes(name) }" :error="fieldErrors[name]" :disabled="state.pending || state.recovery || !groupEnabled('债券控制')"
              @change="model.setParameter(name, $event)" @error="model.fieldError(name, $event)" />
          </div></details></section>
        </div>
      </details>
      <div class="compact-cards"><details v-for="group in ['现金口径', '再平衡']" :key="group" class="common-card strategy-group"
        :class="{ 'disabled-section': !groupEnabled(group) }">
        <summary><div><h2>{{ groupNames[group] ?? group }}</h2><p>{{ groupDescriptions[group] }}</p></div></summary>
        <div class="group-content"><div class="strategy-fields"><FieldControl v-for="[name, field] in groupFields(group)" :key="name" :name="name" :spec="field"
          :class="{ 'draft-changed': changedPaths.includes(name) }" :value="state.draft.parameters[name]!.value" :disabled="state.pending || state.recovery || !groupEnabled(group)" :error="fieldErrors[name]"
          @change="model.setParameter(name, $event)" @error="model.fieldError(name, $event)" /></div>
        </div>
      </details></div>
      <details class="common-card strategy-group goal-group" :class="{ 'disabled-section': !groupEnabled('目标与规划假设') }">
        <summary><div><h2>目标与规划假设</h2><p>目标资产、年龄或日期、收益与投入假设</p></div></summary>
        <div class="group-content"><p class="read-note">年龄基准与基准日期成对填写，或使用目标日期。生活费覆盖使用现金模块的固定支出合计，无需另填月生活费；旧版本字段继续保留。</p>
          <div class="strategy-fields"><FieldControl v-for="[name, field] in Object.entries(goalFields).filter(([name]) => !['enabled', 'monthly_living_expense'].includes(name))" :key="name"
            :name="'goal.' + name" :spec="field" :value="state.draft.goal[name]!" :class="{ 'draft-changed': changedPaths.includes('goal.' + name) }" :disabled="state.pending || state.recovery || !groupEnabled('目标与规划假设')"
            :error="fieldErrors['goal.' + name]" @change="model.setGoal(name, $event)" @error="model.fieldError('goal.' + name, $event)"
            /></div>
        </div>
      </details>
      <div v-if="model.dirtyCount.value || Object.keys(fieldErrors).length" class="draft-actions" role="status">
        <div><strong>已修改 {{ model.dirtyCount.value }} 项，尚未应用</strong><small>继续修改其他设置；完成后统一校验并保存为一个新版本。</small></div>
        <div class="draft-buttons"><button type="button" :disabled="state.pending || state.recovery" @click="discardDraft">放弃本次修改</button>
          <button type="button" class="primary" data-apply-strategy :disabled="state.pending || state.recovery || !model.dirtyCount.value || !!Object.keys(fieldErrors).length" @click="model.applyChanges()">保存并应用全部修改</button></div>
      </div>
      <p class="history-note">保存前草稿保留在本页；数据新鲜度仍按后台现有规则判断。</p>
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
.strategy-page { min-width: 0; max-width: 1240px; margin: 0 auto; }
.strategy-page h2 { font-size: 17px; margin: 0; }
.strategy-page h3 { font-size: 14px; margin: 0; }
.version-card { margin-top: 0; padding: 15px 22px; background: #f8faff; border-color: var(--pam-accent-border); border-left: 3px solid var(--pam-accent); }
.version-line { display: flex; flex-wrap: wrap; gap: 8px 17px; align-items: center; font-size: 12px; }
.version-caption { color: var(--pam-muted); font-weight: 650; }
.version-line strong { color: var(--pam-ink); font-size: 14px; overflow-wrap: anywhere; }
.version-line a { margin-left: auto; white-space: nowrap; }
.draft-status { color: var(--pam-warning); font-weight: 650; }
.apply-status { color: var(--pam-success); font-weight: 650; }
.version-card p { font-size: 12px; color: var(--pam-muted); margin: 8px 0 0; }
.read-note, .history-note { color: var(--pam-muted); font-size: 12px; margin: 0 0 15px; }
.switches-card, .strategy-group, .history-card { margin-top: 17px; }
.switches-card { padding: 22px 24px 12px; }
.switches-card .read-note { margin: 3px 0 17px; }
.toggle-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 32px; }
.toggle-row { display: flex; justify-content: space-between; align-items: center; gap: 15px; min-height: 71px; border-bottom: 1px solid var(--pam-border-soft); }
.toggle-row p { color: var(--pam-muted); font-size: 11px; margin: 3px 0 0; }
.toggle-row label { display: flex; align-items: center; gap: 7px; white-space: nowrap; font-size: 12px; }
.toggle-row input { width: 16px; height: 16px; margin: 0; }
.strategy-group { min-width: 0; padding: 0; }
.strategy-group summary, .history-card summary { display: flex; align-items: center; justify-content: space-between; gap: 20px; cursor: pointer; list-style: none; padding: 21px 24px; }
.strategy-group summary::-webkit-details-marker, .history-card summary::-webkit-details-marker, .bond-reference summary::-webkit-details-marker { display: none; }
.strategy-group summary::after, .history-card summary::after { content: '⌄'; color: var(--pam-muted); font-size: 19px; line-height: 1; }
.strategy-group[open] > summary::after, .history-card[open] > summary::after { content: '⌃'; }
.strategy-group summary p, .history-card summary p { color: var(--pam-muted); font-size: 12px; margin: 5px 0 0; }
.group-content { padding: 0 24px 22px; }
.disabled-section { opacity: .72; }
.table-scroll { overflow-x: auto; }
.top-group table, .equity-group table { min-width: 680px; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 13px; }
th, td { text-align: left; padding: 10px; border-bottom: 1px solid var(--pam-border-soft); }
.top-group thead th, .equity-group thead th { background: var(--pam-inset); border-bottom: 0; color: var(--pam-muted); font-size: 11px; font-weight: 600; }
.top-group thead th:first-child, .equity-group thead th:first-child { width: 28%; border-radius: 4px 0 0 4px; }
.top-group thead th:last-child, .equity-group thead th:last-child { border-radius: 0 4px 4px 0; }
.top-group tbody th, .equity-group tbody th { white-space: nowrap; }
.top-group tbody tr:last-child th, .top-group tbody tr:last-child td,
.equity-group tbody tr:last-child th, .equity-group tbody tr:last-child td { border-bottom: 0; }
.strategy-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px 24px; }
.bond-panels { display: grid; grid-template-columns: 1fr 1.2fr; gap: 18px; }
.bond-panel { min-width: 0; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-radius); padding: 16px 18px; }
.bond-panel > p { font-size: 11px; color: var(--pam-muted); margin: 3px 0 12px; }
.bond-fields { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.bond-fields.ytm-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.bond-fields :deep(.strategy-field) { border-top: 1px solid var(--pam-border-soft); padding-top: 9px; }
.bond-reference { margin-top: 13px; border-top: 1px solid var(--pam-border-soft); padding-top: 10px; }
.bond-reference summary { cursor: pointer; list-style: none; color: var(--pam-muted); font-size: 12px; }
.bond-reference summary::after { content: ' ⌄'; }
.bond-reference[open] summary::after { content: ' ⌃'; }
.bond-reference .strategy-fields { margin-top: 14px; }
.compact-cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 17px; margin-top: 17px; align-items: start; }
.compact-cards .strategy-group { margin-top: 0; }
:deep(.strategy-field) { min-width: 0; }
:deep(.strategy-field label) { display: block; font-size: 12px; font-weight: 600; margin-bottom: 4px; color: var(--pam-muted); }
:deep(.strategy-field .strategy-value) { display: inline-block; width: auto; max-width: 100%; padding: 2px 0; border: 0; background: transparent; color: var(--pam-ink); text-align: left; font: inherit; font-size: 13px; font-weight: 600; cursor: text; overflow-wrap: anywhere; }
:deep(.strategy-field .strategy-value:disabled) { color: var(--pam-muted); cursor: default; }
:deep(.draft-changed .strategy-value) { color: var(--pam-link); background: var(--pam-accent-soft); border: 1px solid var(--pam-accent-border); border-radius: 4px; padding: 4px 8px; margin: -3px -9px; }
:deep(.strategy-field input:not([type=checkbox])), :deep(.strategy-field select) { max-width: 100%; min-width: 0; border: 0; border-bottom: 1px solid var(--pam-accent); padding: 3px 2px; background: transparent; color: var(--pam-text); font: inherit; }
:deep(.strategy-field input[aria-invalid=true]), :deep(.strategy-field select[aria-invalid=true]) { border-color: var(--pam-danger); }
:deep(.strategy-field label.visually-hidden) { position: absolute; width: 1px; height: 1px; clip: rect(0,0,0,0); overflow: hidden; }
:deep(.field-help), .field-help { display: block; color: var(--pam-muted); font-size: 12px; margin: 6px 0 0; }
:deep(.field-error) { color: var(--pam-danger); display: block; }
.draft-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 16px 24px; margin-top: 19px; padding: 16px 22px; background: #f8faff; border: 1px solid var(--pam-accent-border); border-radius: var(--pam-radius); box-shadow: 0 3px 12px rgb(37 77 170 / 7%); }
.draft-actions strong { display: block; font-size: 13px; }
.draft-actions small { display: block; margin-top: 4px; color: var(--pam-muted); font-size: 11px; }
.draft-buttons { display: flex; flex-wrap: wrap; gap: 10px; }
.draft-buttons .primary { border-color: var(--pam-accent); background: var(--pam-accent); color: white; }
.history-note { margin: 14px 0 0; }
.history-card ul { padding: 0; list-style: none; }
.history-card li { margin: 10px 0; font-size: 12px; overflow-wrap: anywhere; }
.history-card li button { overflow-wrap: anywhere; max-width: 100%; text-align: left; }
.strategy-actions { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 16px; }
.error-message p { margin: 0; }
.error-message ul { margin: 8px 0 0; padding-left: 20px; }
.error-message button { color: inherit; background: transparent; border: 0; padding: 4px 0; text-align: left; text-decoration: underline; font: inherit; cursor: pointer; }
dl { display: grid; grid-template-columns: 170px minmax(0, 1fr); gap: 8px 12px; font-size: 12px; }
dt { color: var(--pam-muted); } dd { margin: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
@media (max-width: 900px) { .toggle-grid, .bond-panels, .compact-cards { grid-template-columns: 1fr; } }
@media (max-width: 650px) { .strategy-fields, .bond-fields, .bond-fields.ytm-fields { grid-template-columns: 1fr; } .version-line a { margin-left: 0; } dl { grid-template-columns: 1fr; gap: 4px; } dd { margin-bottom: 9px; } }
</style>
