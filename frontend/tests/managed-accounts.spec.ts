import { expect, test } from '@playwright/test'
import { wire } from './fixtures/read'
import { assertViewport, installReads, fullPageOptions } from './read-support'

const accountPath = '/api/v1/admin/accounts/'
const firstToken = 'f'.repeat(43)
const secondToken = 's'.repeat(43)
const expiresAt = '2026-11-26T01:00:00Z'
const emptyCounts = { total: 0, ACTIVE: 0, PENDING: 0, DISABLED: 0 }
const accountFields = { note: '', has_asset_data: false, created_at: null, activated_at: null,
  last_login_at: null, invite_expires_at: null, reset_expires_at: null }

test('an account administrator lands in account management and issues, reissues and disables accounts', async ({ page, baseURL }) => {
  await installReads(page)
  let authenticated = false
  const assetRequests: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path.startsWith('/api/v1/') && !path.startsWith(accountPath)) assetRequests.push(path)
  })
  await page.route('**/auth/session/', route => route.fulfill(authenticated
    ? { json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }
    : { status: 403, json: { code: 'AUTH_REQUIRED' } }))
  await page.route('**/auth/login/', route => {
    authenticated = true
    return route.fulfill({ json: { authenticated: true } })
  })
  const account = { ...accountFields, id: 15, username: '5550100', status: 'PENDING', note: '家庭投资' }
  const pagedAccount = { ...accountFields, id: 13, username: 'separate-account', status: 'PENDING' }
  let issued = false
  let reissues = 0
  await page.route('**/api/v1/admin/accounts/**', async route => {
    const request = route.request()
    const url = new URL(request.url())
    expect(request.headers()['x-pam-account-id']).toBe('3')
    if (request.method() === 'GET') {
      const olderAccount = { ...accountFields, id: 1, username: 'sample-user', status: 'ACTIVE' }
      const counts = { total: issued ? 3 : 2, ACTIVE: 1, PENDING: issued ? 2 : 1, DISABLED: 0 }
      const earlierPage = { accounts: [olderAccount], next_after: 1, counts }
      const nextPage = { accounts: issued ? [pagedAccount, account] : [pagedAccount], next_after: null, counts }
      return route.fulfill({ json: url.searchParams.get('after') === '1' ? nextPage : earlierPage })
    }
    expect(request.headers()['x-csrftoken']).toBe('synthetic-read-tests')
    if (url.pathname === accountPath) {
      expect(request.postDataJSON()).toEqual({ username: account.username, note: account.note })
      issued = true
      return route.fulfill({ status: 201, json: { account, token: firstToken, expires_at: expiresAt } })
    }
    if (url.pathname === `${accountPath}15/reissue/`) {
      reissues++
      return route.fulfill({ json: { account, token: secondToken, expires_at: expiresAt } })
    }
    expect(url.pathname).toBe(`${accountPath}15/disable/`)
    return route.fulfill({ json: { account: { ...account, status: 'DISABLED' } } })
  })

  await page.goto('/bonds')
  await page.getByLabel('账户').fill('fixture-admin')
  await page.getByLabel('密码', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/accounts$/)
  await expect(page.getByRole('navigation').getByRole('link', { name: '债券' })).toHaveCount(0)
  await expect(page.getByRole('row', { name: /sample-user.*已激活/ })).toBeVisible()
  await expect(page.getByRole('button', { name: /^总数/ })).toHaveText('总数2')
  await page.getByRole('button', { name: '开通账号', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('账号', { exact: true })).toHaveAttribute('placeholder', '例如：alice_01（英文字母或数字开头）')
  await dialog.getByLabel('账号', { exact: true }).fill(account.username)
  await dialog.getByLabel('备注（可选）').fill(account.note)
  await dialog.getByRole('button', { name: '签发激活链接' }).click()
  const link = dialog.getByLabel('激活链接', { exact: true })
  await expect(link).toHaveValue(`${baseURL}/activate#token=${firstToken}`)
  await page.mouse.click(1, 1)
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: '完成', exact: true }).click()
  await expect(link).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^总数/ })).toHaveText('总数3')
  await expect(page.getByRole('button', { name: /^待激活/ })).toHaveText('待激活2')
  await page.getByRole('button', { name: '载入更多' }).click()
  const row = page.getByRole('row', { name: /5550100/ })
  await expect(row).toHaveCount(1)
  await row.getByRole('button', { name: `管理 ${account.username}` }).click()
  await dialog.getByRole('button', { name: '重新签发激活链接', exact: true }).click()
  await expect(dialog).toContainText('原激活链接立即失效')
  await expect(dialog.getByRole('button', { name: '返回', exact: true })).toBeFocused()
  expect(reissues).toBe(0)
  await dialog.getByRole('button', { name: '确认签发' }).click()
  await expect(link).toHaveValue(`${baseURL}/activate#token=${secondToken}`)
  await expect(link).toBeFocused()
  await page.mouse.click(1, 1)
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: '完成', exact: true }).click()
  await row.getByRole('button', { name: `管理 ${account.username}` }).click()
  await dialog.getByRole('button', { name: '停用账号', exact: true }).click()
  await expect(dialog).toContainText('现有会话失效')
  await dialog.getByRole('button', { name: '确认停用' }).click()
  await expect(row).toContainText('已停用')
  await expect(page.getByRole('button', { name: /^总数/ })).toHaveText('总数3')
  await expect(page.getByRole('button', { name: /^待激活/ })).toHaveText('待激活1')
  await expect(page.getByRole('button', { name: /^已停用/ })).toHaveText('已停用1')
  await expect(row.getByRole('button', { name: `管理 ${account.username}` })).toBeVisible()
  await expect(link).toHaveCount(0)
  await expect(page.getByLabel('搜索账号或备注')).toBeFocused()
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  expect(assetRequests).toEqual([])
})

