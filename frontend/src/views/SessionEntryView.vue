<script setup lang="ts">
import { theme, toggleTheme } from '../features/theme/seasonal-theme'
</script>

<template>
  <div class="session-entry-view">
    <button class="session-theme-toggle appearance-button" type="button" aria-label="深色模式"
      :aria-pressed="theme === 'dark'" @click="toggleTheme">
      <span aria-hidden="true">{{ theme === 'dark' ? '☾' : '☀' }}</span>
      {{ theme === 'dark' ? '深色' : '浅色' }}
    </button>
    <slot />
  </div>
</template>

<style scoped>
.session-entry-view { min-width: 0; }
.session-entry-view .session-theme-toggle { box-shadow: var(--pam-card-shadow); color: var(--pam-ink); }
</style>
