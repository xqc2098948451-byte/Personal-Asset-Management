<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { api, ApiError } from '../api/client'
import AndroidDownloadQr from '../components/AndroidDownloadQr.vue'
import CommandDrawer from '../features/commands/CommandDrawer.vue'
import { isAndroid } from '../features/mobile/android'
import { checkAndroidUpdate, type AndroidUpdate } from '../features/mobile/update'
import { season, seasonLabels, seasonMode, setSeasonMode, theme, toggleTheme } from '../features/theme/seasonal-theme'
import type { SeasonMode } from '../features/theme/seasonal-theme'
import { adminNavigation, navigation } from '../router/index'
const signingOut = ref(false)
const error = ref('')
const desktopCollapsed = ref(localStorage.getItem('pam-sidebar-collapsed') === 'true')
const route = useRoute()
const viewport = window.matchMedia?.('(max-width: 650px)')
const narrow = ref(viewport?.matches ?? false)
const mobileOpen = ref(false)
const moreOpen = ref(false)
const downloadOpen = ref(false)
const android = isAndroid()
const availableUpdate = ref<AndroidUpdate | null>(null)
const checkingUpdate = ref(false)
const updateStatus = ref('')
const collapsed = computed(() => narrow.value ? !mobileOpen.value : desktopCollapsed.value)
const toggleLabel = computed(() => collapsed.value ? '展开侧栏' : '收起侧栏')
const seasonPicker = ref<HTMLDetailsElement>()
const seasonTrigger = ref<HTMLElement>()
const seasonLabel = computed(() => seasonMode.value === 'auto' ? `自动 · ${seasonLabels[season.value]}` : seasonLabels[seasonMode.value])

function resize(event: MediaQueryListEvent) {
  narrow.value = event.matches
  mobileOpen.value = false
  moreOpen.value = false
}
onMounted(() => {
  viewport?.addEventListener('change', resize)
  if (android) void checkForUpdate()
})
onUnmounted(() => viewport?.removeEventListener('change', resize))
watch(() => route.fullPath, () => {
  mobileOpen.value = false
  moreOpen.value = false
  downloadOpen.value = false
  if (seasonPicker.value) seasonPicker.value.open = false
})

const monitorIcon = 'M3 12h4l3-6 4 12 3-6h4'
const navIcons = {
  '/overview': 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  '/equity': 'M3 4v16h18M6 15l5-5 4 3 6-7m-5 0h5v5',
  '/bonds': 'M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm2 5h8m-8 4h8m-8 4h4',
  '/gold': 'm3 17 3-9h12l3 9H3Zm3 0 2-4h8l2 4',
  '/cash': 'M4 6h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Zm10 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM6 12h1m10 0h1',
  '/strategy': 'M4 7h5m4 0h7M4 17h9m4 0h3M9 4v6m4 4v6',
  '/history': 'M6 3h8l5 5v13H6zM14 3v5h5M9 12h7m-7 4h7',
  '/settings': monitorIcon,
  '/admin/accounts': 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 20v-1a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v1',
  '/admin/system': monitorIcon,
}
const groups = computed(() => {
  const role = api.state.role
  if (role === 'ACCOUNT_ADMIN') return [{ label: '', items: adminNavigation }]
  return [
    { label: '', items: navigation.slice(0, 1) },
    { label: '资产', items: navigation.slice(1, 5) },
    { label: '管理', items: navigation.slice(5).filter(item => role !== 'INVESTOR' || item.path !== '/settings') },
  ]
})
const mobileTabs = computed(() => api.state.role === 'ACCOUNT_ADMIN' ? adminNavigation : navigation.slice(0, 4))
const moreItems = computed(() => groups.value.flatMap(group => [...group.items])
  .filter(item => !mobileTabs.value.some(tab => tab.path === item.path)))
const moreActive = computed(() => moreItems.value.some(item => item.path === route.path))

function closeMore() {
  if (!signingOut.value) moreOpen.value = false
}

function openAndroidDownload() {
  moreOpen.value = false
  downloadOpen.value = true
}

async function checkForUpdate(manual = false) {
  if (checkingUpdate.value) return
  checkingUpdate.value = true
  updateStatus.value = ''
  try {
    availableUpdate.value = await checkAndroidUpdate()
    if (manual) {
      if (availableUpdate.value) closeMore()
      else updateStatus.value = '当前已是最新版本。'
    }
  } catch {
    if (manual) updateStatus.value = '暂时无法检查更新，请稍后重试。'
  } finally {
    checkingUpdate.value = false
  }
}

