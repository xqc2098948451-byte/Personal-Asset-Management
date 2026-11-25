import { expect, test } from '@playwright/test'
import { wire } from './fixtures/read'
import { assertViewport, installReads } from './read-support'

const accountPath = '/api/v1/admin/accounts/'
const firstToken = 'f'.repeat(43)
const secondToken = 's'.repeat(43)
const expiresAt = '2026-11-26T01:00:00Z'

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
  const account = { id: 15, username: '5550100', status: 'PENDING' }
  await page.route('**/api/v1/admin/accounts/**', async route => {
    const request = route.request()
    const url = new URL(request.url())
    expect(request.headers()['x-pam-account-id']).toBe('3')
    if (request.method() === 'GET') {
      const olderAccount = { id: 1, username: 'sample-user', status: 'ACTIVE' }
      const earlierPage = { accounts: [olderAccount], next_after: 1 }
      const nextPage = { accounts: [account], next_after: null }
      return route.fulfill({ json: url.searchParams.get('after') === '1' ? nextPage : earlierPage })
    }
    expect(request.headers()['x-csrftoken']).toBe('synthetic-read-tests')
    if (url.pathname === accountPath) {
      expect(request.postDataJSON()).toEqual({ username: account.username })
      return route.fulfill({ status: 201, json: { account, token: firstToken, expires_at: expiresAt } })
    }
    if (url.pathname === `${accountPath}15/reissue/`) {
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
  await page.getByLabel('用户名').fill(account.username)
  await page.getByRole('button', { name: '开通账号' }).click()
  const link = page.getByLabel('激活链接', { exact: true })
  await expect(link).toHaveValue(`${baseURL}/activate#token=${firstToken}`)
  await page.getByRole('button', { name: '载入更多' }).click()
  const row = page.getByRole('row', { name: /5550100/ })
  await expect(row).toHaveCount(1)
  await row.getByRole('button', { name: '重新签发' }).click()
  await expect(link).toHaveValue(`${baseURL}/activate#token=${secondToken}`)
  await expect(link).toBeFocused()
  await row.getByRole('button', { name: '停用', exact: true }).click()
  await row.getByRole('button', { name: '确认停用' }).click()
  await expect(row).toContainText('已停用')
  await expect(row.getByRole('button')).toHaveCount(0)
  await expect(link).toHaveCount(0)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  expect(assetRequests).toEqual([])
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

test('an account administrator opens global monitoring and retries an unavailable health read', async ({ page }) => {
  await installReads(page)
  const requests: string[] = []
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, role: 'ACCOUNT_ADMIN', account_id: 3 } }))
  await page.route('**/api/v1/admin/accounts/', route => route.fulfill({ json: { accounts: [], next_after: null } }))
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
      software_release,
    } } })
  })
  let attempts = 0
  await page.route('**/api/v1/system/health/', route => {
    expect(route.request().headers()['x-pam-account-id']).toBe('3')
    attempts++
    if (attempts === 1) return route.fulfill({ status: 503, json: { code: 'SYSTEM_HEALTH_UNAVAILABLE' } })
    return route.fulfill({ json: { schema_version: 'system-read-v1', data: {
      database: { ...wire.assets.health.data.database, status: 'HEALTHY', reason: null },
      scheduler: { status: 'DEGRADED', reason: 'LEASE_EXPIRED', generation: 4, heartbeat_at: null,
        observed_at: null, heartbeat_deadline_seconds: 15, lease_expires_at: null },
      collectors: { jobs: [{ job_id: 'fixture-market-job', job_key: 'fund-nav-refresh', enabled: true,
        status: 'FAILED', reason: null, last_attempt_at: '2026-11-25T01:00:00Z', last_success_at: null,
        scheduled_slot: null, last_success_data_date: null, last_outcome: 'FAILED', error_category: 'SOURCE_CAPTURE_FAILED',
        schema_validation_status: 'NOT_APPLICABLE' }] },
    } } })
  })

  await page.goto('/admin/accounts')
  await page.getByRole('navigation').getByRole('link', { name: '系统监控' }).click()
  await expect(page).toHaveURL(/\/admin\/system$/)
  await expect(page.getByRole('heading', { name: '系统监控', exact: true })).toBeVisible()
  await expect(page.getByText('系统数据代次', { exact: true })).toBeVisible()
  await expect(page.getByText('36', { exact: true })).toBeVisible()
  const failure = page.getByRole('alert')
  await expect(failure).toContainText('SYSTEM_HEALTH_UNAVAILABLE')
  await failure.getByRole('button', { name: '重试读取' }).click()
  await expect(failure).toHaveCount(0)
  await expect(page.getByText('数据库', { exact: true })).toBeVisible()
  await expect(page.getByText('调度器', { exact: true })).toBeVisible()
  await expect(page.getByText('租约已过期', { exact: false })).toBeVisible()
  const job = page.getByRole('row', { name: /fund-nav-refresh/ })
  await expect(job).toContainText('失败')
  await expect(job).toContainText('来源采集失败')
  await expect(job.getByRole('cell', { name: '7', exact: true })).toBeVisible()
  expect(requests.sort()).toEqual(['/api/v1/system/health/', '/api/v1/system/health/', '/api/v1/system/settings/'])
  await assertViewport(page, 390)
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
