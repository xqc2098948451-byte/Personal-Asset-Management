<template>
  <div class="ambient-backdrop" aria-hidden="true"></div>
</template>

<style scoped>
.ambient-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background:
    radial-gradient(ellipse 58% 68% at 12% 8%, rgb(155 143 250 / 25%), transparent),
    radial-gradient(ellipse 55% 60% at 96% 32%, rgb(145 193 250 / 26%), transparent),
    radial-gradient(ellipse 58% 52% at 54% 102%, rgb(219 165 244 / 20%), transparent),
    var(--pam-page);
}
html[data-theme="dark"] .ambient-backdrop {
  background:
    radial-gradient(ellipse 62% 70% at 14% 6%, rgb(78 85 180 / 30%), transparent),
    radial-gradient(ellipse 54% 58% at 96% 36%, rgb(36 120 164 / 21%), transparent),
    radial-gradient(ellipse 50% 46% at 50% 100%, rgb(100 74 169 / 17%), transparent),
    var(--pam-page);
}
</style>
