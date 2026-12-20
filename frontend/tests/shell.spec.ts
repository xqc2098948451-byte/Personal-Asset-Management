import { expect, test } from '@playwright/test'
import { icons } from '../src/components/icons'
import strategyContract from './fixtures/strategy-contract.json' with { type: 'json' }
import { assertViewport, installReads } from './read-support'

const labels = ['总览', '股票', '债券', '黄金', '现金', '计算参数', '历史报告', '系统监控']

test('desktop links keep the collapsible sidebar and mobile navigation uses the full viewport', async ({ page }) => {
  await installReads(page)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/cash')
  const sidebar = page.locator('.sidebar')
  const main = page.getByRole('main')
  const mainLeft = () => main.evaluate(element => element.getBoundingClientRect().left)

  await expect(sidebar).toHaveCSS('width', '196px')
  await expect(sidebar).toHaveCSS('background-color', 'rgb(255, 255, 255)')
  const current = sidebar.getByRole('link', { name: '现金' })
  await expect(current).toHaveAttribute('aria-current', 'page')
  await expect(current).toHaveCSS('border-top-left-radius', '10px')
  await expect(main).toHaveCSS('padding-left', '55px')
  expect(await mainLeft()).toBe(196)
  await sidebar.focus()
  await page.keyboard.press('Space')
  await expect(sidebar).toHaveAccessibleName('侧栏，按回车或空格展开')
  await expect(sidebar).toHaveCSS('width', '58px')
  expect(await mainLeft()).toBe(58)
  await page.reload()
  await expect(sidebar).toHaveCSS('width', '58px')
  await sidebar.locator('.brand').click()
  await expect(sidebar).toHaveCSS('width', '196px')
  await page.setViewportSize({ width: 901, height: 850 })
  await expect(sidebar).toHaveCSS('width', '196px')
  await page.setViewportSize({ width: 901, height: 540 })
  await expect(sidebar).toHaveCSS('width', '58px')
  await page.setViewportSize({ width: 900, height: 850 })
  await expect(sidebar).toHaveCSS('width', '58px')

  await page.setViewportSize({ width: 651, height: 850 })
  await expect(sidebar).toHaveCSS('width', '58px')
  await expect(main).toHaveCSS('padding-left', '24px')
  expect(await mainLeft()).toBe(58)
  await page.setViewportSize({ width: 320, height: 740 })
  await expect(sidebar).toBeHidden()
  expect(await mainLeft()).toBe(0)
  const mobileNav = page.getByRole('navigation', { name: '移动导航' })
  await mobileNav.getByRole('link', { name: '股票' }).click()
  await expect(page).toHaveURL(/\/equity$/)
  await mobileNav.getByRole('link', { name: '债券' }).click()
  await expect(main.getByRole('heading', { name: '风险贡献' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
})

test('login, eight business routes, keyboard navigation and explicit logout', async ({ page, baseURL }, testInfo) => {
  await installReads(page)
  let authenticated = false
  const requests: string[] = [], errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('request', request => { if (new URL(request.url()).origin !== baseURL) requests.push(request.url()) })
  await page.route('**/auth/**', async route => {
    if (route.request().resourceType() !== 'fetch') { await route.continue(); return }
    const path = new URL(route.request().url()).pathname
    let value: unknown = { code: 'NOT_FOUND' }, status = 404
    if (path === '/auth/csrf/') { value = { csrfToken: authenticated ? 'rotated' : 'initial' }; status = 200 }
    if (path === '/auth/login/') {
      expect(route.request().headers()['x-csrftoken']).toBe('initial')
      expect(route.request().postDataJSON()).toEqual({ username: 'test-owner', password: 'fixture-only-password' })
      authenticated = true; value = { authenticated: true }; status = 200
    }
    if (path === '/auth/logout/') {
      expect(route.request().headers()['x-csrftoken']).toBe('rotated')
      authenticated = false; value = { authenticated: false }; status = 200
    }
    if (path === '/auth/session/') {
      value = authenticated ? { authenticated: true } : { code: 'AUTH_REQUIRED' }; status = authenticated ? 200 : 403
    }
    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(value) })
  })
  await page.route('**/api/v1/strategies/**', route => route.fulfill({ contentType: 'application/json',
    body: JSON.stringify(new URL(route.request().url()).pathname.endsWith('/current/') ? strategyContract.current : strategyContract.history) }))
  await page.goto('/bonds')
  await page.getByLabel('账户').fill('test-owner')
  await page.getByLabel('密码', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/bonds$/)
  const nav = page.getByRole('navigation', { name: '主导航' })
  await expect(nav.locator('.nav-label')).toHaveText(labels)
  await expect(nav.getByRole('link')).toHaveCount(8)
  for (const label of labels) {
    await nav.getByRole('link', { name: label }).click()
    await expect(nav.getByRole('link', { name: label, exact: true })).toHaveAttribute('aria-current', 'page')
    if (label === '计算参数') {
      await expect(page.getByRole('heading', { level: 1, name: '计算参数' })).toHaveCSS('width', '1px')
      await expect(page.locator('[data-strategy-field="allocation.equity.lower"]')).toBeVisible()
      await expect(page.getByRole('button', { name: '配置目标', exact: true })).toHaveAttribute('aria-pressed','true')
      await expect(page.getByRole('heading', { name: '功能尚未开放' })).toHaveCount(0)
    } else await expect(page.getByRole('heading', { name: '功能尚未开放' })).toHaveCount(0)
  }
  await nav.getByRole('link', { name: '总览' }).focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/overview$/)
  await expect(nav.getByRole('link', { name: '总览' })).toHaveAttribute('aria-current', 'page')
  await page.setViewportSize({ width: 1440, height: 950 })
  await page.screenshot({ path: testInfo.outputPath('shell-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 620, height: 850 })
  await assertViewport(page, 620, 850)
  await page.screenshot({ path: testInfo.outputPath('shell-narrow.png'), fullPage: true })
  await page.getByRole('navigation', { name: '移动导航' }).getByRole('button', { name: '更多' }).click()
  await page.getByRole('dialog', { name: '更多' }).getByRole('button', { name: '退出登录' }).click()
  await expect(page).toHaveURL(/\/login\?next=\/overview$/)
  await expect(page.locator('nav')).toHaveCount(0)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  expect(requests).toEqual([]); expect(errors).toEqual([])
})

test('mobile tabs and the More sheet expose navigation and appearance', async ({ page }) => {
  await installReads(page)
  await page.setViewportSize({ width: 390, height: 780 })
  await page.goto('/overview')
  const nav = page.getByRole('navigation', { name: '移动导航' })
  const hero = page.locator('.overview-net [data-metric-value]').first()
  await expect(hero).toHaveCSS('font-size', '22px')
  await expect(hero).toHaveCSS('font-weight', '700')
  const secondary = page.locator('.balance-foot [data-metric-value]').first()
  await expect(secondary).toBeVisible()
  expect(await secondary.evaluate(el => parseFloat(getComputedStyle(el).fontSize))).toBeCloseTo(13, 0)
  const more = nav.getByRole('button', { name: '更多' })
  await expect(nav.getByRole('link', { name: '总览' })).toHaveAttribute('aria-current', 'page')
  await expect(nav.getByRole('link')).toHaveText(['总览', '股票', '债券', '黄金'])
  await more.click()
  const sheet = page.getByRole('dialog', { name: '更多' })
  const close = sheet.getByRole('button', { name: '关闭' })
  await expect(close).toHaveText('关闭')
  await expect(close).toBeFocused()
  const size = await close.boundingBox()
  expect(Math.min(size!.width, size!.height)).toBeGreaterThanOrEqual(44)
  await close.click()
  await expect(more).toBeFocused()
  await more.click()
  await expect(close).toBeFocused()
  await expect(sheet.getByRole('link', { name: '计算参数' })).toBeVisible()
  await expect(sheet.getByRole('link', { name: '历史报告' })).toBeVisible()
  await expect(sheet.getByRole('button', { name: '退出登录' })).toBeVisible()
  await expect(sheet).toHaveClass(/\bbottom-sheet\b/)
  await expect(sheet.getByText('外观', { exact: true })).toBeVisible()
  await expect(sheet.getByRole('group', { name: '选择季节' })).toHaveCount(0)
  const appearance = sheet.getByRole('button', { name: '深色模式' })
  await expect(appearance.locator('svg path')).toHaveAttribute('d', icons.sun)
  await appearance.click()
  await expect(appearance.locator('svg path')).toHaveAttribute('d', icons.moon)
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.locator('[aria-hidden="true"].ambient-backdrop')).toHaveCSS('background-color', 'rgb(8, 9, 12)')
  await page.keyboard.press('Escape')
  await expect(sheet).toHaveCount(0)
  await expect(more).toBeFocused()
  await more.click()
  await sheet.getByRole('link', { name: '现金' }).click()
  await expect(page).toHaveURL(/\/cash$/)
  await expect(sheet).toHaveCount(0)
  await page.setViewportSize({ width: 651, height: 780 })
  await expect(nav).toBeHidden()
  await expect(page.getByRole('navigation', { name: '主导航' })).toBeVisible()
})

test('login switches from a desktop split to a mobile card and shows the APK entry only on desktop', async ({ page }) => {
  await page.route('**/auth/session/', route => route.fulfill({ status: 403, contentType: 'application/json', body: '{"code":"AUTH_REQUIRED"}' }))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/login')
  const panel = page.locator('.login-visual')
  const form = page.getByRole('region', { name: '个人资产管理' })
  await expect(panel).toBeVisible()
  await expect(panel).toHaveCSS('background-color', 'rgb(232, 235, 246)')
  for (const width of [768, 390, 320, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await expect(form).toHaveCSS('border-top-left-radius', '14px')
  await expect(page.locator('[aria-hidden="true"].ambient-backdrop')).toHaveCSS('background-color', 'rgb(245, 247, 250)')

  await form.getByText('下载 Android 应用', { exact: true }).click()
  await expect(form.getByRole('img', { name: 'Android 安装包下载二维码' })).toBeVisible()
  await expect(form.getByRole('link', { name: '直接下载 APK' })).toHaveAttribute('href', /\/downloads\/pam-android-latest\.apk$/)
  await page.setViewportSize({ width: 320, height: 740 })
  await expect(panel).toBeHidden()
  const hero = page.locator('.login-mobile-hero .ledger-mark')
  await expect(hero).toBeVisible()
  await expect(hero.locator('path').first()).toHaveCSS('fill', 'rgb(29, 78, 216)')
  const toggle = page.getByRole('button', { name: '深色模式' })
  const symbol = toggle.locator('[aria-hidden="true"]')
  const mask = () => symbol.evaluate(el => decodeURIComponent(getComputedStyle(el).maskImage))
  expect(await mask()).toContain(icons.sun)
  await expect(toggle).toHaveCSS('color', 'rgb(9, 13, 22)')
  await toggle.click()
  expect(await mask()).toContain(icons.moon)
  await expect(page.locator('.login-mobile-hero')).toHaveCSS('background-color', 'rgb(15, 22, 36)')
  await expect(hero.locator('path').first()).toHaveCSS('fill', 'rgb(125, 211, 252)')
  await toggle.click()
  const mobileForm = page.getByRole('region', { name: '欢迎登录' })
  await expect(mobileForm.getByLabel('账户')).toBeVisible()
  await expect(mobileForm.getByRole('button', { name: '登录', exact: true })).toBeVisible()
  await expect(mobileForm.getByText('下载 Android 应用', { exact: true })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
})

test('failed login and CSRF errors retain username, clear password and never show the shell', async ({ page }) => {
  await page.route('**/auth/session/', route => route.fulfill({ status: 403, contentType: 'application/json', body: '{"code":"AUTH_REQUIRED"}' }))
  await page.route('**/auth/csrf/', route => route.fulfill({ contentType: 'application/json', body: '{"csrfToken":"initial"}' }))
  let loginCalls = 0
  await page.route('**/auth/login/', route => {
    loginCalls += 1
    return route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ code: loginCalls === 1 ? 'INVALID_CREDENTIALS' : 'CSRF_FAILED' }) })
  })
  await page.goto('/')
  await page.getByLabel('账户').fill('test-owner')
  await page.getByLabel('密码', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('账户或密码不正确。')
  await expect(page.getByLabel('账户')).toHaveValue('test-owner')
  const password = page.getByLabel('密码', { exact: true })
  await expect(password).toHaveValue('')
  await expect(password).toBeFocused()
  await page.getByRole('button', { name: '显示密码' }).click()
  await expect(password).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: '隐藏密码' }).click()
  await expect(password).toHaveAttribute('type', 'password')
  await page.getByLabel('密码', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('登录验证已失效，请重新提交。')
  expect(loginCalls).toBe(2)
  await expect(page.locator('nav')).toHaveCount(0)
})

test('restricted sidebar storage, blank-area or keyboard toggle and privacy shortcut', async ({ page }) => {
  await installReads(page)
  await page.addInitScript(() => {
    for (const method of ['getItem', 'setItem'] as const) {
      const original = Storage.prototype[method]
      Storage.prototype[method] = function (this: Storage, key: string, ...args: string[]) {
        if (key === 'pam-sidebar-collapsed') throw new DOMException('blocked', 'SecurityError')
        return Reflect.apply(original, this, [key, ...args])
      }
    }
  })
  await page.goto('/cash')
  await expect(page.locator('.sidebar-toggle')).toHaveCount(0)
  const shell = page.locator('.app-shell')
  const sidebar = page.locator('aside.sidebar')
  await expect(shell).not.toHaveClass(/\bsidebar-collapsed\b/)
  await sidebar.click({ position: { x: 24, y: 360 } })
  await expect(shell).toHaveClass(/\bsidebar-collapsed\b/)
  await sidebar.focus()
  await sidebar.press('Space')
  await expect(shell).not.toHaveClass(/\bsidebar-collapsed\b/)
  await page.keyboard.press('Shift+P')
  await expect(page.locator('html')).toHaveAttribute('data-pam-privacy', 'on')
  await page.keyboard.press('Shift+P')
  await expect(page.locator('html')).toHaveAttribute('data-pam-privacy', 'off')
  await page.keyboard.press('Control+Shift+P')
  await expect(page.locator('html')).toHaveAttribute('data-pam-privacy', 'on')
  await page.getByRole('tab', { name: '偿债覆盖' }).click()
  await expect(page.locator('.liability-panel')).toContainText('未偿本金 ****')
  await expect(page.locator('.liability-panel :is(.payment-table, input)')).toHaveCount(0)
  await page.keyboard.press('Meta+Shift+P')
  await expect(page.locator('html')).toHaveAttribute('data-pam-privacy', 'off')
})

test('mobile pins reject invalid paths, swap, persist and reset', async ({ page }) => {
  await installReads(page)
  await page.setViewportSize({ width: 390, height: 680 })
  await page.goto('/overview')
  const nav = page.getByRole('navigation', { name: '移动导航' })
  const links = nav.getByRole('link')
  const defaults = ['总览', '股票', '债券', '黄金']
  for (const raw of ['{', '["/cash","/cash","/gold","/bonds"]', '["/admin/accounts","/cash","/gold","/bonds"]']) {
    await page.evaluate(value => localStorage.setItem('pam-mobile-tabs', value), raw)
    await page.reload()
    await expect(links).toHaveText(defaults)
  }
  const openEditor = async () => {
    await nav.getByRole('button', { name: '更多' }).click()
    await page.getByText('自定义底部导航（4 项）').click()
  }
  await openEditor()
  await page.getByLabel('第 1 项', { exact: true }).selectOption('/cash')
  await page.getByRole('button', { name: '下移现金' }).click()
  await expect(links).toHaveText(['股票', '现金', '债券', '黄金'])
  await page.keyboard.press('Escape')
  await expect(nav.locator('.more-dot')).toBeVisible()
  await page.reload()
  await expect(links).toHaveText(['股票', '现金', '债券', '黄金'])
  await openEditor()
  await page.getByRole('button', { name: '恢复默认' }).click()
  await page.reload()
  await expect(links).toHaveText(defaults)
})
