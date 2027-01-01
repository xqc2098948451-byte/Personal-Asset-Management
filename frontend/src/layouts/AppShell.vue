<script setup lang="ts">
import { privacyMode, togglePrivacy } from '../features/theme/privacy'
import BrandMark from '../components/BrandMark.vue'
import LineIcon from '../components/LineIcon.vue'
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { api, ApiError } from '../api/client'
import CommandDrawer from '../features/commands/CommandDrawer.vue'
import { isAndroid, trackViewport } from '../features/mobile/android'
import {
  watchAndroidUpdateReturns, androidReleaseVersion, cancelAndroidDownload, downloadSize, checkAndroidUpdate, downloadAndroidUpdate, type AndroidUpdate, type AndroidUpdateProgress,
} from '../features/mobile/update'
import { theme, toggleTheme } from '../features/theme/seasonal-theme'
import { adminNavigation, navigation, prefetchRoute } from '../router/index'
const signingOut = ref(false)
const error = ref('')
const sidebarKey = 'pam-sidebar-collapsed'
function readCollapsed() {
  try { return localStorage.getItem(sidebarKey) === 'true' } catch { return false }
}
function saveCollapsed(collapsed: boolean) {
  try { localStorage.setItem(sidebarKey, String(collapsed)) } catch { /* 当前页面仍生效 */ }
}
const desktopCollapsed = ref(readCollapsed())
function onPrivacyShortcut(event: KeyboardEvent) {
  if (event.defaultPrevented || event.isComposing || event.repeat || event.altKey ||
      (event.ctrlKey && event.metaKey) || !event.shiftKey || event.key.toLowerCase() !== 'p') return
  if (event.target instanceof HTMLElement && (event.target.isContentEditable || event.target.closest('input, textarea, select'))) return
  event.preventDefault()
  togglePrivacy()
}
const route = useRoute()
const viewport = window.matchMedia?.('(max-width: 650px)')
const rail = window.matchMedia?.('(max-width: 900px), (orientation: landscape) and (max-height: 540px)')
const compactRail = ref(rail?.matches ?? false)
function syncRail() { compactRail.value = !!rail?.matches }
const moreOpen = ref(false)
const android = isAndroid()
const availableUpdate = ref<AndroidUpdate | null>(null)
const checkingUpdate = ref(false)
const updateStatus = ref('')
const installingUpdate = ref(false)
const returnMessage = ref('')
let stopUpdateReturns: (() => void) | undefined
const installerOpened = ref(false)
const updateProgress = ref<AndroidUpdateProgress | null>(null)
const updateInstallError = ref('')
const updateIntegrityFailed = ref(false)
let download: AbortController | undefined
const cancelling = ref(false)
function cancelFailed(controller: AbortController) {
  if (download !== controller) return
  cancelling.value = false
  updateInstallError.value = '暂时无法取消，请稍后重试。'
}
function cancelDownload() {
  const controller = download
  if (!controller) return
  cancelling.value = true
  if (controller.signal.aborted) void cancelAndroidDownload().catch(() => cancelFailed(controller))
  else controller.abort()
}
function detachDownload() {
  const previous = download
  download = undefined
  previous?.abort()
  installingUpdate.value = false
  cancelling.value = false
  updateProgress.value = null
}
watch(() => [api.state.sessionEpoch, api.state.accountId, api.state.authenticated], detachDownload, { flush: 'sync' })
const updatePercentage = computed(() => {
  const progress = updateProgress.value
  if (!progress?.totalBytes) return undefined
  return Math.min(100, Math.floor(100 * progress.downloadedBytes / progress.totalBytes))
})

