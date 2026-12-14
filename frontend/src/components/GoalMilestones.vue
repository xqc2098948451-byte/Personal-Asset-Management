<template>
  <div class="milestones" aria-label="目标里程碑">
    <span v-for="n in [25, 50, 75, 100]" :key="n">{{ n }}%</span>
  </div>
</template>
<style scoped>
.milestones { display:grid;grid-template-columns:repeat(4,1fr);text-align:right;font-size:11px;color:var(--pam-muted); }
span::before { content:'';display:block;height:5px;border-right:1px solid var(--pam-muted); }
</style>
