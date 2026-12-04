<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { season, theme } from '../features/theme/seasonal-theme'
import springLight from '../assets/seasons/spring-light.jpg'
import springDark from '../assets/seasons/spring-dark.jpg'
import summerLight from '../assets/seasons/summer-light.jpg'
import summerDark from '../assets/seasons/summer-dark.jpg'
import autumnLight from '../assets/seasons/autumn-light.jpg'
import autumnDark from '../assets/seasons/autumn-dark.jpg'
import winterLight from '../assets/seasons/winter-light.jpg'
import winterDark from '../assets/seasons/winter-dark.jpg'
import springLightMobile from '../assets/seasons/spring-light-mobile.jpg'
import springDarkMobile from '../assets/seasons/spring-dark-mobile.jpg'
import summerLightMobile from '../assets/seasons/summer-light-mobile.jpg'
import summerDarkMobile from '../assets/seasons/summer-dark-mobile.jpg'
import autumnLightMobile from '../assets/seasons/autumn-light-mobile.jpg'
import autumnDarkMobile from '../assets/seasons/autumn-dark-mobile.jpg'
import winterLightMobile from '../assets/seasons/winter-light-mobile.jpg'
import winterDarkMobile from '../assets/seasons/winter-dark-mobile.jpg'

const MOBILE_PORTRAIT_QUERY = '(max-width: 768px), ((max-width: 1024px) and (orientation: portrait))'

const desktopPaintings = {
  spring: { light: springLight, dark: springDark },
  summer: { light: summerLight, dark: summerDark },
  autumn: { light: autumnLight, dark: autumnDark },
  winter: { light: winterLight, dark: winterDark },
}

const mobilePaintings = {
  spring: { light: springLightMobile, dark: springDarkMobile },
  summer: { light: summerLightMobile, dark: summerDarkMobile },
  autumn: { light: autumnLightMobile, dark: autumnDarkMobile },
  winter: { light: winterLightMobile, dark: winterDarkMobile },
}

function readMobilePortrait(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false
  }
  return window.matchMedia(MOBILE_PORTRAIT_QUERY).matches
}

const isMobilePortrait = ref(readMobilePortrait())
const selected = computed(() => (isMobilePortrait.value ? mobilePaintings : desktopPaintings)[season.value][theme.value])
const visible = ref(selected.value)

let mediaQueryList: MediaQueryList | null = null
function handleViewportChange(event: MediaQueryListEvent) {
  isMobilePortrait.value = event.matches
}

onMounted(() => {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
  mediaQueryList = window.matchMedia(MOBILE_PORTRAIT_QUERY)
  isMobilePortrait.value = mediaQueryList.matches
  if (typeof mediaQueryList.addEventListener === 'function') {
    mediaQueryList.addEventListener('change', handleViewportChange)
  } else if (typeof mediaQueryList.addListener === 'function') {
    mediaQueryList.addListener(handleViewportChange)
  }
})

onBeforeUnmount(() => {
  if (!mediaQueryList) return
  if (typeof mediaQueryList.removeEventListener === 'function') {
    mediaQueryList.removeEventListener('change', handleViewportChange)
  } else if (typeof mediaQueryList.removeListener === 'function') {
    mediaQueryList.removeListener(handleViewportChange)
  }
})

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
.seasonal-backdrop { position: fixed; inset: 0; z-index: 0; pointer-events: none; background: var(--pam-page); contain: strict; will-change: transform; }
.seasonal-painting, .seasonal-mist { position: absolute; inset: 0; }
.seasonal-painting { background-size: cover; background-position: center center; }
@media (max-width: 768px), ((max-width: 1024px) and (orientation: portrait)) {
  .seasonal-painting { background-position: center bottom; }
}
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
