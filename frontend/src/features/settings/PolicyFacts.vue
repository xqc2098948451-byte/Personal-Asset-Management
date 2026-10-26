<script setup lang="ts">
import OperationalState from './OperationalState.vue'
import type { RetentionPolicy } from './contracts'
import { present, kind } from './format'
import { label } from '../read/format'
defineProps<{ policy: RetentionPolicy; title: string }>()
</script>
<template><div><h3>{{ title }}</h3><OperationalState :status="policy.status" :reason="policy.reason" />
  <dl v-if="policy.config" class="fact-list"><dt>策略标识 / 版本</dt><dd>{{ policy.policy_id }} / {{ policy.config.version }}</dd>
    <dt>观测 / 原文 / 旧基金池</dt><dd>{{ policy.config.observation_days }} 天 / {{ policy.config.raw_body_days }} 天 / {{ policy.config.superseded_universe_days }} 天</dd>
    <dt>日期口径 / 周期</dt><dd>自然日（业务日期 as_of_date） / {{ label(policy.config.cadence) }} / {{ policy.config.timezone }}</dd>
    <dt>批量上限 / 运行预算</dt><dd>{{ present(policy.config.batch_size, '条') }} / {{ present(policy.config.runtime_budget_seconds, '秒') }}</dd>
    <dt>维护阈值</dt><dd>{{ present(policy.config.maintenance_threshold_bytes, '字节') }}</dd>
    <dt>分类覆盖设置</dt><dd><template v-if="policy.config.observation_overrides && Object.keys(policy.config.observation_overrides).length"><span v-for="(days, category) in policy.config.observation_overrides" :key="category">{{ kind(category) }} {{ days }} 天；</span></template><template v-else>未提供，沿用观测天数</template></dd></dl>
  <p v-else class="read-empty">留存策略配置未提供。</p>
</div></template>