test('account search and status apply before pagination and fit on a narrow display', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 })
  await installReads(page)
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }))
  const queries: Record<string, string>[] = []
  await page.route('**/api/v1/admin/accounts/**', route => {
    const params = Object.fromEntries(new URL(route.request().url()).searchParams)
    queries.push(params)
    if (params.q === '读取失败') return route.fulfill({ status: 503, json: { code: 'UNAVAILABLE' } })
    const accounts = params.q === '团队' ? [{ ...accountFields, id: params.after ? 98 : 75, note: '团队',
      username: params.after ? 'team-two' : 'team-one', status: 'PENDING' }]
      : params.q ? [] : [{ ...accountFields, id: 15, username: '13800138000', status: 'ACTIVE' }]
    return route.fulfill({ json: { accounts, next_after: params.q === '团队' && !params.after ? 75 : null,
      counts: { total: 3, ACTIVE: 1, PENDING: 2, DISABLED: 0 } } })
  })
  await page.goto('/admin/accounts')
  await expect(page.locator('.account-table')).toBeVisible()
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: test.info().outputPath(`accounts-${width}.png`), ...fullPageOptions })
  }
  await assertViewport(page, 320, 740)
  const phone = page.getByRole('rowheader', { name: '13800138000' })
  await expect(phone.getByText('13800138000')).toHaveCSS('white-space', 'nowrap')
  await expect(page.getByRole('button', { name: '管理 13800138000' })).toBeInViewport()
  await page.getByLabel('搜索账号或备注').fill('团队')
  await page.getByLabel('账号状态').selectOption('PENDING')
  await expect(page.getByRole('row', { name: /team-one.*待激活/ })).toBeVisible()
  await expect(phone).toHaveCount(0)
  await page.getByRole('button', { name: '载入更多' }).click()
  await expect(page.getByRole('row', { name: /team-two.*待激活/ })).toBeVisible()
  expect(queries).toEqual([{}, { q: '团队', status: 'PENDING' }, { q: '团队', status: 'PENDING', after: '75' }])
  await assertViewport(page, 375, 740)
  await page.getByRole('button', { name: '管理 team-two' }).click()
  const dialog = page.getByRole('dialog', { name: '管理账号 · team-two' })
  await expect(dialog.getByRole('button', { name: '停用账号' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('button', { name: '管理 team-two' })).toBeFocused()
  const search = page.getByLabel('搜索账号或备注')
  await search.fill('读取失败')
  await search.press('Enter')
  await expect(page.getByRole('alert')).toContainText('上次结果 · 可能与当前筛选不符')
  await expect(page.getByRole('row', { name: /team-two.*待激活/ })).toBeVisible()
  await search.fill('没有结果')
  await search.press('Enter')
  await expect(page.getByRole('status')).toContainText('没有匹配的账号')
  await expect(page.locator('.stale-list')).toHaveCount(0)
  await page.getByRole('button', { name: '重置筛选', exact: true }).click()
  await expect(phone).toBeVisible()
  await expect(search).toBeFocused()
})

test('an investor opening admin accounts returns to the investor workspace', async ({ page }) => {
  await installReads(page)
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'INVESTOR', account_id: 15 } }))
  const adminRequests: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path.startsWith(accountPath) || path === '/api/v1/system/health/' || path === '/api/v1/system/settings/') {
      adminRequests.push(path)
    }
  })
  await page.goto('/admin/accounts')
  await expect(page).toHaveURL(/\/overview$/)
  const nav = page.getByRole('navigation', { name: '主导航' })
  await expect(nav.getByRole('link', { name: '账号管理' })).toHaveCount(0)
  await expect(nav.getByRole('link', { name: '系统监控' })).toHaveCount(0)
  await page.goto('/admin/system')
  await expect(page).toHaveURL(/\/overview$/)
  expect(adminRequests).toEqual([])
})

