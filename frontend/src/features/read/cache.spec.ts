import { defineComponent, h, ref } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiClient } from '../../api/client'
import { useResource, type ReadTransport } from './resource'

const mounted: Array<{ unmount(): void }> = []
beforeEach(() => { vi.useFakeTimers(); api.state.sessionEpoch++; api.state.authenticated = true })
afterEach(() => { mounted.splice(0).forEach(w => w.unmount()); api.state.authenticated = false; vi.useRealTimers() })
function setup(transport: ReadTransport, key = ref('a')) {
  let resource!: ReturnType<typeof useResource<string>>
  const wrapper = mount(defineComponent({ setup() {
    resource = useResource(() => transport.request<string>('/' + key.value), { key: () => key.value, transport })
    return () => h('div', resource.value.value ?? 'loading')
  } }))
  mounted.push(wrapper)
  return { wrapper, resource, key }
}
function deferred<T>() { let resolve!: (v: T) => void; const promise = new Promise<T>(r => { resolve = r }); return { promise, resolve } }
const json = (value: unknown) => new Response(JSON.stringify(value), { headers: { 'Content-Type': 'application/json' } })

describe('session-only decoded read cache', () => {
  it('reuses a recent successful view immediately when the page is mounted again', async () => {
    let calls = 0
    const transport: ReadTransport = { request: async <T>() => { calls++; return 'saved' as T } }
    const first = setup(transport); await flushPromises(); first.wrapper.unmount()
    const second = setup(transport)
    expect(second.wrapper.text()).toBe('saved')
    await flushPromises(); expect(calls).toBe(1)
  })
  it('restores each category independently without showing another category or waiting on revisit', async () => {
    const counts: string[] = []
    const transport: ReadTransport = { request: async <T>(path: string) => { counts.push(path); return path as T } }
    const { wrapper, key } = setup(transport); await flushPromises()
    key.value = 'b'; await flushPromises(); expect(wrapper.text()).toBe('/b')
    key.value = 'a'; await flushPromises(); expect(wrapper.text()).toBe('/a')
    expect(counts).toEqual(['/a', '/b'])
  })
  it('keeps a stale view visible during background revalidation', async () => {
    let fail = false
    const pending = deferred<string>()
    const transport: ReadTransport = { request: async <T>() => (fail ? await pending.promise : 'saved') as T }
    const first = setup(transport); await flushPromises(); const stamp = first.resource.receivedAt.value; first.wrapper.unmount()
    fail = true; await vi.advanceTimersByTimeAsync(31_000)
    const second = setup(transport); expect(second.wrapper.text()).toBe('saved'); expect(second.resource.busy.value).toBe(true)
    pending.resolve('new'); await flushPromises(); expect(second.wrapper.text()).toBe('new')
    expect(second.resource.receivedAt.value).not.toBe(stamp)
  })
  it('keeps successful data after failure and retries immediately on revisit', async () => {
    let calls = 0, fail = false
    const transport: ReadTransport = { request: async <T>() => { calls++; if (fail) throw new Error('offline'); return 'saved' as T } }
    const first = setup(transport); await flushPromises()
    fail = true; await first.resource.refresh()
    expect(first.wrapper.text()).toBe('saved'); expect(first.resource.error.value).toBeTruthy()
    first.wrapper.unmount(); fail = false
    const second = setup(transport); expect(second.wrapper.text()).toBe('saved')
    await flushPromises(); expect(calls).toBe(3); expect(second.resource.error.value).toBe('')
  })
  it('bounds the cache capacity and prevents view mutations from changing a saved snapshot', async () => {
    const transport: ReadTransport = { request: async <T>(path: string) => ({ path }) as T }
    const key = ref('a')
    const { resource, wrapper } = setup(transport, key); await flushPromises()
    ;(resource.value.value as unknown as { path: string }).path = 'local'
    wrapper.unmount()
    const second = setup(transport, key); expect(second.resource.value.value).toEqual({ path: '/a' })
    for (let i = 0; i < 81; i++) { key.value = String(i); await flushPromises() }
    key.value = 'a'
    expect(second.resource.value.value).toBeNull()
    await flushPromises(); expect(second.resource.value.value).toEqual({ path: '/a' })
  })
  it('does not reuse cache after logout/login or between transports', async () => {
    const transport: ReadTransport = { request: async <T>() => 'owner one' as T }
    const first = setup(transport); await flushPromises(); first.wrapper.unmount()
    const pending = deferred<string>()
    const second = setup({ request: async <T>() => await pending.promise as T })
    expect(second.wrapper.text()).toBe('loading')
    api.state.sessionEpoch++; api.state.authenticated = false
    expect(second.resource.value.value).toBeNull()
    api.state.authenticated = true
    const third = setup(transport)
    expect(third.wrapper.text()).toBe('loading')
    pending.resolve('old owner'); await flushPromises(); expect(second.resource.value.value).toBeNull()
  })
  it('discards an older category request that finishes after a newer selection', async () => {
    const old = deferred<string>()
    const transport: ReadTransport = { request: async <T>(path: string) => (path === '/a' ? await old.promise : 'b') as T }
    const { wrapper, key } = setup(transport); key.value = 'b'; await flushPromises()
    old.resolve('a'); await flushPromises(); expect(wrapper.text()).toBe('b')
  })
  it('expires long-unused cached data rather than presenting it indefinitely', async () => {
    const pending = deferred<string>(); let wait = false
    const transport: ReadTransport = { request: async <T>() => (wait ? await pending.promise : 'old') as T }
    const first = setup(transport); await flushPromises(); first.wrapper.unmount()
    wait = true; await vi.advanceTimersByTimeAsync(600_000)
    expect(setup(transport).wrapper.text()).toBe('loading'); pending.resolve('new'); await flushPromises()
  })
  it('invalidates cached views both when a mutation starts and when it finishes', async () => {
    const writing = deferred<Response>(); let value = 'before'
    const client = new ApiClient(async (path, options) => {
      if (path === '/auth/csrf/') return json({ csrfToken: 'fixture' })
      if (options?.method === 'POST') return writing.promise
      return json(value)
    })
    const first = setup(client); await flushPromises(); first.wrapper.unmount()
    const write = client.request('/api/v1/cash/calibration/', { method: 'POST', body: {} }); await flushPromises()
    const during = setup(client); expect(during.wrapper.text()).toBe('loading'); await flushPromises(); during.wrapper.unmount()
    value = 'after'; writing.resolve(json({ saved: true })); await write
    const after = setup(client); expect(after.wrapper.text()).toBe('loading'); await flushPromises(); expect(after.wrapper.text()).toBe('after')
  })
  it.each([false, true])('recovers automatically after a write invalidates an old read (failed response: %s)', async failed => {
    const old = deferred<Response>(); let reads = 0, writes = 0
    const client = new ApiClient(async (path, options) => {
      if (path === '/auth/csrf/') return json({ csrfToken: 'fixture' })
      if (options?.method === 'POST') { writes++; return json({ saved: true }) }
      return ++reads === 1 ? old.promise : json('fresh')
    })
    const { resource } = setup(client)
    await client.request('/api/v1/cash/calibration/', { method: 'POST', body: {} })
    old.resolve(failed ? new Response(JSON.stringify({ code: 'REJECTED' }), { status: 503 }) : json('stale'))
    await flushPromises(); expect(resource.value.value).toBe('fresh')
    expect(reads).toBe(2); expect(writes).toBe(1); expect(resource.busy.value).toBe(false)
  })
})
