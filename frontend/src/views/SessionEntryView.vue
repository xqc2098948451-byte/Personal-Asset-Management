<script setup lang="ts">
import LineIcon from '../components/LineIcon.vue'
import MagicCircleBackdrop from '../features/auth/MagicCircleBackdrop.vue'
import { theme, toggleTheme } from '../features/theme/seasonal-theme'
</script>

<template>
  <div class="session-entry-view">
    <MagicCircleBackdrop />
    <button class="session-theme-toggle" type="button" aria-label="深色模式"
      :aria-pressed="theme === 'dark'" @click="toggleTheme">
      <LineIcon :name="theme === 'dark' ? 'moon' : 'sun'" />
      {{ theme === 'dark' ? '深色' : '浅色' }}
    </button>
    <slot />
  </div>
</template>

<style scoped>
.session-entry-view {
  --entry-paper: #FAF4FF;
  --entry-ink: #14162E;
  --entry-label: #433B54;
  --entry-accent: #533EB0;
  --entry-on-accent: #FFFFFF;
  --entry-error: #992044;
  --entry-rule: #65567D;
  --entry-veil: linear-gradient(170deg, rgba(250,244,255,0.30), rgba(250,244,255,0.14));
  --pam-focus: var(--entry-accent);
  min-width: 0;
  background: var(--entry-paper);
  color: var(--entry-ink);
  font-family: ui-sans-serif, system-ui, sans-serif;
}
html[data-theme="dark"] .session-entry-view {
  --entry-paper: #14162E;
  --entry-ink: #EAE4D7;
  --entry-label: #CFCBE0;
  --entry-accent: #B8ABFF;
  --entry-on-accent: #14162E;
  --entry-error: #FF9EB5;
  --entry-rule: #A093C4;
  --entry-veil: linear-gradient(170deg, rgba(20,22,46,0.34), rgba(20,22,46,0.16));
}
.session-entry-view .session-theme-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  min-width: 48px;
  padding-inline: 16px;
  background: var(--entry-paper);
  color: var(--entry-ink);
  border-color: var(--entry-rule);
  font-size: 16px;
  backdrop-filter: none;
}
.session-entry-view .session-theme-toggle:hover { color: var(--entry-accent); }
</style>
