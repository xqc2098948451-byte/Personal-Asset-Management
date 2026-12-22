import { onBeforeUnmount, ref, shallowReactive, watch } from 'vue'
import { ApiError } from '../../api/client'
import { useResource, type ReadTransport } from './resource'

export type DisplaySnapshot = { schema_version: 1; scope: 'PUBLIC' | 'ACCOUNT' | 'SYSTEM';
  state: 'CURRENT' | 'STALE' | 'ERROR'; generated_at: string; valid_until: string; version: string; reason: string | null;
  safety_checked_at?: string; safety_valid_until?: string }

export function snapshotMetadata(value: unknown): DisplaySnapshot | null {
  const metadata = (value as { display_snapshot?: unknown } | null)?.display_snapshot
  if (metadata === undefined) return null // Compatible with a backend not activated yet.
  if (!metadata || typeof metadata !== 'object') throw new ApiError(0, 'INVALID_RESPONSE')
  const s = metadata as DisplaySnapshot
  if (s.schema_version !== 1 || !['PUBLIC', 'ACCOUNT', 'SYSTEM'].includes(s.scope)
      || !['CURRENT', 'STALE', 'ERROR'].includes(s.state) || typeof s.version !== 'string'
      || !Number.isFinite(Date.parse(s.generated_at)) || !Number.isFinite(Date.parse(s.valid_until))) {
    throw new ApiError(0, 'INVALID_RESPONSE')
  }
  return s
}
export function snapshotCurrent(s: DisplaySnapshot | null, now: number, legacyUntil = Infinity): boolean {
  return s === null ? legacyUntil > now : s.state === 'CURRENT' && Date.parse(s.valid_until) > now
    && ((s.safety_checked_at === undefined && s.safety_valid_until === undefined)
      || (Date.parse(s.safety_checked_at ?? '') <= now && now < Date.parse(s.safety_valid_until ?? '')))
}
export function useReadClock() {
  const now = ref(Date.now())
  const tick = () => { now.value = Date.now() }
  const timer = setInterval(tick, 1000)
  onBeforeUnmount(() => clearInterval(timer))
  return { now, tick }
}
export function useSnapshotClock(snapshots: () => (DisplaySnapshot | null | undefined)[]) {
  const now = ref(Date.now())
  watch(snapshots, (values, _, cleanup) => {
    let timer: ReturnType<typeof setTimeout> | undefined
    const update = () => {
      now.value = Date.now()
      const deadlines = values.flatMap(s => s?.state === 'CURRENT' ? [Date.parse(s.valid_until)] : [])
      const next = Math.min(...deadlines.filter(t => t > now.value))
      if (Number.isFinite(next)) timer = setTimeout(update, Math.min(2147483647, next - now.value))
    }
    update()
    cleanup(() => clearTimeout(timer))
  }, { immediate: true })
  return now
}
/** Monitoring must age out even while a new GET is pending or a tab is idle. */
export function useDisplaySnapshotReader(client: ReadTransport) {
  const metadata = shallowReactive(new Map<string, DisplaySnapshot | null>())
  const legacyUntil = shallowReactive(new Map<string, number>())
  const { now, tick } = useReadClock()
  async function read<T>(path: string, decode: (value: unknown) => T): Promise<T> {
    const raw = await client.request(path)
    const info = snapshotMetadata(raw)
    const result = decode(raw)
    metadata.set(path, info)
    const midnight = new Date(); midnight.setHours(24, 0, 0, 0)
    legacyUntil.set(path, Math.min(Date.now() + 60_000, midnight.getTime()))
    tick()
    return result
  }
  return {
    metadata, now, read,
    current: (path: string) => metadata.has(path) && snapshotCurrent(metadata.get(path)!, now.value, legacyUntil.get(path) ?? 0),
    resource<T>(path: string, decode: (value: unknown) => T, cache?: Parameters<typeof useResource<T>>[1],
      options?: Parameters<typeof useResource>[2]) {
      return useResource(() => read(path, decode), cache, options)
    },
  }
}
