import { shallowRef } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import type { RouterHistory } from 'vue-router'
import { api, ApiClient } from '../api/client'
import { tokenFromHash } from '../features/managed-accounts/contracts'
import AppShell from '../layouts/AppShell.vue'
import LoginView from '../views/LoginView.vue'
import OverviewView from '../views/OverviewView.vue'
import EquityView from '../views/EquityView.vue'
import BondsView from '../views/BondsView.vue'
import GoldView from '../views/GoldView.vue'
import CashView from '../views/CashView.vue'
import StrategyView from '../views/StrategyView.vue'
import HistoryView from '../views/HistoryView.vue'
import SettingsView from '../views/SettingsView.vue'

export const navigation = [
  { path: '/overview', label: '总览', component: OverviewView },
  { path: '/equity', label: '股票', component: EquityView },
  { path: '/bonds', label: '债券', component: BondsView },
  { path: '/gold', label: '黄金', component: GoldView },
  { path: '/cash', label: '现金', component: CashView },
  { path: '/strategy', label: '计算参数', component: StrategyView },
  { path: '/history', label: '历史报告', component: HistoryView },
  { path: '/settings', label: '系统监控', component: SettingsView },
] as const

export const adminNavigation = [
  { path: '/admin/accounts', name: 'admin-accounts', label: '账号管理', icon: '☷', component: () => import('../views/AccountAdminView.vue') },
  { path: '/admin/system', name: 'admin-system', label: '系统监控', icon: '⌁', component: () => import('../views/AdminSystemView.vue') },
] as const

export function nextRoute(value: unknown): string {
  return [...navigation, ...adminNavigation].find(item => item.path === value)?.path ?? '/overview'
}

export function createAppRouter(history?: RouterHistory, client: ApiClient = api) {
  const activationToken = shallowRef<string | null>(null)
  const clearActivationToken = () => { activationToken.value = null }
  if (!history && /^\/activate\/?$/i.test(window.location.pathname) && (window.location.hash || window.location.search)) {
    activationToken.value = tokenFromHash(window.location.hash)
    window.history.replaceState(window.history.state, '', '/activate')
  }
  const router = createRouter({ history: history ?? createWebHistory(), routes: [
    { path: '/login', name: 'login', component: LoginView },
    { path: '/activate', name: 'activate', component: () => import('../views/ActivateView.vue'),
      meta: { title: '激活账号' }, props: () => ({ token: activationToken.value, clearActivationToken }) },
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
    if (to.name === 'activate' && (to.hash || Object.keys(to.query).length)) {
      activationToken.value = tokenFromHash(to.hash)
      return { name: 'activate', replace: true }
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
    if (from.name === 'activate' && to.name !== 'activate') clearActivationToken()
    document.title = `${typeof to.meta.title === 'string' ? to.meta.title : '登录'} · 个人资产管理`
  })
  return router
}
