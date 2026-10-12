import { createRouter, createWebHistory } from 'vue-router'
import type { RouterHistory } from 'vue-router'
import { api, ApiClient } from '../api/client'
import AppShell from '../layouts/AppShell.vue'
import LoginView from '../views/LoginView.vue'
import OverviewView from '../views/OverviewView.vue'
import EquityView from '../views/EquityView.vue'
import BondsView from '../views/BondsView.vue'
import GoldView from '../views/GoldView.vue'
import CashView from '../views/CashView.vue'
import StrategyView from '../views/StrategyView.vue'
import RiskView from '../views/RiskView.vue'
import HistoryView from '../views/HistoryView.vue'
import SettingsView from '../views/SettingsView.vue'

export const navigation = [
  { path: '/overview', label: '总览', component: OverviewView },
  { path: '/equity', label: '股票', component: EquityView },
  { path: '/bonds', label: '债券', component: BondsView },
  { path: '/gold', label: '黄金', component: GoldView },
  { path: '/cash', label: '现金', component: CashView },
  { path: '/strategy', label: '策略设置', component: StrategyView },
  { path: '/risk', label: '风险提示', component: RiskView },
  { path: '/history', label: '历史报告', component: HistoryView },
  { path: '/settings', label: '系统设置', component: SettingsView },
] as const

export function nextRoute(value: unknown): string {
  return navigation.some(item => item.path === value) ? value as string : '/overview'
}

export function createAppRouter(history: RouterHistory = createWebHistory(), client: ApiClient = api) {
  const router = createRouter({ history, routes: [
    { path: '/auth/login', name: 'login', component: LoginView },
    { path: '/', component: AppShell, children: [
      { path: '', redirect: '/overview' },
      ...navigation.map(item => ({ path: item.path.slice(1), name: item.path.slice(1),
        component: item.component, meta: { requiresSession: true, title: item.label } })),
    ] },
    { path: '/:pathMatch(.*)*', redirect: '/overview' },
  ] })
  router.beforeEach(async to => {
    if (!to.meta.requiresSession) return true
    try {
      if (await client.checkSession()) return true
      return { name: 'login', query: { next: nextRoute(to.path) } }
    } catch {
      return { name: 'login', query: { next: nextRoute(to.path), unavailable: '1' } }
    }
  })
  router.afterEach(to => { document.title = `${typeof to.meta.title === 'string' ? to.meta.title : '登录'} · 个人资产管理` })
  return router
}
