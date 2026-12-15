<template>
  <div class="milestones" aria-label="目标里程碑">
    <span v-for="n in [25, 50, 75, 100]" :key="n">{{ n }}%</span>
  </div>
</template>
<style scoped>
.milestones {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 3px;
  text-align: right;
  color: var(--pam-muted);
  font: 11px var(--pam-numeric-font);
  font-variant-numeric: tabular-nums;
}
span { position: relative; padding-top: 8px; }
span::before {
  content: '';
  position: absolute;
  inset: -8px 0 auto;
  height: 8px;
  border-radius: var(--pam-pill-radius);
  box-shadow: 0 0 0 2px var(--pam-surface);
}
span::after {
  content: '';
  position: absolute;
  inset: -9px 0 auto auto;
  width: 10px;
  height: 10px;
  border: 2px solid var(--pam-surface);
  border-radius: 50%;
  background: var(--pam-accent);
}
</style>
