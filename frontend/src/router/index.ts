import { nextTick, reactive } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import type { RouterHistory } from 'vue-router'
import { api, ApiClient } from '../api/client'
import { tokenFromHash } from '../features/managed-accounts/contracts'
import AppShell from '../layouts/AppShell.vue'
import LoginView from '../views/LoginView.vue'

export const navigation = [
  { path: '/overview', label: '总览', component: () => import('../views/OverviewView.vue') },
  { path: '/equity', label: '股票', component: () => import('../views/EquityView.vue') },
  { path: '/bonds', label: '债券', component: () => import('../views/BondsView.vue') },
  { path: '/gold', label: '黄金', component: () => import('../views/GoldView.vue') },
  { path: '/cash', label: '现金', component: () => import('../views/CashView.vue') },
  { path: '/strategy', label: '计算参数', component: () => import('../views/StrategyView.vue') },
  { path: '/history', label: '历史报告', component: () => import('../views/HistoryView.vue') },
  { path: '/settings', label: '系统监控', component: () => import('../views/SettingsView.vue') },
] as const

export const adminNavigation = [
  { path: '/admin/accounts', name: 'admin-accounts', label: '账号管理', icon: '☷', component: () => import('../views/AccountAdminView.vue') },
  { path: '/admin/system', name: 'admin-system', label: '系统监控', icon: '⌁', component: () => import('../views/AdminSystemView.vue') },
] as const

const prefetched = new Set<string>()
export function prefetchRoute(path: string) {
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection
  if (connection?.saveData || prefetched.has(path)) return
  const target = [...navigation, ...adminNavigation].find(item => item.path === path)
  if (!target) return
  prefetched.add(path)
  void target.component().catch(() => prefetched.delete(path))
}

export function nextRoute(value: unknown): string {
  return [...navigation, ...adminNavigation].find(item => item.path === value)?.path ?? '/overview'
}

function isTokenRoute(name: unknown): name is 'activate' | 'reset-password' {
  return name === 'activate' || name === 'reset-password'
}

export function createAppRouter(history?: RouterHistory, client: ApiClient = api) {
  const tokens = reactive({ activate: null as string | null, 'reset-password': null as string | null })
  const tokenProps = (name: keyof typeof tokens) => () => ({
    token: tokens[name], clearToken: () => { tokens[name] = null },
  })
  if (!history) {
    const entry = window.location.pathname.toLowerCase().slice(1).replace(/\/$/, '')
    if (isTokenRoute(entry) && (window.location.hash || window.location.search)) {
      tokens[entry] = tokenFromHash(window.location.hash)
      window.history.replaceState(window.history.state, '', `/${entry}`)
    }
  }
  const router = createRouter({ history: history ?? createWebHistory(), routes: [
    { path: '/login', name: 'login', component: LoginView },
    { path: '/activate', name: 'activate', component: () => import('../views/ActivateView.vue'),
      meta: { title: '激活账号' }, props: tokenProps('activate') },
    { path: '/reset-password', name: 'reset-password', component: () => import('../views/ResetPasswordView.vue'),
      meta: { title: '重置密码' }, props: tokenProps('reset-password') },
    { path: '/auth/login', redirect: to => ({ name: 'login', query: to.query }) },
    { path: '/risk', redirect: '/overview' },
    { path: '/', component: AppShell, children: [
      { path: '', redirect: '/overview' },
      ...navigation.map(item => ({ path: item.path.slice(1), name: item.path.slice(1),
        component: item.component, meta: { requiresSession: true, title: item.label } })),
      ...adminNavigation.map(item => ({ path: item.path.slice(1), name: item.name,
        component: item.component, meta: { requiresSession: true, requiresAdmin: true, title: item.label } })),
    ] },
    { path: '/:pathMatch(.*)*', redirect: '/overview' },
  ] })
  if (!history && 'scrollRestoration' in window.history) window.history.scrollRestoration = 'manual'
  installRouteScroll(router)
  router.beforeEach(async to => {
    if (isTokenRoute(to.name) && (to.hash || Object.keys(to.query).length)) {
      tokens[to.name] = tokenFromHash(to.hash)
      return { name: to.name, replace: true }
    }
    if (!to.meta.requiresSession) return true
    try {
      prefetchRoute(to.path)
      if (!await client.checkSession()) return { name: 'login', query: { next: nextRoute(to.path) } }
      const admin = client.state.role === 'ACCOUNT_ADMIN'
      if (to.meta.requiresAdmin) return admin ? true : { name: 'overview', replace: true }
      if (to.name === 'settings' && client.state.role !== null) {
        return { name: admin ? 'admin-system' : 'overview', replace: true }
      }
      if (admin) return { name: 'admin-accounts', replace: true }
      return true
    } catch {
      return { name: 'login', query: { next: nextRoute(to.path), unavailable: '1' } }
    }
  })
  router.afterEach((to, from, failure) => {
    if (failure) return
    if (isTokenRoute(from.name) && to.name !== from.name) tokens[from.name] = null
    document.title = `${typeof to.meta.title === 'string' ? to.meta.title : '登录'} · 个人资产管理`
  })
  return router
}