function resize(event: MediaQueryListEvent) {
  if (!event.matches) moreOpen.value = false
}
let stopViewport: (() => void) | undefined
onMounted(() => {
  window.addEventListener('keydown', onPrivacyShortcut)
  stopViewport = trackViewport()
  rail?.addEventListener('change', syncRail)
  viewport?.addEventListener('change', resize)
  if (android) {
    stopUpdateReturns = watchAndroidUpdateReturns((event, granted) => {
      if (!availableUpdate.value) return
      installerOpened.value = false
      updateInstallError.value = ''
      returnMessage.value = event === 'installerReturned'
        ? '已从系统安装界面返回。如未完成更新，可重试。'
        : granted ? '已允许安装，请重试更新。' : '已从系统设置返回，请确认安装权限后重试。'
    })
    void checkForUpdate()
  }
})
onBeforeUnmount(() => {
  detachDownload()
  stopUpdateReturns?.()
  window.removeEventListener('keydown', onPrivacyShortcut)
  stopViewport?.()
  rail?.removeEventListener('change', syncRail)
  viewport?.removeEventListener('change', resize)
})
watch(() => route.fullPath, () => {
  moreOpen.value = false
})

const navIcons = {
  '/overview': 'overview',
  '/equity': 'equity',
  '/bonds': 'bond',
  '/gold': 'gold',
  '/cash': 'cash',
  '/strategy': 'strategy',
  '/history': 'history',
  '/settings': 'monitor',
  '/admin/accounts': 'accounts',
  '/admin/system': 'monitor',
} as const
const investorItems = computed(() => navigation.filter(item => item.path !== '/settings'))
const groups = computed(() => {
  const role = api.state.role
  if (role === 'ACCOUNT_ADMIN') return [{ label: '', items: adminNavigation }]
  return [
    { label: '', items: investorItems.value.slice(0, 1) },
    { label: '资产', items: investorItems.value.slice(1, 5) },
    { label: '管理', items: investorItems.value.slice(5) },
  ]
})
const tabsKey = 'pam-mobile-tabs'
const defaults = ['/overview', '/equity', '/bonds', '/gold']
function readTabs(): string[] {
  try {
    const paths: unknown = JSON.parse(localStorage.getItem(tabsKey) ?? 'null')
    if (Array.isArray(paths) && paths.length === 4 && new Set(paths).size === 4
      && paths.every(path => investorItems.value.some(item => item.path === path))) return paths
  } catch { /* 存储不可用或内容损坏 */ }
  return defaults
}
const pinned = ref(readTabs())
const storageWarning = ref(false)
watch(() => api.state.role, () => { pinned.value = readTabs() }, { flush: 'sync' })
const mobileTabs = computed(() => api.state.role === 'ACCOUNT_ADMIN' ? adminNavigation
  : pinned.value.map(path => investorItems.value.find(item => item.path === path)!))
function saveTabs(paths: string[]) {
  pinned.value = paths
  try {
    localStorage.setItem(tabsKey, JSON.stringify(paths))
    storageWarning.value = false
  } catch { storageWarning.value = true }
}
function replaceTab(index: number, path: string) {
  if (!investorItems.value.some(item => item.path === path)) return
  const paths = [...pinned.value]
  const previous = paths.indexOf(path)
  if (previous >= 0) paths[previous] = paths[index]!
  paths[index] = path
  saveTabs(paths)
}
const moreGroups = computed(() => groups.value.map(group => ({
  label: group.label,
  items: group.items.filter(item => !mobileTabs.value.some(tab => tab.path === item.path)),
})).filter(group => group.items.length))
const moreItems = computed(() => moreGroups.value.flatMap(group => group.items))
const moreActive = computed(() => moreItems.value.some(item => item.path === route.path))

const dockIndex = computed(() => moreOpen.value || moreActive.value
  ? mobileTabs.value.length : mobileTabs.value.findIndex(item => item.path === route.path))

// Measure the current row relative to the nav, including group headings and touch targets.
const mainNav = ref<HTMLElement>()
const lens = ref<{ height: string, transform: string }>()
function alignLens() {
  const item = mainNav.value?.querySelector<HTMLElement>('[aria-current="page"]')
  lens.value = item?.offsetHeight
    ? { height: item.offsetHeight + 'px', transform: `translateY(${item.offsetTop}px)` }
    : undefined
}
let navObserver: ResizeObserver | undefined
onMounted(() => {
  alignLens()
  if (mainNav.value && typeof ResizeObserver !== 'undefined') {
    navObserver = new ResizeObserver(alignLens)
    navObserver.observe(mainNav.value)
  }
})
watch([() => route.path, groups, desktopCollapsed, compactRail], alignLens, { flush: 'post' })
onBeforeUnmount(() => navObserver?.disconnect())

