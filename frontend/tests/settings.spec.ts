import { expect, test } from '@playwright/test'
import { installReads, assertViewport, fullPageOptions } from './read-support'
import { clone, wire } from './fixtures/read'

test('monitor has three ordered sections and a read-only backup summary', async ({ page }, info) => {
  const errors: string[] = [], writes: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('request', request => {
    if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.method())
  })
  await installReads(page)
  await page.goto('/settings')
  const monitor = page.locator('.monitor-page')
  await expect(monitor.locator(':scope > section > h2, :scope > section > header > h2')).toHaveText(
    ['运行概况与需处理事项', '采集任务', '数据备份'])
  await expect(monitor.locator(':scope > section')).toHaveCount(3)
  await expect(monitor.getByRole('tablist', { includeHidden: true })).toHaveCount(0)
  const backup = monitor.locator('[data-backup]')
  await expect(backup.locator('dt')).toHaveText(['本机备份', '本机恢复验证', '独立副本'])
  await expect(backup.getByText('待核实', { exact: true })).toHaveCount(2)
  await expect(backup).toContainText('尚无交付凭证')
  await expect(backup.getByRole('button')).toHaveCount(0)
  for (const width of [1440, 1280, 768, 620, 320, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`settings-${width}.png`), ...fullPageOptions })
  }
  const sections = monitor.getByRole('group', { name: '监控分区' })
  await sections.getByRole('button', { name: '数据备份' }).click()
  await expect(backup).toBeVisible()
  await sections.getByRole('button', { name: '采集任务' }).click()
  await expect(backup).toBeHidden()
  const shortcut = monitor.locator('[data-open-problems]')
  await page.keyboard.press('Tab')
  await shortcut.focus()
  expect(await shortcut.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  await shortcut.press('Enter')
  const drawer = page.getByRole('dialog', { name: '当前运行问题' })
  await expect(drawer).toBeVisible()
  await expect(drawer).toHaveCSS('background-color', 'rgb(255, 255, 255)')
  for (const width of [1440, 768, 320, 390]) {
    await page.setViewportSize({ width, height: 844 })
    expect(await drawer.locator('.issue-body').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  }
  await page.keyboard.press('Escape')
  await expect(shortcut).toBeFocused()
  expect(writes).toEqual([])
  expect(errors).toEqual([])
})

test('failed retention stays actionable with the recorded failure and inspection time', async ({ page }) => {
  const health = clone(wire.assets.health)
  const counts = { candidates: 20, deleted_observations: 10, pruned_bodies: 4, pruned_bytes: 12000, protected: 3, skipped: 2 }
  const checkpoint = { policy_id: 'frozen-policy', policy_version: 'frozen-v1', run_started_at: '2026-10-20T01:00:00+08:00',
    phase: 'body', cutoffs: { nav: '2024-10-20', body: '2026-04-23' }, protected_skipped_reasons: { PROTECTED_REFERENCE: 3, FENCE_LOST: 2 }, reason: 'FENCE_LOST', pending_body: true }
  Object.assign(health.data.retention_maintenance, { status: 'FAILED', reason: 'FENCE_LOST', counts,
    last_run: { run_id: 'retention-run', status: 'FAILED', scheduled_slot: '2026-10-20T01:00:00+08:00', started_at: '2026-10-20T01:00:00+08:00',
      finished_at: '2026-10-20T01:01:00+08:00', error_category: 'FENCE_LOST', ...checkpoint, ...counts,
      checkpoint_summary: checkpoint, failure_reason: 'FENCE_LOST', enabled: null } })
  await installReads(page, { '/api/v1/system/health/': health })
  await page.goto('/settings')
  await page.locator('[data-open-problems]').click()
  const issue = page.locator('[data-problem-root="retention"]')
  await issue.locator(':scope > summary').click()
  await expect(issue).toContainText('2026-10-20 01:01:00')
  await issue.locator('.monitor-technical > summary').click()
  await expect(issue.locator('.monitor-technical > p').filter({ hasText: /^FENCE_LOST$/ })).toBeVisible()
  await expect(issue.locator('[data-retention-count="deleted_observations"]')).toHaveText('10 条')
  await expect(issue.getByText('frozen-policy / frozen-v1', { exact: true })).toBeVisible()
  await expect(issue.getByText(/UDR004-v1/).first()).toBeVisible()
  await expect(issue.getByText('2024-10-20', { exact: true })).toBeVisible()
  await expect(issue.getByRole('heading', { name: '检查点', exact: true })).toBeVisible()
})

