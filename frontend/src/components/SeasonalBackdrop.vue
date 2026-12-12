<template>
  <div class="ambient-backdrop" aria-hidden="true"></div>
</template>

<style scoped>
.ambient-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: var(--pam-canvas-glow) var(--pam-page);
}
html[data-theme="dark"] .ambient-backdrop { background-color: #0d1017; }
</style>
