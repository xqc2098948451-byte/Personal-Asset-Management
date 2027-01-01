<template>
  <div class="ambient-backdrop" aria-hidden="true"></div>
</template>

<style scoped>
.ambient-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background-color: var(--pam-page);
  background-image:
    radial-gradient(ellipse 68% 78% at 4% 0%, rgb(249 253 253 / 90%), transparent),
    radial-gradient(ellipse 62% 74% at 98% 18%, rgb(142 164 172 / 18%), transparent),
    radial-gradient(ellipse 70% 54% at 26% 100%, rgb(0 141 145 / 7%), transparent);
}
html[data-theme="dark"] .ambient-backdrop {
  background-image:
    radial-gradient(ellipse 64% 74% at 6% 0%, rgb(194 130 160 / 12%), transparent),
    radial-gradient(ellipse 72% 70% at 100% 32%, rgb(89 96 107 / 14%), transparent),
    radial-gradient(ellipse 62% 55% at 44% 100%, rgb(170 111 148 / 7%), transparent);
}
@media (prefers-reduced-transparency: reduce) {
  .ambient-backdrop, html[data-theme="dark"] .ambient-backdrop { background-image: none; }
}
</style>