test('scheduler failure is independent of a successful check with an unchanged business date', async ({ page }) => {
  const health = clone(wire.assets.health)
  Object.assign(health.data.scheduler, { status: 'DEGRADED', reason: 'LEASE_EXPIRED' })
  Object.assign(health.data.collectors.sources[0]!, { status: 'PARTIAL', reason: 'PARSED_NO_NEW_DATA_DATE', last_attempt_at: '2026-10-26T08:00:00+08:00',
    evidence_kind: 'SourceValidationRecord', evidence_scope: 'MARKET_SOURCE_REVISION', validation_record: { record_id: 'validation-1',
      recorded_at: '2026-10-26T08:00:00+08:00', access_success: true, parse_success: true, validation_status: 'PARTIAL', new_data_date: null } })
  Object.assign(health.data.collectors, { lanes: [{ lane: 'fund-nav', name: '基金净值', frequency: 'DAILY', groups: ['SP500'],
    status: 'UNCHANGED', reason: null, scheduled_slot: null, next_slot: null,
    business_date: '2026-10-12', checked_at: '2026-10-26T08:00:00+08:00' }] })
  await installReads(page, { '/api/v1/system/health/': health })
  await page.goto('/settings')
  await expect(page.locator('[data-monitor-summary] .monitor-stats')).toContainText('可读')
  await expect(page.locator('[data-monitor-summary] .monitor-stats')).toContainText('需核对')
  await page.getByRole('button', { name: '查看基金净值详情' }).click()
  const task = page.getByRole('dialog')
  await expect(task).toContainText('2026-10-12')
  await expect(task).toContainText('2026-10-26 08:00:00')
  await page.keyboard.press('Escape')
  await page.locator('[data-open-problems]').click()
  await expect(page.locator('[data-problem-root="scheduler"]')).toBeVisible()
  await expect(page.locator('[data-problem-root="source:fixture"]')).toHaveCount(0)
})

test('failed health read retains independent risk findings without rendering unlisted private fields', async ({ page }, info) => {
  const settings = clone(wire.assets.settings)
  Object.assign(settings.data, { secret_token: 'SECRET_SENTINEL', raw_path: 'C:/private/data.sqlite' })
  await installReads(page, { '/api/v1/system/settings/': settings, '/api/v1/system/health/': new Error('unavailable') })
  await page.goto('/settings')
  await expect(page.getByLabel('系统健康读取反馈').getByRole('alert')).toBeVisible()
  await page.locator('[data-open-problems]').click()
  await expect(page.locator('[data-problem-root="read:health"]')).toBeVisible()
  await expect(page.locator('[data-problem-root="read:settings"]')).toHaveCount(0)
  await expect(page.getByText('申购状态的风险提示规则待补全', { exact: true })).toBeVisible()
  await expect(page.locator('body')).not.toContainText(/SECRET_SENTINEL|C:\/private\/data\.sqlite/)
  await page.screenshot({ path: info.outputPath('settings-health-error.png'), ...fullPageOptions })
})

test('loading health retains independent findings and updates the database summary when the read finishes', async ({ page }) => {
  await installReads(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/system/health/', async route => { await pending; await route.fulfill({ json: wire.assets.health }) })
  try {
    await page.goto('/settings')
    await expect(page.getByLabel('系统健康读取反馈').getByText('正在读取资料…', { exact: true })).toBeVisible()
    await page.locator('[data-open-problems]').click()
    await expect(page.getByText('申购状态的风险提示规则待补全', { exact: true })).toBeVisible()
    await page.keyboard.press('Escape')
  } finally { release() }
  await expect(page.locator('[data-monitor-summary] .monitor-stats')).toContainText('可读')
})


test('collection filters show the selected index receipt and weekly task on a narrow screen', async ({page}) => {
  const health=clone(wire.assets.health)
  const row={scheduled_slot:null,next_slot:null,checked_at:'2026-11-19T11:06:00Z',reason:null}
  const quiet={date:'2026-11-19',evaluated_at:'2026-11-19T12:00:00Z',phase:'NOT_DUE',status:'NOT_DUE',
    window_start:null,window_end:null,next_start:null,continuing:false,reason:null}
  Object.assign(health.data.collectors,{lanes:[
    {...row,lane:'fund-announcements-SP500',name:'标普公告',frequency:'DAILY',groups:['SP500'],status:'FAILED',business_date:'2026-11-16'},
    {...row,lane:'fund-announcements-NASDAQ100',name:'纳指公告',frequency:'DAILY',groups:['NASDAQ100'],status:'UNCHANGED',business_date:'2026-11-18'},
    {...row,lane:'fund-metadata',name:'指数基金周资料',frequency:'WEEKLY',groups:['SP500','NASDAQ100'],status:'PENDING',business_date:null,today:quiet},
    {...row,lane:'fund-fees',name:'基金月度费率',frequency:'MONTHLY',groups:['SP500','NASDAQ100'],status:'UNCHANGED',
      business_date:'2026-11-05',today:{...quiet,phase:'AFTER',reason:'FEE_MONTH_VERIFIED'}},
  ]})
  await installReads(page,{'/api/v1/system/health/':health})
  await page.goto('/settings')
  await assertViewport(page,320)
  await page.locator('[data-open-problems]').click()
  const problems=page.locator('[data-current-problems]')
  await expect(problems).toContainText('标普公告')
  await expect(problems).not.toContainText('指数基金周资料')
  await expect(problems).not.toContainText('基金月度费率')
  await page.getByRole('button',{name:'关闭异常详情'}).click()
  const table=page.getByRole('region',{name:'采集任务'}).getByRole('table')
  await page.getByRole('combobox',{name:'频率',exact:true}).selectOption('DAILY')
  await page.getByRole('combobox',{name:'基金组',exact:true}).selectOption('NASDAQ100')
  await expect(table).toContainText('2026-11-18')
  await expect(table).not.toContainText('标普公告')
  await page.getByRole('combobox',{name:'基金组',exact:true}).selectOption('SP500')
  await expect(table).toContainText('2026-11-16')
  await expect(table).not.toContainText('纳指公告')
  await page.getByRole('combobox',{name:'频率',exact:true}).selectOption('WEEKLY')
  await expect(table).toContainText('指数基金周资料')
})
