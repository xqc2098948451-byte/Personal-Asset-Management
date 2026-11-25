import { createMemoryHistory } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'
import { ApiClient } from '../api/client'
import { createAppRouter, navigation, nextRoute } from './index'

describe('frozen navigation and server session boundary', () => {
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
