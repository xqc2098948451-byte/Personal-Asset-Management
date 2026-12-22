import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'
import { ApiClient } from '../api/client'
import { createAppRouter, installRouteScroll, navigation, nextRoute, prefetchRoute } from './index'

describe('frozen navigation and server session boundary', () => {
  it('prefetches only the intended route and respects reduced data usage', async () => {
    const target = vi.spyOn(navigation[1], 'component').mockRejectedValue(new Error('offline'))
    const other = vi.spyOn(navigation[2], 'component')
    const connection = { saveData: true }
    vi.stubGlobal('navigator', { connection })
    try {
      prefetchRoute('/equity')
      expect(target).not.toHaveBeenCalled()
      connection.saveData = false
      prefetchRoute('/equity')
      prefetchRoute('/equity')
      expect(target).toHaveBeenCalledOnce()
      await Promise.resolve()
      prefetchRoute('/equity')
      expect(target).toHaveBeenCalledTimes(2)
      expect(other).not.toHaveBeenCalled()
    } finally {
      vi.unstubAllGlobals()
    }
  })
  it('has the eight navigation routes and redirects the retired risk page', async () => {
    expect(navigation.map(item => [item.path, item.label])).toEqual([
      ['/overview', '总览'], ['/equity', '股票'], ['/bonds', '债券'], ['/gold', '黄金'],
      ['/cash', '现金'], ['/strategy', '计算参数'], ['/history', '历史报告'], ['/settings', '系统监控'],
    ])
    expect(nextRoute('https://example.com')).toBe('/overview')
    expect(nextRoute('//example.com')).toBe('/overview')
    expect(nextRoute('/bonds')).toBe('/bonds')
    const router = createAppRouter(createMemoryHistory(), new ApiClient(vi.fn().mockResolvedValue(new Response('{"authenticated":true}'))))
    await router.push('/risk')
    expect(router.currentRoute.value.path).toBe('/overview')
  })
  it('redirects expired sessions to login preserving only a valid route, and checks again on navigation', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(new Response('{"code":"AUTH_REQUIRED"}', { status: 403 }))
      .mockResolvedValueOnce(new Response('{"authenticated":true}'))
      .mockResolvedValueOnce(new Response('{"code":"SESSION_EXPIRED"}', { status: 403 }))
    const client = new ApiClient(fetcher)
    const router = createAppRouter(createMemoryHistory(), client)
    await router.push('/bonds')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.next).toBe('/bonds')
    await router.push('/overview')
    expect(router.currentRoute.value.path).toBe('/overview')
    await router.push('/cash')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(client.state.expired).toBe(true)
    expect(fetcher).toHaveBeenCalledTimes(3)
  })
  it('uses a refreshable SPA login URL outside the backend auth prefix', async () => {
    const client = new ApiClient(vi.fn())
    const router = createAppRouter(createMemoryHistory(), client)
    await router.push('/login')
    expect(router.currentRoute.value.name).toBe('login')
    await router.push('/auth/login?next=/cash')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.next).toBe('/cash')
  })

  it.each([
    ['ACCOUNT_ADMIN', '/admin/system'],
    ['INVESTOR', '/overview'],
  ] as const)('resolves a bookmarked monitor page for %s', async (role, expectedPath) => {
    const fetcher = vi.fn(async () => Response.json({ authenticated: true, role, account_id: 3 }))
    const router = createAppRouter(createMemoryHistory(), new ApiClient(fetcher))
    await router.push('/settings')
    expect(router.currentRoute.value.path).toBe(expectedPath)
  })
})

it.each([false, true])('restores entry offsets across breakpoints (switch=%s)', async cross => {
  const panel = document.createElement('div')
  panel.dataset.routeScroll = ''
  document.body.append(panel)
  const page = document.scrollingElement ?? document.documentElement
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/:id', component: { render: () => null } },
  ] })
  installRouteScroll(router)
  async function back() {
    await new Promise<void>(resolve => {
      const remove = router.afterEach(() => { remove(); resolve() })
      router.back()
    })
    await nextTick()
  }
  try {
    vi.stubGlobal('innerWidth', 1024)
    await router.push('/a')
    panel.scrollTop = 140
    await router.push('/b')
    expect(panel.scrollTop).toBe(0)
    vi.stubGlobal('innerWidth', 390)
    page.scrollTop = 350
    await router.push('/a')
    expect(page.scrollTop).toBe(0)
    vi.stubGlobal('innerWidth', cross ? 1024 : 390)
    await back()
    expect((cross ? panel : page).scrollTop).toBe(350)
    vi.stubGlobal('innerWidth', cross ? 390 : 1024)
    await back()
    expect((cross ? page : panel).scrollTop).toBe(140)
    expect((cross ? panel : page).scrollTop).toBe(0)
  } finally {
    vi.unstubAllGlobals()
    panel.remove()
    page.scrollTop = 0
  }
})

it.each(['scroll', 'wheel', 'touchstart', 'touchmove', 'pointerdown', 'keydown'])('stops deferred restoration on %s', async event => {
  const panel = document.createElement('div')
  panel.dataset.routeScroll = ''
  panel.append(document.createElement('main'))
  document.body.append(panel)
  let top = 0, limit = 500
  Object.defineProperty(panel, 'scrollTop', { get: () => top, set: value => { top = Math.min(value, limit) } })
  const disconnect = vi.fn()
  let retry!: () => void
  vi.stubGlobal('innerWidth', 1024)
  vi.stubGlobal('ResizeObserver', class {
    constructor(callback: () => void) { retry = callback }
    observe() {}
    disconnect = disconnect
  })
  try {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:id', component: {} }] })
    installRouteScroll(router)
    await router.push('/a')
    top = 320
    await router.push('/b')
    limit = 20
    await new Promise<void>(resolve => { router.afterEach(() => resolve()); router.back() })
    await nextTick()
    expect(top).toBe(20)
    if (event === 'scroll') {
      panel.dispatchEvent(new Event('scroll'))
      expect(disconnect).not.toHaveBeenCalled()
      top = 8
      panel.dispatchEvent(new Event('scroll'))
    } else window.dispatchEvent(new Event(event))
    expect(disconnect).toHaveBeenCalledOnce()
    limit = 500
    retry()
    expect(top).toBe(event === 'scroll' ? 8 : 20)
  } finally { panel.remove(); vi.unstubAllGlobals() }
})
