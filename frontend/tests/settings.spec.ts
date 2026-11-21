import { expect, test } from '@playwright/test'
import { installReads, assertViewport, expandSections as expandEvidence } from './read-support'
import type { Page } from '@playwright/test'
import { clone, wire } from './fixtures/read'

async function openEvidence(page: Page, tab: string, title: string) {
  await page.getByRole('tab', { name: tab, exact: true }).click()
  await expandEvidence(page, [title])
}

test('WU038 four sections, provider absent, responsive evidence and keyboard focus', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  const mutations: string[] = []; page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') mutations.push(request.method()) })
  await installReads(page); await page.goto('/settings'); await expect(page.getByRole('tab', { selected: true })).toHaveText('系统运行')
  for (const [tab, heading] of [['系统运行', '系统健康'], ['基金与数据源', '数据源状态'], ['配置与交付', '人工确认状态'], ['备份与恢复', '维护与备份']] as const) {
    await openEvidence(page, tab, heading)
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
  }
  await expect(page.getByText(/备份提供方尚未接入/).first()).toBeVisible()
  const backup = page.locator('article').filter({ has: page.getByRole('heading', { name: '备份与恢复状态', exact: true }) })
  await expect(backup.locator('dd')).toHaveText(['未提供', '未提供'])
  await expect(page.getByRole('button', { name: /恢复/ })).toHaveCount(0)
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`settings-${width}.png`), fullPage: true })
  }
  await openEvidence(page, '基金与数据源', '数据源状态')
  const details = page.getByText('来源刷新策略与版本化验证', { exact: true })
  await details.focus(); await page.keyboard.press('Enter')
  await expect(page.getByRole('table').filter({ hasText: '每日机会上限' })).toBeVisible()
  const tab = page.getByRole('tab', { selected: true }); await tab.focus()
  expect(await tab.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(mutations).toEqual([]); expect(errors).toEqual([])
})
test('WU038 retained partial progress uses frozen policy and real committed counts', async ({ page }, info) => {
  const health = clone(wire.assets.health)
  const checkpoint = { policy_id: 'frozen-policy', policy_version: 'frozen-v1', run_started_at: '2026-10-20T01:00:00+08:00',
    phase: 'body', cutoffs: { nav: '2024-10-20', body: '2026-04-23' }, protected_skipped_reasons: { PROTECTED_REFERENCE: 3, FENCE_LOST: 2 }, reason: 'FENCE_LOST', pending_body: true }
  const counts = { candidates: 20, deleted_observations: 10, pruned_bodies: 4, pruned_bytes: 12000, protected: 3, skipped: 2 }
  Object.assign(health.data.retention_maintenance, { status: 'FAILED', reason: 'FENCE_LOST', counts,
    last_run: { run_id: 'retention-run', status: 'FAILED', scheduled_slot: '2026-10-20T01:00:00+08:00', started_at: '2026-10-20T01:00:00+08:00',
      finished_at: '2026-10-20T01:01:00+08:00', error_category: 'FENCE_LOST', ...checkpoint, ...counts,
      checkpoint_summary: checkpoint, failure_reason: 'FENCE_LOST', enabled: null } })
  await installReads(page, { '/api/v1/system/health/': health }); await page.goto('/settings'); await openEvidence(page, '备份与恢复', '维护与备份')
  await expect(page.locator('[data-retention-count="deleted_observations"]')).toHaveText('10 条')
  await expect(page.getByText('frozen-policy / frozen-v1', { exact: true })).toBeVisible()
  await expect(page.getByText(/UDR004-v1/).first()).toBeVisible()
  await expect(page.getByText('2024-10-20', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '检查点', exact: true })).toBeVisible()
  const problem = page.locator('[data-problem-root="retention"]')
  await page.locator('[data-open-problems]').click()
  await problem.locator(':scope > summary').click()
  await problem.getByText('技术依据', { exact: true }).click()
  await expect(problem.getByText('FENCE_LOST', { exact: true })).toBeVisible()
  for (const width of [1440, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`settings-partial-retention-${width}.png`), fullPage: true }) }
})
test('WU038 scheduler failure, partial source and unchanged business date stay independent', async ({ page }, info) => {
  const health = clone(wire.assets.health)
  Object.assign(health.data.scheduler, { status: 'DEGRADED', reason: 'LEASE_EXPIRED' })
  Object.assign(health.data.collectors.sources[0], { status: 'PARTIAL', reason: 'PARSED_NO_NEW_DATA_DATE', last_attempt_at: '2026-10-26T08:00:00+08:00',
    evidence_kind: 'SourceValidationRecord', evidence_scope: 'MARKET_SOURCE_REVISION', validation_record: { record_id: 'validation-1', recorded_at: '2026-10-26T08:00:00+08:00', access_success: true, parse_success: true, validation_status: 'PARTIAL', new_data_date: null } })
  await installReads(page, { '/api/v1/system/health/': health }); await page.goto('/settings'); await openEvidence(page, '系统运行', '系统健康')
  await expect(page.locator('[data-system="database"]')).toContainText('正常')
  await expect(page.locator('[data-system="scheduler"]')).toContainText('异常')
  await openEvidence(page, '基金与数据源', '数据源状态')
  await expect(page.getByText('最后成功业务日期：2026-10-12', { exact: true })).toBeVisible()
  await expect(page.getByText(/部分可用/).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('settings-degraded-partial-source.png'), fullPage: true })
})
test('WU038 settings fail independently and unlisted secrets never render', async ({ page }, info) => {
  const settings = clone(wire.assets.settings)
  Object.assign(settings.data, { secret_token: 'SECRET_SENTINEL', raw_path: 'C:/private/data.sqlite' })
  await installReads(page, { '/api/v1/system/settings/': settings, '/api/v1/system/health/': new Error('unavailable') })
  await page.goto('/settings'); await openEvidence(page, '备份与恢复', '维护与备份'); await expect(page.getByLabel('系统健康读取反馈').getByRole('alert')).toBeVisible()
  await expect(page.getByText(/730 天/).first()).toBeVisible()
  await expect(page.getByText('SECRET_SENTINEL')).toHaveCount(0)
  await expect(page.getByText('C:/private/data.sqlite')).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('settings-health-error.png'), fullPage: true })
})
test('WU038 loading health does not hide independently available allowed settings', async ({ page }, info) => {
  await installReads(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/system/health/', async route => { await pending; await route.fulfill({ json: wire.assets.health }) })
  await page.goto('/settings'); await openEvidence(page, '备份与恢复', '维护与备份'); await expect(page.getByLabel('系统健康读取反馈').getByText('正在读取资料…', { exact: true })).toBeVisible()
  await expect(page.getByText(/730 天/).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('settings-loading.png'), fullPage: true })
  release(); await openEvidence(page, '系统运行', '系统健康'); await expect(page.locator('[data-system="database"]')).toContainText('正常')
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
