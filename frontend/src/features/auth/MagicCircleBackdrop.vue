<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { theme } from '../theme/seasonal-theme'

const canvas = ref<HTMLCanvasElement>()
const compact = window.matchMedia?.('(max-width: 650px)')
const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')
const cx = ref(compact?.matches ? 235 : 400)
const cy = 280
const viewBox = computed(() => `0 0 ${cx.value * 2} 560`)
// 先天八卦，内爻到外爻，1 为阳。
const trigrams = ['111', '110', '101', '100', '000', '001', '010', '011']
let frame: number | undefined
let observer: ResizeObserver | undefined

function redraw() {
  if (frame !== undefined) cancelAnimationFrame(frame)
  cx.value = compact?.matches ? 235 : 400
  const surface = canvas.value
  const ctx = surface?.getContext('2d')
  if (!surface || !ctx) return
  const scale = Math.min(devicePixelRatio, 2) * surface.clientWidth / (cx.value * 2)
  surface.width = Math.round(cx.value * 2 * scale)
  surface.height = Math.round(560 * scale)
  ctx.setTransform(scale, 0, 0, scale, surface.width / 2, surface.height / 2)
  const dark = theme.value === 'dark'
  const aura = ctx.createRadialGradient(0, 0, 10, 0, 0, 280)
  aura.addColorStop(0, dark ? '#7767ff10' : '#ffffffac')
  aura.addColorStop(.62, dark ? '#8c78ff30' : '#ad93ff35')
  aura.addColorStop(1, 'transparent')

  function paint(time: number) {
    if (!ctx) return
    ctx.clearRect(-cx.value, -cy, cx.value * 2, 560)
    ctx.fillStyle = aura
    ctx.fillRect(-cx.value, -cy, cx.value * 2, 560)
    ctx.fillStyle = dark ? '#fff3ce' : '#6651b9'
    for (let i = 0; i < 72; i++) {
      const radius = 80 + i * 73 % 193
      const angle = i * 2.4 + time * (i % 2 ? 1 : -1) * .01 / radius
      ctx.globalAlpha = .46 + .3 * Math.sin(i + time / 1500)
      ctx.beginPath()
      ctx.arc(radius * Math.cos(angle), radius * Math.sin(angle), i % 7 ? .65 : 1.45, 0, Math.PI * 2)
      ctx.fill()
    }
    ctx.globalAlpha = 1
    if (!reduced?.matches) frame = requestAnimationFrame(paint)
  }
  paint(reduced?.matches ? 0 : performance.now())
}

watch(theme, redraw)
onMounted(() => {
  reduced?.addEventListener('change', redraw)
  compact?.addEventListener('change', redraw)
  if (typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(redraw)
  if (canvas.value) observer.observe(canvas.value)
  redraw()
})
onUnmounted(() => {
  observer?.disconnect()
  reduced?.removeEventListener('change', redraw)
  compact?.removeEventListener('change', redraw)
  if (frame !== undefined) cancelAnimationFrame(frame)
})
</script>

<template>
  <div class="magic-circle" aria-hidden="true">
    <canvas ref="canvas" />
    <svg :viewBox="viewBox" fill="none" stroke="currentColor" stroke-width=".75">
      <g :transform="`translate(${cx} ${cy})`">
        <g class="orbit">
          <circle v-for="r in [184, 190, 223, 231, 254]" :key="r" :r="r" />
          <path v-for="n in 120" :key="n" :transform="`rotate(${n * 3})`"
            :d="n % 5 ? 'M0 -231v5' : 'M0 -240v14'" />
          <g v-for="(sign, i) in trigrams" :key="sign" :transform="`rotate(${45 * i})`">
            <path v-for="(line, j) in sign" :key="j" :transform="`translate(0 ${-200 - j * 6})`"
              :d="line === '1' ? 'M-14 0h28' : 'M-14 0h11m6 0h11'" stroke-width="1" />
            <path d="M0 -245l4 -9 -4 -9 -4 9Z" fill="currentColor" />
          </g>
        </g>
        <g class="orbit inner">
          <circle r="172" />
          <circle r="121" />
          <circle r="86" stroke-dasharray="2 4" />
          <rect v-for="a in [0, 45]" :key="a" x="-121" y="-121" width="242" height="242"
            :transform="`rotate(${a})`" />
          <g v-for="n in 8" :key="n" :transform="`rotate(${45 * n})`">
            <circle cy="-171" r="3" fill="currentColor" />
            <path d="M0 -120V-86M-4 -103H4" />
          </g>
        </g>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.magic-circle {
  position: fixed;
  inset: 50% auto auto 50%;
  transform: translate(-50%, -50%);
  width: min(100vw, 144dvh, 1440px);
  aspect-ratio: 800 / 560;
  pointer-events: none;
  color: var(--entry-accent);
}
canvas, svg { position: absolute; inset: 0; width: 100%; height: 100%; }
svg { opacity: .32; }
svg :is(path, circle, rect) { vector-effect: non-scaling-stroke; }
.orbit { transform-origin: 0 0; transform-box: view-box; }
.inner { opacity: .72; }
@media (prefers-reduced-motion: no-preference) {
  .orbit { animation: revolve 240s linear infinite; }
  .inner { animation: revolve 180s linear infinite reverse; }
}
@keyframes revolve { to { transform: rotate(360deg); } }
@media (max-width: 650px) {
  .magic-circle { width: 100vw; aspect-ratio: 470 / 560; }
}
</style>
