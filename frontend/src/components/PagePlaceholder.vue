<script setup lang="ts">
defineProps<{ title: string; description: string }>()
</script>

<template>
  <section class="page-placeholder">
    <div class="section-header"><p class="eyebrow">个人资产管理</p><h1>{{ title }}</h1><p>{{ description }}</p></div>
    <div class="common-card empty-state" role="status"><span aria-hidden="true" class="empty-icon">—</span>
      <h2>功能尚未开放</h2><p>此页面暂未提供数据与操作。</p>
    </div>
  </section>
</template>
