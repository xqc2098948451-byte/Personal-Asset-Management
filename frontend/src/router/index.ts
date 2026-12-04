import { reactive } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import type { RouterHistory } from 'vue-router'
import { api, ApiClient } from '../api/client'
import { tokenFromHash } from '../features/managed-accounts/contracts'
import AppShell from '../layouts/AppShell.vue'
import LoginView from '../views/LoginView.vue'
import OverviewView from '../views/OverviewView.vue'

export const navigation = [
  { path: '/overview', label: '总览', component: OverviewView },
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

let prefetchedMain = false
export function prefetchMainRoutes() {
  if (prefetchedMain) return
  prefetchedMain = true
  for (const item of navigation) {
    if (typeof item.component === 'function') {
      void Promise.resolve((item.component as () => Promise<unknown>)()).catch(() => {})
    }
  }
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
  router.beforeEach(async to => {
    if (isTokenRoute(to.name) && (to.hash || Object.keys(to.query).length)) {
      tokens[to.name] = tokenFromHash(to.hash)
      return { name: to.name, replace: true }
    }
    if (!to.meta.requiresSession) return true
    try {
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
