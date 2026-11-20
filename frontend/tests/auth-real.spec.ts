import { expect, test } from '@playwright/test'
import { spawn, spawnSync, execFileSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { randomBytes } from 'node:crypto'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

/** Real WU-002 server/cookies, synthetic owner, isolated SQLite; no production Gate. */
const root = fileURLToPath(new URL('../../', import.meta.url))
let server: ChildProcess | undefined
let directory: string | undefined
const fixturePassword = 'Synthetic fixture password 028!'
test.beforeAll(async () => {
  directory = mkdtempSync(path.join(tmpdir(), 'pam-auth-test-'))
  const python = process.env.PAM_TEST_PYTHON ?? path.join(root, 'backend/.venv-current', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  const env = { ...process.env, DJANGO_SETTINGS_MODULE: 'pam.config.settings', PAM_ENVIRONMENT: 'test',
    PAM_DB_PATH: path.join(directory, 'auth.scratch.sqlite3'), PAM_AUTH_DB_PATH: '',
    PAM_SECRET_KEY: randomBytes(48).toString('hex'), PAM_TRANSPORT_MODE: 'loopback_http' }
  const setup = spawnSync(python, ['-c', [
    'import django,getpass', 'django.setup()', 'from django.core.management import call_command',
    'call_command("migrate",interactive=False,verbosity=0)',
    `getpass.getpass=lambda prompt: ${JSON.stringify(fixturePassword)}`,
    'call_command("bootstrap_owner",verbosity=0)',
  ].join('\n')], { cwd: path.join(root, 'backend'), env, windowsHide: true, encoding: 'utf8', timeout: 30000 })
  expect(setup.status, setup.stderr).toBe(0)
  // Refuse an existing listener; this fixture never stops an unrelated process.
  let occupied = false
  try { await fetch('http://127.0.0.1:8000/alive/'); occupied = true } catch { /* no listener */ }
  expect(occupied, 'Port 8000 must be free for the isolated test server.').toBe(false)
  server = spawn(python, ['-m', 'waitress', '--listen=127.0.0.1:8000', 'pam.config.wsgi:application'],
    { cwd: path.join(root, 'backend'), env, windowsHide: true, stdio: 'ignore' })
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try { if ((await fetch('http://127.0.0.1:8000/alive/')).ok) return } catch { /* bounded startup polling */ }
    await new Promise(resolve => setTimeout(resolve, 100))
  }
  throw new Error('Isolated authentication server did not become ready.')
})
test.afterAll(() => {
  if (server?.pid && server.exitCode === null) {
    if (process.platform === 'win32') {
      try { execFileSync('taskkill', ['/PID', String(server.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }) }
      catch { if (server.exitCode === null) server.kill() }
    } else server.kill('SIGTERM')
  }
  if (directory) rmSync(directory, { recursive: true, force: true, maxRetries: 3 })
})

test('real session cookies and rotated CSRF protect login and logout through the same-origin client', async ({ page }, testInfo) => {
  await page.goto('/history')
  await expect(page).toHaveURL(/\/login\?next=\/history$/)
  await page.getByLabel('用户名').fill('owner')
  await page.getByLabel('密码', { exact: true }).fill(fixturePassword)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/history$/)
  await expect(page.getByRole('navigation', { name: '主导航' }).getByRole('link')).toHaveCount(8)
  const cookies = await page.context().cookies()
  expect(cookies.find(cookie => cookie.name === 'sessionid')?.httpOnly).toBe(true)
  expect(cookies.find(cookie => cookie.name === 'sessionid')?.sameSite).toBe('Lax')
  await page.screenshot({ path: testInfo.outputPath('real-session-shell.png'), fullPage: true })
  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page).toHaveURL(/\/login\?next=\/history$/)
  const session = await page.request.get('/auth/session/')
  expect(session.status()).toBe(403)
  expect((await session.json()).code).toBe('AUTH_REQUIRED')
})