function closeMore() {
  if (!signingOut.value) moreOpen.value = false
}

async function checkForUpdate(manual = false) {
  if (checkingUpdate.value || installingUpdate.value) return
  returnMessage.value = ''
  checkingUpdate.value = true
  updateStatus.value = ''
  try {
    availableUpdate.value = await checkAndroidUpdate()
    updateIntegrityFailed.value = !!availableUpdate.value && !availableUpdate.value.sha256
    updateInstallError.value = updateIntegrityFailed.value
      ? '发布元数据缺少有效的 SHA-256 摘要，已禁用下载。请重新检查更新。' : ''
    installerOpened.value = false
    if (manual) {
      if (availableUpdate.value) closeMore()
      else updateStatus.value = '当前已是最新版本。'
    }
  } catch {
    if (updateIntegrityFailed.value) updateInstallError.value = '暂时无法重新检查更新，请稍后重试。'
    else if (manual) updateStatus.value = '暂时无法检查更新，请稍后重试。'
  } finally {
    checkingUpdate.value = false
  }
}

function closeUpdate() {
  if (!installingUpdate.value) availableUpdate.value = null
}

async function installUpdate() {
  const update = availableUpdate.value
  if (!update?.sha256 || installingUpdate.value || updateIntegrityFailed.value) return

  returnMessage.value = ''
  installingUpdate.value = true
  installerOpened.value = false
  updateProgress.value = null
  updateInstallError.value = ''
  const controller = new AbortController()
  download = controller
  try {
    await downloadAndroidUpdate(update, progress => {
      if (download === controller) updateProgress.value = progress
    }, controller.signal, () => cancelFailed(controller))
    if (download !== controller || returnMessage.value) return
    installerOpened.value = true
  } catch (cause) {
    if (download !== controller || returnMessage.value) return
    const code = cause && typeof cause === 'object' && 'code' in cause ? cause.code : undefined
    switch (code) {
      case 'DOWNLOAD_CANCELLED':
        updateInstallError.value = '已取消下载。'
        break
      case 'INSTALL_PERMISSION_REQUIRED':
        updateInstallError.value = '请在系统设置中允许本应用安装未知应用，返回后重试。'
        break
      case 'CHECKSUM_MISMATCH':
        updateIntegrityFailed.value = true
        updateInstallError.value = '安装包 SHA-256 校验失败，请重新检查更新后再试。'
        break
      case 'INVALID_APK':
        updateIntegrityFailed.value = true
        updateInstallError.value = '安装包与当前应用不匹配，请重新检查更新。'
        break
      case 'INSTALL_LAUNCH_FAILED':
        updateInstallError.value = '无法打开系统安装界面，请重试。'
        break
      default:
        updateInstallError.value = '暂时无法下载并安装更新，请重试。'
    }
  } finally {
    if (download === controller) {
      download = undefined
      cancelling.value = false
      installingUpdate.value = false
    }
  }
}

