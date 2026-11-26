<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { season, theme } from '../features/theme/seasonal-theme'
import springLight from '../assets/seasons/spring-light.jpg'
import springDark from '../assets/seasons/spring-dark.jpg'
import summerLight from '../assets/seasons/summer-light.jpg'
import summerDark from '../assets/seasons/summer-dark.jpg'
import autumnLight from '../assets/seasons/autumn-light.jpg'
import autumnDark from '../assets/seasons/autumn-dark.jpg'
import winterLight from '../assets/seasons/winter-light.jpg'
import winterDark from '../assets/seasons/winter-dark.jpg'

const paintings = {
  spring: { light: springLight, dark: springDark },
  summer: { light: summerLight, dark: summerDark },
  autumn: { light: autumnLight, dark: autumnDark },
  winter: { light: winterLight, dark: winterDark },
}
const selected = computed(() => paintings[season.value][theme.value])
const visible = ref(selected.value)

watch(selected, async (url, _, onCleanup) => {
  if (url === visible.value) return
  let canceled = false
  onCleanup(() => { canceled = true })
  const painting = new Image()
  painting.src = url
  try {
    await painting.decode()
    if (!canceled) visible.value = url
  } catch {
    // Preserve the current painting if the next image cannot be displayed.
  }
})
</script>

<template>
  <div class="seasonal-backdrop" aria-hidden="true">
    <Transition name="painting">
      <div :key="visible" class="seasonal-painting" :style="{ backgroundImage: `url(${visible})` }"></div>
    </Transition>
    <div class="seasonal-mist"></div>
  </div>
</template>

<style scoped>
.seasonal-backdrop { position: fixed; inset: 0; z-index: 0; pointer-events: none; background: var(--pam-page); }
.seasonal-painting, .seasonal-mist { position: absolute; inset: 0; }
.seasonal-painting { background-size: cover; background-position: center center; }
.seasonal-mist {
  z-index: 2;
  background:
    radial-gradient(ellipse at 56% 34%, var(--pam-mist-core) 0%, var(--pam-mist-mid) 46%, transparent 87%),
    linear-gradient(180deg, var(--pam-mist-top), transparent 48%, var(--pam-mist-base));
}
.painting-enter-active { z-index: 1; transition: opacity 320ms ease; }
.painting-enter-from, .painting-leave-to { opacity: 0; }
/* Hold the outgoing painting under the fade so the page color never flashes through. */
.painting-leave-active { transition: opacity 1ms step-end 320ms; }
@media (prefers-reduced-motion: reduce) {
  .painting-enter-active, .painting-leave-active { transition: none; }
}
</style>