test('account tiles apply status filters and show pending invitation expiry', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 })
  await installReads(page)
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }))
  const rows = [
    { ...accountFields, id: 15, username: 'expired-invite', status: 'PENDING', created_at: '2000-01-01T01:00:00+00:00',
      activated_at: null, last_login_at: null, invite_expires_at: '2000-01-02T01:00:00+00:00' },
    { ...accountFields, id: 16, username: 'current-invite', status: 'PENDING', invite_expires_at: '2099-01-02T01:00:00Z' },
    { ...accountFields, id: 17, username: 'activated-account', status: 'ACTIVE', last_login_at: '2026-11-25T00:30:00.123456Z' },
  ]
  const queries: string[] = []
  await page.route('**/api/v1/admin/accounts/**', route => {
    const status = new URL(route.request().url()).searchParams.get('status') ?? ''
    queries.push(status)
    return route.fulfill({ json: { accounts: rows.filter(row => !status || row.status === status), next_after: null,
      counts: { total: 3, ACTIVE: 1, PENDING: 2, DISABLED: 0 } } })
  })
  await page.goto('/admin/accounts')
  const expired = page.getByRole('row', { name: /expired-invite/ })
  await expect(expired).toContainText('链接已过期')
  await expect(expired).toContainText('2000-01-01 09:00')
  await expect(page.getByRole('row', { name: /current-invite/ })).toContainText('链接到期')
  await expect(page.getByRole('row', { name: /activated-account/ })).toContainText('2026-11-25 08:30')
  await page.getByRole('button', { name: /^待激活/ }).click()
  await expect(page.getByLabel('账号状态')).toHaveValue('PENDING')
  await expect(page.getByRole('row', { name: /activated-account/ })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^待激活/ })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: /^总数/ })).toHaveText('总数3')
  await expect(page.getByRole('button', { name: /^已激活/ })).toHaveText('已激活1')
  await page.getByRole('button', { name: /^总数/ }).click()
  await expect(page.getByLabel('账号状态')).toHaveValue('')
  await expect(page.getByRole('row', { name: /activated-account/ })).toBeVisible()
  expect(queries).toEqual(['', 'PENDING', ''])
  await assertViewport(page, 375, 740)
})

test('admin headings remain accessible with visually hidden banners', async ({ page }) => {
  await installReads(page)
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }))

  await page.goto('/admin/accounts')
  const accountsHeading = page.getByRole('heading', { name: '账号管理', exact: true })
  await expect(accountsHeading).toBeVisible()
  await expect(accountsHeading).toHaveCSS('clip-path', 'inset(50%)')

  await page.getByRole('navigation').getByRole('link', { name: '系统监控' }).click()
  const monitorHeading = page.getByRole('heading', { name: '系统监控', exact: true })
  await expect(monitorHeading).toBeVisible()
  await expect(monitorHeading).toHaveCSS('clip-path', 'inset(50%)')
})