function toggleSidebar() {
  if (compactRail.value) return
  desktopCollapsed.value = !desktopCollapsed.value
  saveCollapsed(desktopCollapsed.value)
}
function onSidebarClick(event: MouseEvent) {
  if (event.target instanceof Element && !event.target.closest('a, button')) toggleSidebar()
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
  <div class="app-shell" :class="{ 'sidebar-collapsed': compactRail || desktopCollapsed, 'android-shell': android }">
    <a class="skip-link" href="#main-content">跳到页面内容</a>
    <aside class="sidebar" :tabindex="compactRail ? -1 : 0"
      :aria-label="compactRail ? '导航' : desktopCollapsed ? '侧栏，按回车或空格展开' : '侧栏，按回车或空格收起'"
      :title="compactRail ? '导航' : desktopCollapsed ? '点击空白处展开侧边栏' : '点击空白处收起侧边栏'"
      @click="onSidebarClick" @keydown.self.enter.prevent="toggleSidebar" @keydown.self.space.prevent="toggleSidebar">
      <header class="sidebar-header">
        <div class="brand sidebar-brand">
          <span class="brand-mark sidebar-mark" aria-hidden="true">
            <BrandMark />
          </span>
          <span class="sidebar-brand-label">资产管理</span>
        </div>
      </header>
      <nav id="main-nav" ref="mainNav" aria-label="主导航">
        <span v-if="lens" class="lg-slider" aria-hidden="true" :style="lens"></span>
        <div v-for="group in groups" :key="group.label" class="nav-group">
          <span v-if="group.label" class="nav-title">{{ group.label }}</span>
          <RouterLink v-for="item in group.items" :key="item.path" class="nav-item" @pointerenter="prefetchRoute(item.path)" @focusin="prefetchRoute(item.path)"
            :to="item.path" :title="item.label" :aria-label="item.label">
            <LineIcon class="nav-icon" :name="navIcons[item.path]" />
            <span class="nav-label" :data-label="item.label"><span>{{ item.label }}</span></span>
          </RouterLink>
        </div>
      </nav>
      <footer class="sidebar-footer">
        <div class="sidebar-appearance">
          <button type="button" class="appearance-button nav-item" aria-keyshortcuts="Shift+P Control+Shift+P Meta+Shift+P" :aria-pressed="privacyMode" @click="togglePrivacy"
            :aria-label="privacyMode ? '显示金额' : '隐藏金额'" :title="privacyMode ? '显示金额' : '隐藏金额'">
            <svg class="appearance-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
              <path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3"/><path v-if="privacyMode" d="M3 3L21 21"/>
            </svg>
            <span class="nav-label">{{ privacyMode ? '显示金额' : '隐藏金额' }}</span>
          </button>
          <button class="appearance-button nav-item" type="button" aria-label="深色模式" :aria-pressed="theme === 'dark'"
            :title="theme === 'dark' ? '切换为浅色' : '切换为深色'" @click="toggleTheme">
            <LineIcon class="appearance-icon" :name="theme === 'dark' ? 'moon' : 'sun'" />
            <span class="nav-label">{{ theme === 'dark' ? '深色' : '浅色' }}</span>
          </button>
        </div>
        <button v-if="android" class="sidebar-action nav-item" type="button" title="检查更新" aria-label="检查更新"
          :disabled="checkingUpdate || signingOut" @click="checkForUpdate(true)">
          <LineIcon class="nav-icon" name="refresh" />
          <span class="nav-label">{{ checkingUpdate ? '正在检查更新…' : '检查更新' }}</span>
        </button>
        <button class="sidebar-account sidebar-action nav-item" type="button" :disabled="signingOut" title="退出登录" aria-label="退出登录" @click="logout">
          <LineIcon class="nav-icon" name="logout" />
          <span class="nav-label">{{ signingOut ? '正在退出…' : '退出登录' }}</span>
        </button>
      </footer>
    </aside>
    <div class="workspace" data-route-scroll :class="{ 'overview-workspace': route.path === '/overview' }">
      <p v-if="error && !moreOpen" role="alert" class="error-message">{{ error }}</p>
      <p v-if="updateStatus && !moreOpen" role="status" class="update-status workspace-update-status">{{ updateStatus }}</p>
      <main id="main-content" tabindex="-1">
        <RouterView v-if="api.state.authenticated" :key="`${api.state.sessionEpoch}:${api.state.accountId ?? 'trial'}`" v-slot="{ Component }">
          <KeepAlive :max="7" :include="['OverviewView', 'EquityView', 'BondsView', 'GoldView', 'CashView', 'HistoryView', 'StrategyView']">
            <component :is="Component" />
          </KeepAlive>
        </RouterView>
      </main>
    </div>
    <nav class="mobile-nav" aria-label="移动导航" :style="{ '--slots': mobileTabs.length + 1 }">
      <span v-if="dockIndex >= 0" class="lg-slider" aria-hidden="true"
        :style="{ transform: `translateX(${dockIndex * 100}%)` }"></span>
      <RouterLink v-for="item in mobileTabs" :key="item.path" class="mobile-tab" @touchstart.passive="prefetchRoute(item.path)" @focusin="prefetchRoute(item.path)" :to="item.path">
        <LineIcon class="nav-icon" :name="navIcons[item.path]" />
        <span>{{ item.label }}</span>
      </RouterLink>
      <button class="mobile-tab" :aria-current="moreActive ? 'location' : undefined" :class="{ 'mobile-tab-active': moreActive }" type="button"
        aria-haspopup="dialog" :aria-expanded="moreOpen" @click="moreOpen = true">
        <span class="more-icon">
          <LineIcon class="nav-icon" name="more" />
          <i v-if="moreActive" class="more-dot" aria-hidden="true"></i>
        </span>
        <span>更多</span>
      </button>
    </nav>
    <CommandDrawer v-if="moreOpen" mode="sheet" title="更多" backdrop-class="mobile-more-backdrop"
      class="bottom-sheet mobile-more-sheet pam-overlay--sm" :busy="signingOut" @close="closeMore">
      <span class="pam-overlay__grabber mobile-more-handle" aria-hidden="true"></span>
      <div class="pam-overlay__header">
        <span class="pam-overlay__title">更多</span>
        <button type="button" class="mobile-more-close" :disabled="signingOut" @click="closeMore">关闭</button>
      </div>
      <div class="pam-overlay__body">
      <div v-for="group in moreGroups" :key="group.label" class="mobile-more-links"
        role="group" :aria-label="group.label || '导航'">
        <span v-if="group.label" class="nav-title">{{ group.label }}</span>
        <RouterLink v-for="item in group.items" :key="item.path" class="nav-item"
          @pointerenter="prefetchRoute(item.path)" @focusin="prefetchRoute(item.path)" :to="item.path" @click="closeMore">
          <LineIcon class="nav-icon" :name="navIcons[item.path]" />
          {{ item.label }}
        </RouterLink>
      </div>
      <div class="sheet-tiles">
        <button type="button" class="nav-item mobile-more-appearance" :aria-pressed="privacyMode" @click="togglePrivacy"
            :aria-label="privacyMode ? '显示金额' : '隐藏金额'" :title="privacyMode ? '显示金额' : '隐藏金额'">
            <svg class="appearance-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
              <path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3"/><path v-if="privacyMode" d="M3 3L21 21"/>
            </svg>
            <span>{{ privacyMode ? '显示金额' : '隐藏金额' }}</span>
          </button>
          <button type="button" class="nav-item mobile-more-appearance" aria-label="深色模式" :aria-pressed="theme === 'dark'" @click="toggleTheme">
          <LineIcon class="appearance-icon" :name="theme === 'dark' ? 'moon' : 'sun'" />
          <span>外观</span>
          <span class="mobile-more-theme-state">{{ theme === 'dark' ? '深色' : '浅色' }}</span>
        </button>
      </div>
      <details v-if="api.state.role !== 'ACCOUNT_ADMIN'" class="tab-editor">
        <summary>自定义底部导航（4 项）</summary>
        <small>选择已固定的页面可交换位置。</small>
        <div v-for="(item, index) in mobileTabs" :key="item.path">
          <select :aria-label="`第 ${index + 1} 项`" :value="item.path"
            @change="replaceTab(index, ($event.target as HTMLSelectElement).value)">
            <option v-for="choice in investorItems" :key="choice.path" :value="choice.path">{{ choice.label }}</option>
          </select>
          <button type="button" :aria-label="'上移' + item.label" :disabled="index === 0" @click="replaceTab(index - 1, item.path)">↑</button>
          <button type="button" :aria-label="'下移' + item.label" :disabled="index === 3" @click="replaceTab(index + 1, item.path)">↓</button>
        </div>
        <button type="button" @click="saveTabs(defaults)">恢复默认</button>
        <small v-if="storageWarning" role="status">无法保存偏好，仅本次生效。</small>
      </details>
      <template v-if="android">
        <button class="mobile-more-action" type="button" :disabled="checkingUpdate || signingOut" @click="checkForUpdate(true)">
          {{ checkingUpdate ? '正在检查更新…' : '检查更新' }}
        </button>
        <p class="update-status" role="status">{{ updateStatus }}</p>
      </template>
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>
      </div>
      <footer class="pam-overlay__footer">
      <button class="mobile-more-action mobile-more-logout" type="button" :disabled="signingOut" @click="logout">
        {{ signingOut ? '正在退出…' : '退出登录' }}
      </button>
      </footer>
    </CommandDrawer>
    <CommandDrawer v-else-if="availableUpdate && !signingOut" mode="sheet" title="发现 Android 更新"
      backdrop-class="mobile-more-backdrop android-dialog-backdrop" class="android-dialog pam-overlay--sm" :busy="installingUpdate" @close="closeUpdate">
      <span class="pam-overlay__grabber" aria-hidden="true"></span>
      <div class="pam-overlay__body">
      <div class="update-details" tabindex="0" aria-label="版本说明">
        <p>安装包版本 {{ androidReleaseVersion(availableUpdate) }}</p>
        <p v-if="availableUpdate.notes" class="update-notes">{{ availableUpdate.notes }}</p>
        <p v-if="availableUpdate.sha256" class="update-status">SHA-256 <code>{{ availableUpdate.sha256.slice(0, 12) }}…</code></p>
      </div>
      <div v-if="installingUpdate" class="update-progress">
        <progress max="100" :value="updatePercentage" aria-label="安装包下载进度" />
        <p class="update-status" role="status">
          {{ updateProgress?.phase === 'installing' ? '正在打开系统安装界面' : updateProgress?.phase === 'verifying' ? '正在校验安装包' : cancelling ? '正在取消' : '正在下载' }}
          {{ downloadSize(updateProgress?.downloadedBytes ?? 0) }}
          <template v-if="updateProgress?.totalBytes"> / {{ downloadSize(updateProgress.totalBytes) }}（{{ updatePercentage }}%）</template>
        </p>
      </div>
      <p v-if="returnMessage" class="update-status" role="status">{{ returnMessage }}</p>
      <p v-if="installerOpened" class="update-status" role="status">已打开系统安装界面，请按提示完成更新。</p>
      <p v-if="updateInstallError" class="error-message" role="alert">{{ updateInstallError }}</p>
      </div>
      <div class="update-actions pam-overlay__footer pam-overlay__actions">
        <button v-if="installingUpdate" type="button" :disabled="cancelling || updateProgress?.phase === 'installing' || updateProgress?.phase === 'verifying'"
          @click="cancelDownload">取消下载</button>
        <button v-else type="button" @click="closeUpdate">{{ installerOpened ? '关闭' : '稍后再说' }}</button>
        <button v-if="updateIntegrityFailed" type="button" :disabled="checkingUpdate" @click="checkForUpdate(true)">
          {{ checkingUpdate ? '正在检查更新…' : '重新检查更新' }}
        </button>
        <a v-if="!installerOpened && availableUpdate.sha256 && availableUpdate.downloadUrl && !installingUpdate && !updateIntegrityFailed"
          :href="availableUpdate.downloadUrl">直接下载 APK</a>
        <button v-if="!installerOpened && availableUpdate.sha256 && !updateIntegrityFailed" class="update-install action-primary" type="button"
          :disabled="installingUpdate" @click="installUpdate">
          下载并安装
        </button>
      </div>
    </CommandDrawer>
  </div>
</template>

<style scoped src="./app-shell.css"></style>
