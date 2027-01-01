<script setup lang="ts">
import { defineAsyncComponent, h, onActivated, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { registerOverlay } from '../mobile/android'
import ChangePreview from './ChangePreview.vue'
import type { ConfirmationPreview } from './types'
const props = defineProps<{ modelValue: boolean; preview: ConfirmationPreview; labels?: Record<string, string> }>()
const emit = defineEmits<{ confirm: []; cancel: [] }>()
const ElDialog = defineAsyncComponent({
  loader: async () => {
    const [component] = await Promise.all([
      import('element-plus/es/components/dialog/index.mjs'),
      import('element-plus/theme-chalk/base.css'),
      import('element-plus/theme-chalk/el-overlay.css'),
      import('element-plus/theme-chalk/el-dialog.css'),
    ])
    return component.ElDialog
  },
  errorComponent: {
    inheritAttrs: false,
    setup() {
      return () => props.modelValue
        ? h('div', { role: 'alert' }, [h('button', { type: 'button', onClick: () => emit('cancel') }, '确认窗口加载失败，取消')])
        : null
    },
  },
  onError(_error, _retry, fail) { fail() },
})
const visited = ref(false)
watch(() => props.modelValue, open => { if (open) visited.value = true }, { immediate: true })
const active = ref(true)
function deactivate() { active.value = false }
onActivated(() => { active.value = true })
onDeactivated(deactivate)
onBeforeUnmount(deactivate)
watch(() => active.value && props.modelValue, (open, _, cleanup) => {
  if (open) cleanup(registerOverlay(() => emit('cancel')).remove)
}, { immediate: true, flush: 'sync' })
const reasons: Record<string, string> = { ARCHIVE: '归档当前记录并保留历史', UNITS_ZERO: '已持有份额归零',
  FACE_AMOUNT_ZERO: '债券面额归零', TOTAL_COST_CHANGE_REVIEW_REQUIRED: '总成本修改', CASH_AMOUNT_CHANGE_REVIEW_REQUIRED: '现金金额修改' }
</script>

<template>
  <ElDialog v-if="visited && active" :close-on-press-escape="false" :model-value="modelValue" title="高影响修改：请再次确认" modal-class="pam-overlay-backdrop" header-class="pam-overlay__header" body-class="pam-overlay__body" footer-class="pam-overlay__footer pam-overlay__actions"
    :show-close="false" @close="emit('cancel')" class="manual-high-impact pam-overlay pam-overlay--cal pam-overlay--confirm">
    <template #header><span class="pam-overlay__title">高影响修改：请再次确认</span></template>
    <template v-if="preview.fund_check?.mode === 'HISTORICAL'">
      <p>保存 {{ preview.candidate.as_of }} 的历史校对证据。当前持仓继续使用较新的确认。</p>
      <p>实际份额 {{ preview.fund_check.comparison.units.reported }} 份 · 平台市值 {{ preview.fund_check.comparison.market_value.reported }} 元 · 浮动盈亏 {{ preview.fund_check.comparison.unrealized_pl.reported }} 元</p>
    </template>
    <p v-else>请单独核对下列修改及原值、新值。此操作只确认账户事实，不代表已执行买卖或资金划转。</p>
    <ul class="impact-warning"><li v-for="(item, index) in preview.high_impact" :key="index">{{ reasons[item.reason] ?? '服务端要求对该修改再次确认' }}</li></ul>
    <ChangePreview v-if="preview.fund_check?.mode !== 'HISTORICAL'" :preview="preview" :labels="labels" />
    <template #footer><button class="pam-btn" type="button" @click="emit('cancel')">返回核对</button>
      <button type="button" class="pam-btn pam-btn--primary" @click="emit('confirm')">我已核对，确认此修改</button></template>
  </ElDialog>
</template>