function toggleSidebar() {
  if (narrow.value) {
    mobileOpen.value = !mobileOpen.value
    return
  }
  desktopCollapsed.value = !desktopCollapsed.value
  localStorage.setItem('pam-sidebar-collapsed', String(desktopCollapsed.value))
}
function toggleFromSurface(event: MouseEvent) {
  if (event.target instanceof Element && !event.target.closest('a,button,.sidebar-appearance')) toggleSidebar()
}
function closeSeasonPicker() {
  if (!seasonPicker.value?.open) return
  seasonPicker.value.open = false
  seasonTrigger.value?.focus()
}
function selectSeason(mode: SeasonMode) {
  setSeasonMode(mode)
  closeSeasonPicker()
}
async function logout() {
  signingOut.value = true; error.value = ''
  try { await api.logout() } catch (cause) {
    error.value = cause instanceof ApiError && cause.code === 'UNRESOLVED_MUTATION'
      ? '历史更正结果尚待核实。请返回历史页面使用原请求重试，确认结果后再退出。' : '退出未成功，请重试。'
  }
  finally { signingOut.value = false }
}
</script>

<template>
  <div class="app-shell" :class="{ 'sidebar-collapsed': collapsed, 'android-shell': android }">
    <a class="skip-link" href="#main-content">跳到页面内容</a>
    <aside class="sidebar" @click="toggleFromSurface">
      <button class="brand nav-toggle" type="button" aria-controls="main-nav" :aria-expanded="!collapsed"
        :aria-label="toggleLabel" :title="toggleLabel" @click="toggleSidebar">
        <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false"><path d="M4 6h16M4 12h11M4 18h16" /></svg>
      </button>
      <nav id="main-nav" aria-label="主导航">
        <div v-for="group in groups" :key="group.label" class="nav-group">
          <span v-if="group.label" class="nav-title">{{ group.label }}</span>
          <RouterLink v-for="item in group.items" :key="item.path" class="nav-item"
            :to="item.path" :title="item.label" :aria-label="item.label" @click="mobileOpen = false">
            <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false"><path :d="navIcons[item.path]" /></svg>
            <span class="nav-label">{{ item.label }}</span>
          </RouterLink>
        </div>
      </nav>
      <footer class="sidebar-footer">
        <div class="sidebar-appearance">
          <button class="appearance-button" type="button" aria-label="深色模式" :aria-pressed="theme === 'dark'"
            :title="theme === 'dark' ? '切换为浅色' : '切换为深色'" @click="toggleTheme">
            <span class="appearance-icon" aria-hidden="true">{{ theme === 'dark' ? '☾' : '☀' }}</span>
            <span class="nav-label">{{ theme === 'dark' ? '深色' : '浅色' }}</span>
          </button>
          <details ref="seasonPicker" class="season-picker" @keydown.esc="closeSeasonPicker">
            <summary ref="seasonTrigger" class="appearance-button" :aria-label="`季节：${seasonLabel}`" :title="`季节：${seasonLabel}`">
              <span class="appearance-icon" aria-hidden="true">{{ collapsed && seasonMode !== 'auto' ? seasonLabels[season] : '◷' }}</span>
              <span class="nav-label">{{ seasonLabel }}</span>
            </summary>
            <div class="season-choices" role="group" aria-label="选择季节">
              <button v-for="(label, mode) in seasonLabels" :key="mode" type="button" :aria-pressed="seasonMode === mode"
                @click="selectSeason(mode)">{{ label }}</button>
            </div>
          </details>
        </div>
        <button v-if="!android" class="sidebar-action nav-item" type="button" title="下载 Android 应用"
          aria-label="下载 Android 应用" aria-haspopup="dialog" :disabled="signingOut" @click="openAndroidDownload">
          <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false"><path d="M12 3v12m-5-5 5 5 5-5M5 16v5h14v-5" /></svg>
          <span class="nav-label">下载 Android 应用</span>
        </button>
        <button class="sidebar-account sidebar-action nav-item" type="button" :disabled="signingOut" title="退出登录" aria-label="退出登录" @click="logout">
          <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false"><path d="M10 4H5v16h5m-1-8h12m-4-4 4 4-4 4" /></svg>
          <span class="nav-label">{{ signingOut ? '正在退出…' : '退出登录' }}</span>
        </button>
      </footer>
    </aside>
    <div class="workspace">
      <p v-if="error && !moreOpen" role="alert" class="error-message">{{ error }}</p>
      <main id="main-content" tabindex="-1">
        <RouterView v-if="api.state.authenticated" :key="api.state.accountId ?? 'trial'" v-slot="{ Component }">
          <KeepAlive :max="6" :include="['OverviewView', 'EquityView', 'BondsView', 'GoldView', 'CashView', 'HistoryView']">
            <component :is="Component" />
          </KeepAlive>
        </RouterView>
      </main>
    </div>
    <nav class="mobile-nav" aria-label="移动导航">
      <RouterLink v-for="item in mobileTabs" :key="item.path" class="mobile-tab" :to="item.path">
        <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false"><path :d="navIcons[item.path]" /></svg>
        <span>{{ item.label }}</span>
      </RouterLink>
      <button class="mobile-tab" :class="{ 'mobile-tab-active': moreActive }" type="button"
        aria-haspopup="dialog" :aria-expanded="moreOpen" @click="moreOpen = true">
        <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false">
          <path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3" />
        </svg>
        <span>更多</span>
      </button>
    </nav>
    <CommandDrawer v-if="moreOpen" mode="sheet" title="更多" backdrop-class="mobile-more-backdrop"
      class="mobile-more-sheet" :busy="signingOut" @close="closeMore">
      <header class="mobile-more-header">
        <h2>更多</h2>
        <button type="button" :disabled="signingOut" @click="closeMore">关闭</button>
      </header>
      <div v-if="moreItems.length" class="mobile-more-links">
        <RouterLink v-for="item in moreItems" :key="item.path" class="nav-item" :to="item.path" @click="closeMore">
          <svg viewBox="0 0 24 24" class="nav-icon" aria-hidden="true" focusable="false"><path :d="navIcons[item.path]" /></svg>
          {{ item.label }}
        </RouterLink>
      </div>
      <details class="mobile-more-appearance">
        <summary>外观</summary>
        <button type="button" class="appearance-button" aria-label="深色模式" :aria-pressed="theme === 'dark'" @click="toggleTheme">
          {{ theme === 'dark' ? '深色' : '浅色' }}
        </button>
        <div class="season-choices" role="group" aria-label="选择季节">
          <button v-for="(label, mode) in seasonLabels" :key="mode" type="button" :aria-pressed="seasonMode === mode"
            @click="setSeasonMode(mode)">{{ label }}</button>
        </div>
      </details>
      <button v-if="!android" class="mobile-more-action" type="button" aria-label="下载 Android 应用"
        aria-haspopup="dialog" :disabled="signingOut" @click="openAndroidDownload">下载 Android 应用</button>
      <template v-else>
        <button class="mobile-more-action" type="button" :disabled="checkingUpdate || signingOut" @click="checkForUpdate(true)">
          {{ checkingUpdate ? '正在检查更新…' : '检查更新' }}
        </button>
        <p class="update-status" role="status">{{ updateStatus }}</p>
      </template>
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>
      <button class="mobile-more-action mobile-more-logout" type="button" :disabled="signingOut" @click="logout">
        {{ signingOut ? '正在退出…' : '退出登录' }}
      </button>
    </CommandDrawer>
    <CommandDrawer v-else-if="downloadOpen" mode="sheet" title="下载 Android 应用"
      backdrop-class="mobile-more-backdrop android-dialog-backdrop" class="android-dialog" @close="downloadOpen = false">
      <header class="mobile-more-header">
        <h2>下载 Android 应用</h2>
        <button type="button" @click="downloadOpen = false">关闭</button>
      </header>
      <AndroidDownloadQr />
    </CommandDrawer>
    <CommandDrawer v-else-if="availableUpdate && !signingOut" mode="sheet" title="发现 Android 更新"
      backdrop-class="mobile-more-backdrop android-dialog-backdrop" class="android-dialog" @close="availableUpdate = null">
      <h2>发现 Android 更新</h2>
      <p>安装包版本号 {{ availableUpdate.versionCode }}</p>
      <div class="update-actions">
        <button type="button" @click="availableUpdate = null">稍后再说</button>
        <a :href="availableUpdate.downloadUrl">下载更新</a>
      </div>
    </CommandDrawer>
  </div>
</template>

<style scoped src="./app-shell.css"></style>