export function installRouteScroll(router: ReturnType<typeof createRouter>) {
  const history = router.options.history
  const saved = new Map<number, { path: string; offset: number }>()
  let index = Number(history.state.position ?? 0)
  let pop: number | undefined
  let pending: (() => void) | undefined
  history.listen((_to, _from, info) => { pop = index + info.delta })
  router.afterEach((to, from, failure) => {
    const restoring = pop !== undefined
    const target = Number(history.state.position ?? pop ?? index + 1)
    pop = undefined
    if (failure) return
    pending?.()
    const page = document.scrollingElement ?? document.documentElement
    const workspace = () => document.querySelector<HTMLElement>('[data-route-scroll]')
    const scroller = () => window.innerWidth > 650 ? workspace() ?? page : page
    const previous = scroller()
    if (from.meta.requiresSession && !to.meta.requiresSession) saved.clear()
    else saved.set(index, { path: from.path, offset: previous.scrollTop || (previous === page ? window.scrollY : 0) })
    index = target
    if (!restoring) saved.delete(target)
    const entry = restoring ? saved.get(index) : undefined
    const offset = entry?.path === to.path ? entry.offset : 0
    void nextTick(() => {
      if (router.currentRoute.value !== to) return
      const events = ['wheel', 'touchstart', 'touchmove', 'pointerdown', 'keydown']
      let observer: ResizeObserver | undefined
      let timeout: number | undefined
      let stopped = false
      let lastOwner: Element | undefined
      let lastTop = 0
      function onScroll(event: Event) {
        // Ignore scroll events queued by our own clamped assignments.
        if ((event.target === lastOwner || event.target === document || event.target === window)
          && lastOwner?.scrollTop !== lastTop) stop()
      }
      function stop() {
        stopped = true
        observer?.disconnect()
        window.removeEventListener('scroll', onScroll, true)
        window.clearTimeout(timeout)
        for (const event of events) window.removeEventListener(event, stop, true)
        if (pending === stop) pending = undefined
      }
      function restore() {
        if (stopped) return
        const owner = scroller()
        const panel = workspace()
        if (panel && panel !== owner) panel.scrollTop = 0
        if (owner !== page) page.scrollTop = 0
        owner.scrollTop = offset
        lastOwner = owner
        lastTop = owner.scrollTop
        if (Math.abs(lastTop - offset) < 1) stop()
      }
      const main = workspace()?.querySelector('main')
      if (main && offset && typeof ResizeObserver !== 'undefined') {
        pending = stop
        observer = new ResizeObserver(restore)
        observer.observe(main)
        window.addEventListener('scroll', onScroll, true)
        for (const event of events) window.addEventListener(event, stop, true)
        timeout = window.setTimeout(stop, 2000)
      }
      restore()
    })
  })
}