test('an account administrator opens global monitoring and retries an unavailable health read', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-11-25T01:00:10Z'))
  await installReads(page)
  const requests: string[] = []
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }))
  await page.route('**/api/v1/admin/accounts/', route => route.fulfill({ json: { accounts: [], next_after: null, counts: emptyCounts } }))
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path.startsWith('/api/v1/') && path !== accountPath) requests.push(path)
  })
  await page.route('**/api/v1/system/settings/', route => {
    expect(route.request().headers()['x-pam-account-id']).toBe('3')
    const { data_versions, software_release } = wire.assets.settings.data
    return route.fulfill({ json: { schema_version: 'system-read-v1', data: {
      data_versions: { ...data_versions, system_data_generation: 36, market_data_generation: 43, job_config_versions: [
        { job_key: 'fund-nav-refresh', version: 7 },
      ] },
      software_release: { ...software_release, release_ref: 'be23a921' },
    } } })
  })
  let attempts = 0
  await page.route('**/api/v1/system/health/', route => {
    expect(route.request().headers()['x-pam-account-id']).toBe('3')
    attempts++
    if (attempts === 1) return route.fulfill({ status: 503, json: { code: 'SYSTEM_HEALTH_UNAVAILABLE' } })
    return route.fulfill({ json: { schema_version: 'system-read-v1', data: {
      database: { ...wire.assets.health.data.database, status: 'HEALTHY', reason: null },
      formal_runtime: {
        status: 'HEALTHY', reason: null, sampled_at: '2026-11-25T01:00:10Z', https_reachable: true,
        tls_not_after: '2027-01-01T00:00:00Z', memory_available_bytes: 2147483648,
        memory_total_bytes: 4294967296, disk_free_bytes: 21474836480, disk_total_bytes: 64424509440,
        storage_guard: null, stop_requested: null, units: { 'pam-formal-web.service': 'active' },
      },
      formal_backup: {
        initial: { status: 'VERIFIED', captured_at: '2026-11-25T00:41:00Z', restored_at: '2026-11-25T00:43:00Z',
          restored_tables: 139, database_guards: 691 },
        daily: { status: 'PENDING', checked_at: null }, restore: { status: 'PENDING', checked_at: null },
        independent: { status: 'PENDING', checked_at: null },
      },
      formal_business: { accounts: 4, assessed: 3, bond_duration: 1, bond_ytm: 0,
        purchase_execution: 2, snapshot_period: '2026-10', snapshot_due: false, snapshot_missing: null },
      scheduler: { status: 'DEGRADED', reason: 'LEASE_EXPIRED', generation: 4, heartbeat_at: null,
        observed_at: null, heartbeat_deadline_seconds: 15, lease_expires_at: null },
      collectors: { jobs: [{ job_id: 'fixture-fx-job', job_key: 'fx-rate-refresh', enabled: true,
        status: 'SUCCEEDED', reason: null, last_attempt_at: '2026-11-24T01:30:00Z', last_success_at: '2026-11-24T01:30:00Z',
        scheduled_slot: '2026-11-24T01:30:00Z', last_success_data_date: '2026-11-24', last_outcome: 'SUCCEEDED',
        error_category: null, schema_validation_status: 'NOT_APPLICABLE' }, { job_id: 'fixture-market-job', job_key: 'fund-nav-refresh', enabled: true,
        status: 'FAILED', reason: null, last_attempt_at: '2026-11-25T01:00:00Z', last_success_at: null,
        scheduled_slot: null, last_success_data_date: null, last_outcome: 'FAILED', error_category: 'SOURCE_CAPTURE_FAILED',
        schema_validation_status: 'NOT_APPLICABLE' }, { job_id: 'fixture-account-job', job_key: 'formal-account-refresh', enabled: true,
        status: 'SUCCEEDED', reason: null, last_attempt_at: '2026-11-25T01:00:10Z', last_success_at: '2026-11-25T01:00:10Z',
        scheduled_slot: '2026-11-25T01:00:00Z', last_success_data_date: null, last_outcome: 'SUCCEEDED', error_category: null,
        schema_validation_status: 'NOT_APPLICABLE' }] },
    } } })
  })

  await page.goto('/admin/accounts')
  await page.getByRole('navigation').getByRole('link', { name: '系统监控' }).click()
  await expect(page).toHaveURL(/\/admin\/system$/)
  await expect(page.getByRole('heading', { name: '系统监控', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '运行概况与需处理事项' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '运行配置' })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '后台任务' })).toHaveCount(0)
  const failure = page.getByRole('alert')
  await expect(failure).toContainText('SYSTEM_HEALTH_UNAVAILABLE')
  await failure.getByRole('button', { name: '重试读取' }).click()
  await expect(failure).toHaveCount(0)
  await expect(page.locator('.monitor-readings').getByText('数据库', { exact: true })).toBeVisible()
  await expect(page.getByText('调度与租约', { exact: true })).toBeVisible()
  const readings = page.locator('.monitor-readings')
  const themeToggle = page.getByRole('button', { name: '深色模式' })
  for (const theme of ['light', 'dark']) {
    if (theme === 'dark') await themeToggle.click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    await expect(readings.getByText('数据库', { exact: true })).toHaveCSS('color', theme === 'light' ? 'rgb(89, 103, 123)' : 'rgb(144, 160, 186)')
    await expect(readings.getByRole('button', { name: '复查', exact: true })).toHaveCSS('color', theme === 'light' ? 'rgb(29, 78, 216)' : 'rgb(125, 211, 252)')
    await expect(readings.locator('.issue-alert strong')).toHaveCSS('color', theme === 'light' ? 'rgb(180, 106, 20)' : 'rgb(251, 191, 36)')
  }
  await themeToggle.click()
  await page.getByRole('button', { name: /需处理事项/ }).click()
  const issues = page.getByRole('dialog', { name: '当前运行问题' })
  await expect(issues).toBeVisible()
  await expect(issues).toContainText('调度与租约需核对')
  await expect(issues).toContainText('债券久期待核对')
  await expect(issues).toContainText('来源采集失败')
  await issues.getByRole('button', { name: '关闭异常详情' }).click()
  const collection = page.getByRole('region', { name: '采集任务' })
  const job = collection.getByRole('row', { name: /基金净值刷新/ })
  await expect(job).toContainText('异常')
  await expect(collection.getByRole('row', { name: /标普500基金净值/ })).toContainText('待接入')
  await expect(collection.getByRole('row', { name: /账号估值与展示更新/ })).toContainText('最近成功 09:00:10')
  await expect(collection.getByRole('row', { name: /纳指100基金净值/ })).toContainText('待接入')
  await expect(collection.getByRole('row', { name: /标普500基金净值/ })).toContainText('基金管理人 · 证监会基金披露')
  const fx = collection.getByRole('row', { name: /美元\/人民币中间价/ })
  await expect(fx).toHaveCount(1)
  await expect(fx).toContainText('中国货币网（CFETS）')
  await expect(fx).toContainText('成功')
  await collection.getByRole('combobox', { name: '频率' }).selectOption('WEEKDAY_DAILY')
  await expect(fx).toBeVisible()
  await collection.getByRole('combobox', { name: '频率' }).selectOption('')
  await collection.getByRole('button', { name: '成功', exact: true }).click()
  await expect(job).toHaveCount(0)
  await collection.getByRole('button', { name: '重置筛选' }).click()
  await expect(job).toBeVisible()
  await expect(collection.getByRole('searchbox', { name: '搜索任务或来源' })).toBeVisible()
  await job.getByRole('button', { name: '查看基金净值刷新详情' }).click()
  const jobDetails = page.getByRole('dialog', { name: '基金净值刷新' })
  await expect(jobDetails).toContainText('来源采集失败')
  await expect(jobDetails).toContainText('配置版本v7')
  await jobDetails.getByRole('button', { name: '关闭任务详情' }).click()
  const backup = page.getByRole('region', { name: '数据备份' })
  await expect(backup).toContainText('本机备份')
  await expect(backup).toContainText('待核实')
  await expect(backup).toContainText('本机恢复验证')
  await expect(backup).not.toContainText('独立副本')
  await expect(backup).toContainText('139 张表和 691 项守卫')
  await expect(backup).toContainText('上线前基线核验')
  await expect(readings.getByTitle('第 4 代')).toHaveText('需核对')
  await expect(page.getByRole('heading', { name: '核心服务与主机水位' })).toBeVisible()
  await expect(page.getByRole('region', { name: '核心服务与主机水位' })).toContainText('剩余 36 天 22 小时')
  await expect(page.getByRole('region', { name: '运行、存储与发布' })).toContainText('be23a921')
  await expect(page.getByRole('progressbar', { name: '内存使用率' })).toHaveAttribute('value', '50')
  await expect(page.getByRole('progressbar', { name: '磁盘使用率' })).toHaveAttribute('value', '66.7')
  await expect(page.getByRole('heading', { name: '独立巡检', exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: '独立巡检' })).toContainText('20 GiB / 60 GiB')
  await expect(page.getByRole('region', { name: '业务与安全汇总' })).toContainText('3 / 4 个启用账户')
  expect(requests.sort()).toEqual(['/api/v1/system/health/', '/api/v1/system/health/', '/api/v1/system/monitor/timeline/', '/api/v1/system/settings/'])
  await assertViewport(page, 390)
  await page.getByRole('group', { name: '监控分区' }).getByRole('button', { name: '任务' }).click()
  await assertViewport(page, 320)
  const taskDetail = fx.getByRole('button', { name: '查看美元/人民币中间价详情' })
  await expect(fx).toHaveCSS('display', 'grid')
  await expect(fx.getByText('成功', { exact: true })).toHaveCSS('white-space', 'nowrap')
  await taskDetail.scrollIntoViewIfNeeded()
  await expect(taskDetail).toBeInViewport({ ratio: 1 })
  await fx.screenshot({ path: test.info().outputPath('mobile-collection-320.png'), animations: 'disabled' })
  await taskDetail.click()
  const fxDetails = page.getByRole('dialog', { name: '美元/人民币中间价' })
  await expect(fxDetails).toContainText('工作日 09:30（10:00 条件重试） · 北京时间')
  await expect(fxDetails.locator('.task-facts')).toContainText('最近计划轮次2026-11-24 09:30:00')
  await expect(fxDetails).not.toContainText('工作日晚间净值安排')
  await page.keyboard.press('Escape')
  await expect(fxDetails).toHaveCount(0)
  await expect(taskDetail).toBeFocused()
})

test('formal monitoring displays reported collection evidence and labels the previous view after a failed refresh', async ({ page }) => {
  await installReads(page)
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }))
  const health = wire.assets.health.data
  const checkedAt = '2026-11-25T10:02:00Z'
  const runId = '00000000-0000-4000-8000-000000000019'
  await page.route('**/system/monitor/runs/?*', route => route.fulfill({ json: {
    schema_version: 'system-monitor-v1', data: { runs: [], next_cursor: null },
  } }))
  const failedNoticeSlot = '2026-11-25T10:20:00Z'
  const failedNoticeCheck = '2026-11-25T10:21:00Z'
  let readMode: 'current' | 'failed' | 'pending' = 'current'
  let finishRetry!: () => void
  const heldRetry = new Promise<void>(resolve => { finishRetry = resolve })
  await page.route(/\/api\/v1\/system\/health\/(?:\?refresh=1)?$/, async route => {
    if (readMode === 'failed') return route.fulfill({ status: 503, json: { code: 'SYSTEM_HEALTH_UNAVAILABLE' } })
    if (readMode === 'pending') await heldRetry
    return route.fulfill({ json: { schema_version: 'system-read-v1', data: {
      database: health.database, scheduler: health.scheduler,
      market_refresh: { status: 'HEALTHY', reason: null, last_success_data_date: '2026-11-25' },
      collectors: { sources: Array.from({ length: 810 }, (_, index) => ({
        identifier: 'eid-purchase-monitor-document-' + index, collection_source_id: 'SOURCE04',
        status: 'FAILED', enabled: true, last_attempt_at: failedNoticeCheck, error_category: 'SOURCE_FAILED',
        last_outcome: 'FAILED', evidence_scope: 'SOURCE_IDENTIFIER',
      })), jobs: ['fund-nav-NASDAQ100', 'fund-nav-refresh',
        'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh'].map((jobKey, index) => {
        const failed = jobKey === 'purchase-constraint-nasdaq100-refresh'
        return {
          ...(failed ? { run_id: runId, config_version: 19 } : {}),
          job_id: `fixture-overlap-${index}`, job_key: jobKey, enabled: true,
          status: failed ? 'FAILED' : 'SUCCEEDED', reason: null, last_attempt_at: failed ? failedNoticeCheck : checkedAt,
          last_success_at: checkedAt, scheduled_slot: failed ? '2026-11-25T10:20:00+00:00' : null,
          last_success_data_date: null, last_outcome: failed ? 'FAILED' : 'SUCCEEDED',
          error_category: failed ? 'SOURCE_FAILED' : null, schema_validation_status: 'NOT_APPLICABLE',
        }
      }), lanes: [
      { lane: 'fund-nav-SP500', name: '标普500基金净值', frequency: 'DAILY',
        groups: ['SP500'], status: 'CHANGED', scheduled_slot: '2026-11-25T10:00:00Z', next_slot: null,
        checked_at: checkedAt, business_date: '2026-11-25', reason: null },
      { lane: 'fund-nav-NASDAQ100', name: '纳指100基金净值', frequency: 'DAILY',
        groups: ['NASDAQ100'], status: 'UNCHANGED', scheduled_slot: '2026-11-25T10:00:00Z', next_slot: null,
        checked_at: checkedAt, business_date: '2026-11-24', reason: null,
        today: { date: '2026-11-25', evaluated_at: checkedAt, phase: 'AFTER', status: 'OVERDUE',
          window_start: '2026-11-25T10:00:00Z', window_end: '2026-11-25T10:01:00Z', next_start: null,
          continuing: false, reason: 'TODAY_WINDOW_MISSED' } },
      { lane: 'fund-announcements-SP500', name: '标普500申购公告', frequency: 'DAILY', groups: ['SP500'],
        status: 'UNCHANGED', scheduled_slot: '2026-11-25T11:20:00Z', next_slot: null, checked_at: '2026-11-25T11:21:00Z',
        business_date: '2026-11-24', reason: null, round_checked: 9, round_expected: 9, succeeded_count: 9, failed_count: 0 },
      { lane: 'fund-announcements-NASDAQ100', name: '纳指100申购公告', frequency: 'DAILY', groups: ['NASDAQ100'],
        status: 'PARTIAL', scheduled_slot: failedNoticeSlot, next_slot: '2026-11-25T12:20:00Z',
        checked_at: failedNoticeCheck, business_date: '2026-11-25', reason: 'EID_NOTICE_SOURCE_BACKOFF',
        round_checked: 15, round_expected: 15, succeeded_count: 14, failed_count: 1,
        failed_items: [{ code: '018044', reason: 'EID_NOTICE_SOURCE_BACKOFF' }],
        today: { date: '2026-11-25', evaluated_at: failedNoticeCheck, phase: 'BETWEEN', status: 'FAILED',
          window_start: failedNoticeSlot, window_end: '2026-11-25T10:35:00Z', next_start: '2026-11-25T12:20:00Z',
          continuing: false, reason: 'SOURCE_FAILED' } },
      ] },
    } } })
  })

  await page.route('**/api/v1/system/monitor/timeline/?*', route => {
    const start = '2026-12-01T00:00:00Z'
    const buckets = Array.from({ length: 288 }, (_, i) => ({
      at: new Date(Date.parse(start) + i * 300000).toISOString(), n: 1, small_sample: true,
      failed: 0, skipped: 0, retries: 0, coalesced_slots: 0, p50_ms: 36 + i % 17, p95_ms: 36 + i % 17,
      succeeded: 1,
    }))
    return route.fulfill({ json: { schema_version: 'system-monitor-v1', data: {
      start, end: '2026-12-02T00:00:00Z', window: '24h', entity_type: 'all', entity_id: null,
      bucket_seconds: 300, buckets, truncated: false, annotations: [], segments: [],
      runtime: buckets.map(({ at }, i) => ({ at, status: 'HEALTHY', memory_usage_pct: String(55 + i % 9), disk_usage_pct: '41' })),
      backup_events: [],
    } } })
  })
  await page.goto('/admin/system')
  await expect(page.locator('.timeline .host svg').first()).toBeVisible()
  const tasks = page.getByRole('region', { name: '采集任务' })
  const row = tasks.getByRole('row', { name: /标普500基金净值/ })
  await expect(row).not.toContainText('待接入')
  await expect(row).toContainText('基金管理人')
  await expect(row).toContainText('已发布')
  await expect(tasks.getByRole('row', { name: /纳指100基金净值/ })).toContainText('异常')
  const spNotice = tasks.getByRole('row', { name: /标普500申购公告/ })
  const ndNotice = tasks.getByRole('row', { name: /纳指100申购公告/ })
  await expect(spNotice).toContainText(/19:20.*全部成功/)
  await expect(ndNotice).toContainText(/18:20.*部分成功/)
  await expect(spNotice.locator('.micro')).toHaveCount(0)
  await expect(ndNotice.locator('.micro button')).toHaveCount(4)
  await expect(ndNotice.locator('.micro')).toContainText('018044')
  const pipeline = page.getByRole('region', { name: '数据血缘' })
  const actions = ndNotice.locator('.task-action')
  for (const width of [1440, 1280, 390]) {
    await page.setViewportSize({ width, height: 900 })
    if (width === 390) await page.getByRole('group', { name: '监控分区' }).getByRole('button', { name: '任务' }).click()
    await expect(actions.getByRole('button', { name: '定位血缘' })).toBeVisible()
    await expect(actions.getByRole('button')).toHaveCount(2)
    await expect.poll(() => actions.evaluate(cell => {
      const scroll = cell.closest('.table-scroll')!
      const bounds = cell.getBoundingClientRect()
      return scroll.scrollWidth <= scroll.clientWidth && [...cell.querySelectorAll('button')].every(button => {
        const box = button.getBoundingClientRect()
        return box.width > 0 && box.left >= bounds.left && box.right <= bounds.right &&
          box.right <= window.innerWidth && button.scrollWidth <= button.clientWidth
      })
    })).toBe(true)
  }
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    if (width === 390) await page.getByRole('group', { name: '监控分区' }).getByRole('button', { name: '巡检' }).click()
    await page.screenshot({ path: test.info().outputPath(`system-${width}.png`), ...fullPageOptions })
    const sections = page.getByRole('group', { name: '监控分区' })
    if (width === 390) {
      await sections.getByRole('button', { name: '运维' }).click()
      await expect(page.getByRole('region', { name: '数据备份' })).toBeVisible()
      await sections.getByRole('button', { name: '巡检' }).click()
      await expect(page.getByRole('region', { name: '任务执行与维护时间线' })).toBeVisible()
      await sections.getByRole('button', { name: '血缘' }).click()
    }
    if (width === 1440) await expect(pipeline.locator('.viewport svg').first()).toBeVisible()
    await pipeline.getByRole('button', { name: '一跳' }).click()
    const path = test.info().outputPath(`lineage-${width}.png`)
    if (width === 390) await page.screenshot({ path, ...fullPageOptions })
    else await pipeline.screenshot({ path, animations: 'disabled' })
    if (width === 390) await sections.getByRole('button', { name: '任务' }).click()
    await ndNotice.getByRole('button', { name: '定位血缘' }).click()
    await expect(pipeline.getByRole('button', { name: '完整路径' })).toHaveAttribute('aria-pressed', 'true')
    await expect(pipeline.getByLabel('定位血缘节点')).toHaveValue('job:purchase-constraint-nasdaq100-refresh')
    const card = pipeline.getByLabel('四阶段诊断')
    await expect(card).toContainText('018044')
    await card.getByRole('button', { name: '来源 · 疑似' }).click()
    await expect(pipeline.getByLabel('节点详情')).toContainText('注册来源 · 810')
    await expect(card).toContainText(runId)
    await card.getByRole('button', { name: /数据集/ }).click()
    await expect(pipeline.getByLabel('节点详情')).toContainText('任务最近成功')
    await card.getByRole('button', { name: '执行追踪' }).click()
    await expect(page.getByRole('dialog')).toContainText('目标运行未在当前列表中找到 · ' + runId)
    await assertViewport(page, width)
    await page.keyboard.press('Escape')
  }
  await assertViewport(page, 1440)
  await expect(tasks).toContainText('显示 28 / 28 项任务')
  await expect(tasks).toContainText('原任务目录')
  await expect(tasks.getByRole('columnheader', { name: '计划轮次' })).toBeVisible()
  await expect(row).toContainText('2026-11-25')
  await tasks.getByRole('combobox', { name: '基金组' }).selectOption('SP500')
  await expect(tasks.getByLabel('状态分布')).toContainText('已发布 1')
  await expect(tasks.getByRole('row', { name: /纳指100基金净值/ })).toHaveCount(0)
  await expect(row).toBeVisible()
  await tasks.getByRole('combobox', { name: '基金组' }).selectOption('')
  await page.getByRole('button', { name: /需处理事项/ }).click()
  const issues = page.getByRole('dialog', { name: '当前运行问题' })
  await expect(issues).toContainText('纳指100基金净值 · 超时未完成')
  await expect(issues).toContainText('纳指100申购公告部分成功')
  await expect(issues).not.toContainText('purchase-constraint-nasdaq100-refresh运行失败')
  await issues.getByRole('button', { name: '关闭异常详情' }).click()
  await ndNotice.getByRole('button', { name: '查看纳指100申购公告详情' }).click()
  const noticeDetails = page.getByRole('dialog', { name: '纳指100申购公告' })
  await expect(noticeDetails).toContainText('2026-11-25 20:20')
  await expect(noticeDetails.getByLabel('失败份额')).toContainText('018044')
  await noticeDetails.getByRole('button', { name: '关闭任务详情' }).click()
  await row.getByRole('button', { name: '查看标普500基金净值详情' }).click()
  const details = page.getByRole('dialog', { name: '标普500基金净值' })
  await expect(details).toContainText('2026-11-25 18:02:00')
  await details.getByRole('button', { name: '关闭任务详情' }).click()
  await tasks.getByRole('button', { name: '查看纳指100基金净值详情' }).click()
  const overdueDetails = page.getByRole('dialog', { name: '纳指100基金净值' })
  await expect(overdueDetails).toContainText('本轮采集窗口已结束，尚无成功检查结果')
  await overdueDetails.getByText('技术标识', { exact: true }).click()
  await expect(overdueDetails.getByText('TODAY_WINDOW_MISSED', { exact: true })).toBeVisible()
  await page.keyboard.press('Escape')

  readMode = 'failed'
  await page.getByRole('button', { name: /需处理事项/ }).click()
  await issues.getByRole('button', { name: '重新读取' }).click()
  await expect(page.getByText('部分状态待更新 · 上次记录仅供参考')).toBeVisible()
  await issues.getByRole('button', { name: '关闭异常详情' }).click()
  await expect(tasks.getByRole('columnheader', { name: '上次状态' })).toBeVisible()
  await expect(row).toBeVisible()
  readMode = 'pending'
  const retryRequest = page.waitForRequest('**/api/v1/system/health/')
  await page.getByRole('alert').getByRole('button', { name: '重试读取' }).click()
  await retryRequest
  await expect(tasks.getByRole('columnheader', { name: '上次状态' })).toBeVisible()
  await expect(page.getByRole('alert')).toBeVisible()
  finishRetry()
  await expect(tasks.getByRole('columnheader', { name: '状态', exact: true })).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('activation removes the fragment before submitting the token and new password with CSRF', async ({ page }) => {
  await installReads(page)
  const password = 'synthetic-new-password'
  await page.route('**/auth/activate/', route => {
    const request = route.request()
    expect(request.method()).toBe('POST')
    expect(request.headers()['x-csrftoken']).toBe('synthetic-read-tests')
    expect(request.postDataJSON()).toEqual({ token: firstToken, password })
    return route.fulfill({ json: { activated: true } })
  })
  await page.goto(`/activate#token=${firstToken}`)
  await expect(page).toHaveURL(/\/activate$/)
  await expect(page.getByRole('heading', { name: '激活账号' })).toBeVisible()
  await page.getByLabel('新密码', { exact: true }).fill(password)
  await page.getByLabel('确认新密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: '显示新密码', exact: true }).click()
  await expect(page.locator('#entry-password')).toHaveAttribute('type', 'text')
  await expect(page.locator('#entry-confirmation')).toHaveAttribute('type', 'password')
  await page.getByRole('button', { name: '显示确认新密码' }).click()
  await expect(page.locator('#entry-confirmation')).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: '激活账号' }).click()
  await expect(page.getByRole('status')).toContainText('账号已激活')
  await expect(page.getByLabel('新密码', { exact: true })).toHaveCount(0)
  await page.getByRole('link', { name: '前往登录' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await page.goBack()
  await expect(page).toHaveURL(/\/activate$/)
  await expect(page.getByRole('alert')).toContainText('激活链接无效或已过期')
  await expect(page.getByLabel('新密码', { exact: true })).toHaveCount(0)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
})

test('a public reset link removes its fragment before submitting the new password with CSRF', async ({ page }) => {
  await installReads(page)
  const password = 'synthetic-new-password'
  await page.route('**/auth/reset-password/', route => {
    const request = route.request()
    expect(request.method()).toBe('POST')
    expect(request.headers()['x-csrftoken']).toBe('synthetic-read-tests')
    expect(request.postDataJSON()).toEqual({ token: secondToken, password })
    return route.fulfill({ json: { reset: true } })
  })
  await page.goto(`/reset-password#token=${secondToken}`)
  await expect(page).toHaveURL(/\/reset-password$/)
  await page.getByLabel('新密码', { exact: true }).fill(password)
  await page.getByLabel('确认新密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: '重置密码' }).click()
  await expect(page.getByRole('status')).toContainText('密码已重置')
  await page.getByRole('link', { name: '前往登录' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await page.goBack()
  await expect(page.getByRole('alert')).toContainText('密码重置链接无效或已过期')
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
})
